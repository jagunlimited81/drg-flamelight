#include "Modules/ModuleManager.h"

#include "AssetRegistry/AssetRegistryModule.h"
#include "Blueprint/UserWidget.h"
#include "Blueprint/WidgetBlueprintGeneratedClass.h"
#include "Blueprint/WidgetTree.h"
#include "Camera/PlayerCameraManager.h"
#include "Components/CheckBox.h"
#include "Components/PointLightComponent.h"
#include "Components/SceneComponent.h"
#include "Components/TextBlock.h"
#include "Components/VerticalBox.h"
#include "EdGraph/EdGraph.h"
#include "EdGraphSchema_K2.h"
#include "Engine/Blueprint.h"
#include "Engine/BlueprintGeneratedClass.h"
#include "Engine/SCS_Node.h"
#include "Engine/SimpleConstructionScript.h"
#include "GameFramework/Actor.h"
#include "GameFramework/SaveGame.h"
#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"
#include "K2Node_CallFunction.h"
#include "K2Node_ComponentBoundEvent.h"
#include "K2Node_CustomEvent.h"
#include "K2Node_DynamicCast.h"
#include "K2Node_Event.h"
#include "K2Node_ExecutionSequence.h"
#include "K2Node_IfThenElse.h"
#include "K2Node_MacroInstance.h"
#include "K2Node_SpawnActorFromClass.h"
#include "K2Node_VariableGet.h"
#include "K2Node_VariableSet.h"
#include "Kismet/GameplayStatics.h"
#include "Kismet/KismetArrayLibrary.h"
#include "Kismet/KismetMathLibrary.h"
#include "Kismet/KismetSystemLibrary.h"
#include "Kismet2/BlueprintEditorUtils.h"
#include "Kismet2/KismetEditorUtilities.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Particles/ParticleSystemComponent.h"
#include "UObject/Package.h"
#include "UObject/UnrealType.h"
#include "WidgetBlueprint.h"

DEFINE_LOG_CATEGORY_STATIC(LogFlameLightEditor, Log, All);

namespace
{
constexpr float ScanInterval = 0.125f;
constexpr float LightLifespan = 0.28f;
constexpr float MaxDistance = 2600.0f;
constexpr TCHAR Root[] = TEXT("/Game/FlameLight/");
constexpr TCHAR StickyPath[] =
    TEXT("/Game/WeaponsNTools/FlameThrower/BP_StickyFlame.BP_StickyFlame_C");

struct FGraph
{
    UEdGraph* Graph;
    int32 Column = 0;
    int32 Row = 0;
    bool Valid = true;

    template<class T, class F>
    T* Make(F Setup)
    {
        FGraphNodeCreator<T> Creator(*Graph);
        T* Node = Creator.CreateNode(false);
        Setup(Node);
        Node->NodePosX = 340 * Column++;
        Node->NodePosY = 470 * Row;
        Creator.Finalize();
        return Node;
    }

    template<class T>
    T* Make()
    {
        return Make<T>([](T*) {});
    }

    UEdGraphPin* Pin(UEdGraphNode* Node, const TCHAR* Name, EEdGraphPinDirection Direction)
    {
        UEdGraphPin* Result = Node ? Node->FindPin(Name, Direction) : nullptr;
        if (!Result)
        {
            Valid = false;
            UE_LOG(LogFlameLightEditor, Error, TEXT("Missing pin '%s' on %s"), Name, *GetNameSafe(Node));
        }
        return Result;
    }

    UEdGraphPin* Out(UEdGraphNode* Node, const TCHAR* Name = TEXT("ReturnValue"))
    {
        return Pin(Node, Name, EGPD_Output);
    }

    void Wire(UEdGraphPin* Output, UEdGraphPin* Input)
    {
        if (Output && Input && !Graph->GetSchema()->TryCreateConnection(Output, Input))
        {
            Valid = false;
            UE_LOG(LogFlameLightEditor, Error, TEXT("Cannot connect %s to %s"),
                *Output->PinName.ToString(), *Input->PinName.ToString());
        }
    }

    void Input(UEdGraphNode* Node, const TCHAR* Name, UEdGraphPin* Output)
    {
        Wire(Output, Pin(Node, Name, EGPD_Input));
    }

    void Connect(UEdGraphPin* Output, UEdGraphNode* Node)
    {
        Input(Node, TEXT("execute"), Output);
    }

    void Default(UEdGraphNode* Node, const TCHAR* Name, const TCHAR* Value)
    {
        if (UEdGraphPin* InputPin = Pin(Node, Name, EGPD_Input))
        {
            Graph->GetSchema()->TrySetDefaultValue(*InputPin, Value);
        }
    }

    void Class(UEdGraphNode* Node, const TCHAR* Name, UClass* Value)
    {
        if (UEdGraphPin* InputPin = Pin(Node, Name, EGPD_Input))
        {
            Graph->GetSchema()->TrySetDefaultObject(*InputPin, Value);
        }
    }

    UK2Node_CallFunction* Call(UClass* Owner, const TCHAR* Name)
    {
        UFunction* Function = Owner->FindFunctionByName(Name);
        if (!Function)
        {
            Valid = false;
            UE_LOG(LogFlameLightEditor, Error, TEXT("Missing function %s.%s"), *Owner->GetName(), Name);
            return nullptr;
        }
        return Make<UK2Node_CallFunction>([&](UK2Node_CallFunction* Node) {
            Node->SetFromFunction(Function);
        });
    }

    UK2Node_IfThenElse* Branch(UEdGraphPin* Exec, UEdGraphPin* Condition)
    {
        auto* Node = Make<UK2Node_IfThenElse>();
        Connect(Exec, Node);
        Input(Node, TEXT("Condition"), Condition);
        return Node;
    }

    UEdGraphPin* Get(const TCHAR* Name)
    {
        auto* Node = Make<UK2Node_VariableGet>([&](UK2Node_VariableGet* Get) {
            Get->VariableReference.SetSelfMember(Name);
        });
        return Out(Node, Name);
    }

    UK2Node_VariableSet* Setter(UEdGraphPin* Exec, const TCHAR* Name)
    {
        auto* Node = Make<UK2Node_VariableSet>([&](UK2Node_VariableSet* SetNode) {
            SetNode->VariableReference.SetSelfMember(Name);
        });
        Connect(Exec, Node);
        return Node;
    }

    UEdGraphPin* Set(UEdGraphPin* Exec, const TCHAR* Name, const TCHAR* Value)
    {
        auto* Node = Setter(Exec, Name);
        Default(Node, Name, Value);
        return Out(Node, TEXT("then"));
    }

    UK2Node_MacroInstance* ForEach(UEdGraph* Macro, UEdGraphPin* Exec, UEdGraphPin* Array)
    {
        auto* Node = Make<UK2Node_MacroInstance>([&](UK2Node_MacroInstance* Instance) {
            Instance->SetMacroGraph(Macro);
        });
        Input(Node, TEXT("Exec"), Exec);
        Input(Node, TEXT("Array"), Array);
        return Node;
    }

    void NextRow()
    {
        ++Row;
        Column = 0;
    }
};

UBlueprint* CreateBlueprint(const TCHAR* Name, UClass* Parent = AActor::StaticClass())
{
    const FString Path = FString(Root) + Name;
    return FKismetEditorUtilities::CreateBlueprint(Parent, CreatePackage(*Path),
        Name, BPTYPE_Normal, UBlueprint::StaticClass(), UBlueprintGeneratedClass::StaticClass());
}

UBlueprint* CreateLight(const TCHAR* Name, float Intensity, float Radius, float Height)
{
    UBlueprint* Blueprint = CreateBlueprint(Name);
    USimpleConstructionScript* Script = Blueprint->SimpleConstructionScript;
    auto* RootNode = Script->CreateNode(USceneComponent::StaticClass(), TEXT("LightRoot"));
    CastChecked<USceneComponent>(RootNode->ComponentTemplate)->SetMobility(EComponentMobility::Movable);
    Script->AddNode(RootNode);
    auto* Node = Script->CreateNode(UPointLightComponent::StaticClass(), TEXT("FlameGlow"));
    RootNode->AddChildNode(Node);
    auto* Light = CastChecked<UPointLightComponent>(Node->ComponentTemplate);
    Light->SetMobility(EComponentMobility::Movable);
    Light->SetCastShadows(false);
    Light->bUseInverseSquaredFalloff = false;
    Light->SetIntensity(Intensity);
    Light->SetAttenuationRadius(Radius);
    Light->LightColor = FColor(255, 117, 45);
    Light->SetRelativeLocation(FVector(0.0f, 0.0f, Height));

    FKismetEditorUtilities::CompileBlueprint(Blueprint);
    return Blueprint;
}

UEdGraphPin* RenewLight(FGraph& Build, UEdGraphPin* Exec, UEdGraphPin* Light, bool bNew)
{
    auto* Lifespan = Build.Call(AActor::StaticClass(), TEXT("SetLifeSpan"));
    Build.Connect(Exec, Lifespan);
    Build.Input(Lifespan, TEXT("self"), Light);
    Build.Default(Lifespan, TEXT("InLifespan"), *FString::SanitizeFloat(LightLifespan));
    return bNew ? Build.Out(Lifespan, TEXT("then")) :
        Build.Set(Build.Out(Lifespan, TEXT("then")), TEXT("FoundLight"), TEXT("true"));
}

void Illuminate(FGraph& Build, UEdGraph* LoopMacro, UEdGraphPin* Exec, UEdGraphPin* Source, UClass* LightClass)
{
    UClass* Actor = AActor::StaticClass();
    UEdGraphPin* Reset = Build.Set(Exec, TEXT("FoundLight"), TEXT("false"));
    auto* Attached = Build.Call(Actor, TEXT("GetAttachedActors"));
    Build.Input(Attached, TEXT("self"), Source);

    auto* Filter = Build.Call(UKismetArrayLibrary::StaticClass(), TEXT("FilterArray"));
    Build.Connect(Reset, Filter);
    Build.Input(Filter, TEXT("TargetArray"), Build.Out(Attached, TEXT("OutActors")));
    Build.Class(Filter, TEXT("FilterClass"), LightClass);
    auto* Existing = Build.ForEach(LoopMacro, Build.Out(Filter, TEXT("then")),
        Build.Out(Filter, TEXT("FilteredArray")));
    RenewLight(Build, Build.Out(Existing, TEXT("LoopBody")), Build.Out(Existing, TEXT("Array Element")), false);

    auto* Found = Build.Branch(Build.Out(Existing, TEXT("Completed")), Build.Get(TEXT("FoundLight")));
    auto* Spawn = Build.Make<UK2Node_SpawnActorFromClass>();
    Build.Connect(Build.Out(Found, TEXT("else")), Spawn);
    Build.Class(Spawn, TEXT("Class"), LightClass);
    Build.Default(Spawn, TEXT("CollisionHandlingOverride"), TEXT("AlwaysSpawn"));
    auto* Transform = Build.Call(Actor, TEXT("GetTransform"));
    Build.Input(Transform, TEXT("self"), Source);
    Build.Input(Spawn, TEXT("SpawnTransform"), Build.Out(Transform));

    auto* Valid = Build.Call(UKismetSystemLibrary::StaticClass(), TEXT("IsValid"));
    Build.Input(Valid, TEXT("Object"), Build.Out(Spawn));
    auto* Spawned = Build.Branch(Build.Out(Spawn, TEXT("then")), Build.Out(Valid));
    auto* Attach = Build.Call(Actor, TEXT("K2_AttachToActor"));
    Build.Connect(RenewLight(Build, Build.Out(Spawned, TEXT("then")), Build.Out(Spawn), true), Attach);
    Build.Input(Attach, TEXT("self"), Build.Out(Spawn));
    Build.Input(Attach, TEXT("ParentActor"), Source);
    Build.Default(Attach, TEXT("LocationRule"), TEXT("SnapToTarget"));
    Build.Default(Attach, TEXT("RotationRule"), TEXT("SnapToTarget"));
    Build.Default(Attach, TEXT("ScaleRule"), TEXT("KeepWorld"));
    Build.Default(Attach, TEXT("bWeldSimulatedBodies"), TEXT("false"));
}

UEdGraphPin* CheckStatus(FGraph& Build, UEdGraphPin* Exec, UEdGraphPin* Source,
    UClass* Component, const TCHAR* Predicate)
{
    auto* GetComponent = Build.Call(AActor::StaticClass(), TEXT("GetComponentByClass"));
    Build.Input(GetComponent, TEXT("self"), Source);
    Build.Class(GetComponent, TEXT("ComponentClass"), Component);
    auto* Cast = Build.Make<UK2Node_DynamicCast>([&](UK2Node_DynamicCast* Node) {
        Node->TargetType = Component;
    });
    Build.Connect(Exec, Cast);
    Build.Wire(Build.Out(GetComponent), Cast->GetCastSourcePin());

    auto* State = Build.Call(Component, Predicate);
    Build.Input(State, TEXT("self"), Cast->GetCastResultPin());
    return Build.Out(Build.Branch(Cast->GetValidCastPin(), Build.Out(State)), TEXT("then"));
}

void Scan(FGraph& Build, UEdGraph* LoopMacro, UEdGraphPin* Start, UEdGraphPin* View,
    UClass* SourceClass, UClass* LightClass, bool bEnemy, UClass* Temperature, UClass* Health)
{
    Build.NextRow();
    auto* Enabled = Build.Branch(Start, Build.Get(bEnemy ? TEXT("EnemyLightsEnabled") : TEXT("StickyLightsEnabled")));
    auto* Actors = Build.Call(UGameplayStatics::StaticClass(), TEXT("GetAllActorsOfClass"));
    Build.Connect(Build.Set(Build.Out(Enabled, TEXT("then")), TEXT("RemainingLights"),
        bEnemy ? TEXT("18") : TEXT("24")), Actors);
    Build.Class(Actors, TEXT("ActorClass"), SourceClass);

    auto* Loop = Build.ForEach(LoopMacro, Build.Out(Actors, TEXT("then")), Build.Out(Actors, TEXT("OutActors")));
    UEdGraphPin* Source = Build.Out(Loop, TEXT("Array Element"));
    auto* Distance = Build.Call(AActor::StaticClass(), TEXT("GetDistanceTo"));
    Build.Input(Distance, TEXT("self"), Source);
    Build.Input(Distance, TEXT("OtherActor"), View);
    auto* InRange = Build.Call(UKismetMathLibrary::StaticClass(), TEXT("Less_FloatFloat"));
    Build.Input(InRange, TEXT("A"), Build.Out(Distance));
    Build.Default(InRange, TEXT("B"), *FString::SanitizeFloat(MaxDistance));
    UEdGraphPin* Ready = Build.Out(Build.Branch(Build.Out(Loop, TEXT("LoopBody")), Build.Out(InRange)), TEXT("then"));

    if (bEnemy)
    {
        Ready = CheckStatus(Build, Ready, Source, Temperature, TEXT("IsOnFire"));
        Ready = CheckStatus(Build, Ready, Source, Health, TEXT("IsAlive"));
    }
    else
    {
        // The native StickyFlame keeps its flame effect in a particle component.
        Ready = CheckStatus(Build, Ready, Source, UParticleSystemComponent::StaticClass(), TEXT("IsActive"));
    }

    auto* HasBudget = Build.Call(UKismetMathLibrary::StaticClass(), TEXT("Greater_IntInt"));
    Build.Input(HasBudget, TEXT("A"), Build.Get(TEXT("RemainingLights")));
    Build.Default(HasBudget, TEXT("B"), TEXT("0"));
    auto* WithinBudget = Build.Branch(Ready, Build.Out(HasBudget));
    auto* Subtract = Build.Call(UKismetMathLibrary::StaticClass(), TEXT("Subtract_IntInt"));
    Build.Input(Subtract, TEXT("A"), Build.Get(TEXT("RemainingLights")));
    Build.Default(Subtract, TEXT("B"), TEXT("1"));
    auto* Deduct = Build.Setter(Build.Out(WithinBudget, TEXT("then")), TEXT("RemainingLights"));
    Build.Input(Deduct, TEXT("RemainingLights"), Build.Out(Subtract));

    Illuminate(Build, LoopMacro, Build.Out(Deduct, TEXT("then")), Source, LightClass);
}

struct FSetting
{
    const TCHAR* Widget;
    const TCHAR* Label;
    const TCHAR* Variable;
    const TCHAR* DisabledSlot;
};

const FSetting Settings[] = {
    {TEXT("BurningEnemies"), TEXT("Burning enemies"), TEXT("EnemyLightsEnabled"), TEXT("FlameLight_EnemyLightsOff")},
    {TEXT("StickyFlames"), TEXT("CRSPR Sticky Flames"), TEXT("StickyLightsEnabled"), TEXT("FlameLight_StickyLightsOff")}
};

void SetSlot(FGraph& Build, UK2Node_CallFunction* Node, const FSetting& Setting)
{
    Build.Default(Node, TEXT("SlotName"), Setting.DisabledSlot);
    Build.Default(Node, TEXT("UserIndex"), TEXT("0"));
}

UEdGraphPin* ReadSetting(FGraph& Build, UEdGraphPin* Exec, const FSetting& Setting, UEdGraphPin*& Enabled)
{
    auto* Exists = Build.Call(UGameplayStatics::StaticClass(), TEXT("DoesSaveGameExist"));
    SetSlot(Build, Exists, Setting);
    Build.Connect(Exec, Exists);
    auto* Invert = Build.Call(UKismetMathLibrary::StaticClass(), TEXT("Not_PreBool"));
    Build.Input(Invert, TEXT("A"), Build.Out(Exists));
    Enabled = Build.Out(Invert);
    return Build.Out(Exists, TEXT("then"));
}

void ReadSettings(FGraph& Build, UEdGraphPin* Exec)
{
    for (const FSetting& Setting : Settings)
    {
        UEdGraphPin* Enabled = nullptr;
        auto* SetEnabled = Build.Setter(ReadSetting(Build, Exec, Setting, Enabled), Setting.Variable);
        Build.Input(SetEnabled, Setting.Variable, Enabled);
        Exec = Build.Out(SetEnabled, TEXT("then"));
    }
}

UEdGraphPin* SyncCheckbox(FGraph& Build, UEdGraphPin* Exec, const FSetting& Setting)
{
    UEdGraphPin* Enabled = nullptr;
    UEdGraphPin* Read = ReadSetting(Build, Exec, Setting, Enabled);
    auto* SetChecked = Build.Call(UCheckBox::StaticClass(), TEXT("SetIsChecked"));
    Build.Connect(Read, SetChecked);
    Build.Input(SetChecked, TEXT("self"), Build.Get(Setting.Widget));
    Build.Input(SetChecked, TEXT("InIsChecked"), Enabled);
    return Build.Out(SetChecked, TEXT("then"));
}

void ReloadMissionSettings(FGraph& Build, UEdGraphPin* Exec, UEdGraph* LoopMacro, UClass* Mission)
{
    auto* Actors = Build.Call(UGameplayStatics::StaticClass(), TEXT("GetAllActorsOfClass"));
    Build.Connect(Exec, Actors);
    Build.Class(Actors, TEXT("ActorClass"), Mission);
    auto* Loop = Build.ForEach(LoopMacro, Build.Out(Actors, TEXT("then")), Build.Out(Actors, TEXT("OutActors")));
    auto* Cast = Build.Make<UK2Node_DynamicCast>([&](UK2Node_DynamicCast* Node) {
        Node->TargetType = Mission;
    });
    Build.Connect(Build.Out(Loop, TEXT("LoopBody")), Cast);
    Build.Wire(Build.Out(Loop, TEXT("Array Element")), Cast->GetCastSourcePin());
    auto* Reload = Build.Call(Mission, TEXT("ReloadFlameSettings"));
    Build.Connect(Cast->GetValidCastPin(), Reload);
    Build.Input(Reload, TEXT("self"), Cast->GetCastResultPin());
}

UBlueprint* CreateSettingsWidget(const TCHAR* Name, UClass* Flag, UClass* Mission, UEdGraph* LoopMacro)
{
    const FString Path = FString(Root) + Name;
    auto* Widget = CastChecked<UWidgetBlueprint>(FKismetEditorUtilities::CreateBlueprint(UUserWidget::StaticClass(),
        CreatePackage(*Path), Name, BPTYPE_Normal, UWidgetBlueprint::StaticClass(),
        UWidgetBlueprintGeneratedClass::StaticClass()));
    auto* Layout = Widget->WidgetTree->ConstructWidget<UVerticalBox>(UVerticalBox::StaticClass(), TEXT("Settings"));
    Widget->WidgetTree->RootWidget = Layout;
    for (const FSetting& Setting : Settings)
    {
        auto* Check = Widget->WidgetTree->ConstructWidget<UCheckBox>(UCheckBox::StaticClass(), Setting.Widget);
        Check->bIsVariable = true;
        auto* Label = Widget->WidgetTree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass());
        Label->SetText(FText::FromString(Setting.Label));
        Check->AddChild(Label);
        Layout->AddChild(Check);
    }

    FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Widget);
    FGraph Build{FBlueprintEditorUtils::FindEventGraph(Widget)};
    TArray<UK2Node_Event*> DefaultEvents;
    Build.Graph->GetNodesOfClass(DefaultEvents);
    for (UK2Node_Event* Node : DefaultEvents)
    {
        FBlueprintEditorUtils::RemoveNode(Widget, Node, true);
    }
    auto* Construct = Build.Make<UK2Node_Event>([](UK2Node_Event* Event) {
        Event->EventReference.SetExternalMember(TEXT("Construct"), UUserWidget::StaticClass());
        Event->bOverrideFunction = true;
    });
    auto* InitPage = Build.Out(Construct, TEXT("then"));

    for (const FSetting& Setting : Settings)
    {
        InitPage = SyncCheckbox(Build, InitPage, Setting);
    }

    for (const FSetting& Setting : Settings)
    {
        Build.NextRow();
        const auto* Check = FindFProperty<FObjectProperty>(Widget->SkeletonGeneratedClass, Setting.Widget);
        const auto* Delegate = FindFProperty<FMulticastDelegateProperty>(UCheckBox::StaticClass(), TEXT("OnCheckStateChanged"));
        if (!Check || !Delegate)
        {
            UE_LOG(LogFlameLightEditor, Error, TEXT("Could not bind settings checkbox %s."), Setting.Widget);
            return nullptr;
        }
        auto* Changed = Build.Make<UK2Node_ComponentBoundEvent>([&](UK2Node_ComponentBoundEvent* Event) {
            Event->InitializeComponentBoundEventParams(Check, Delegate);
        });
        auto* IsEnabled = Build.Branch(Build.Out(Changed, TEXT("then")), Build.Out(Changed, TEXT("bIsChecked")));

        auto* Delete = Build.Call(UGameplayStatics::StaticClass(), TEXT("DeleteGameInSlot"));
        SetSlot(Build, Delete, Setting);
        Build.Connect(Build.Out(IsEnabled, TEXT("then")), Delete);
        ReloadMissionSettings(Build, SyncCheckbox(Build, Build.Out(Delete, TEXT("then")), Setting), LoopMacro, Mission);

        auto* CreateFlag = Build.Call(UGameplayStatics::StaticClass(), TEXT("CreateSaveGameObject"));
        Build.Connect(Build.Out(IsEnabled, TEXT("else")), CreateFlag);
        Build.Class(CreateFlag, TEXT("SaveGameClass"), Flag);
        auto* SaveFlag = Build.Call(UGameplayStatics::StaticClass(), TEXT("SaveGameToSlot"));
        Build.Connect(Build.Out(CreateFlag, TEXT("then")), SaveFlag);
        Build.Input(SaveFlag, TEXT("SaveGameObject"), Build.Out(CreateFlag));
        SetSlot(Build, SaveFlag, Setting);
        ReloadMissionSettings(Build, SyncCheckbox(Build, Build.Out(SaveFlag, TEXT("then")), Setting), LoopMacro, Mission);
    }

    FKismetEditorUtilities::CompileBlueprint(Widget);
    return Build.Valid && Widget->Status != BS_Error ? Widget : nullptr;
}

bool Save(UBlueprint* Blueprint)
{
    UPackage* Package = Blueprint->GetOutermost();
    const FString Filename = FPackageName::LongPackageNameToFilename(Package->GetName(),
        FPackageName::GetAssetPackageExtension());
    if (!IFileManager::Get().MakeDirectory(*FPaths::GetPath(Filename), true))
    {
        UE_LOG(LogFlameLightEditor, Error, TEXT("Cannot create the output directory for %s."), *Filename);
        return false;
    }
    Package->MarkPackageDirty();
    if (!UPackage::SavePackage(Package, Blueprint, RF_Public | RF_Standalone, *Filename))
    {
        return false;
    }
    FAssetRegistryModule::AssetCreated(Blueprint);
    return true;
}

void Generate()
{
    const TCHAR* Names[] = {
        TEXT("BP_BurningEnemyLight"), TEXT("BP_StickyFlameLight"), TEXT("InitCave"),
        TEXT("BP_FlameLightSettingFlag"), TEXT("WBP_FlameLightSettings")
    };
    for (const TCHAR* Name : Names)
    {
        const FString Package = FString(Root) + Name;
        if (FindPackage(nullptr, *Package) || FPackageName::DoesPackageExist(Package))
        {
            UE_LOG(LogFlameLightEditor, Error, TEXT("Move the existing generated asset out of %s before regenerating."), *Package);
            return;
        }
    }

    UClass* Sticky = LoadClass<AActor>(nullptr, StickyPath);
    UClass* Enemy = FindObject<UClass>(nullptr, TEXT("/Script/FSD.EnemyPawn"));
    UClass* Temperature = FindObject<UClass>(nullptr, TEXT("/Script/FSD.TemperatureComponent"));
    UClass* Health = FindObject<UClass>(nullptr, TEXT("/Script/FSD.EnemyHealthComponent"));
    auto* Loop = LoadObject<UEdGraph>(nullptr, TEXT("/Engine/EditorBlueprintResources/StandardMacros.StandardMacros:ForEachLoop"));
    if (!Sticky || !Enemy || !Temperature || !Health || !Loop)
    {
        UE_LOG(LogFlameLightEditor, Error, TEXT("The FSD class stubs, CRSPR Sticky Flame Blueprint and engine ForEachLoop macro are required."));
        return;
    }

    UBlueprint* EnemyLight = CreateLight(Names[0], 7.0f, 450.0f, 32.0f);
    UBlueprint* StickyLight = CreateLight(Names[1], 5.0f, 350.0f, 24.0f);
    UBlueprint* Init = CreateBlueprint(Names[2]);
    UBlueprint* SettingFlag = CreateBlueprint(Names[3], USaveGame::StaticClass());
    FEdGraphPinType Bool;
    Bool.PinCategory = UEdGraphSchema_K2::PC_Boolean;
    FBlueprintEditorUtils::AddMemberVariable(Init, TEXT("EnemyLightsEnabled"), Bool, TEXT("true"));
    FBlueprintEditorUtils::AddMemberVariable(Init, TEXT("StickyLightsEnabled"), Bool, TEXT("true"));
    FBlueprintEditorUtils::AddMemberVariable(Init, TEXT("FoundLight"), Bool, TEXT("false"));
    FEdGraphPinType Integer;
    Integer.PinCategory = UEdGraphSchema_K2::PC_Int;
    FBlueprintEditorUtils::AddMemberVariable(Init, TEXT("RemainingLights"), Integer, TEXT("0"));
    FBlueprintEditorUtils::MarkBlueprintAsStructurallyModified(Init);

    FGraph Build{FBlueprintEditorUtils::FindEventGraph(Init)};
    TArray<UK2Node_Event*> DefaultEvents;
    Build.Graph->GetNodesOfClass(DefaultEvents);
    for (UK2Node_Event* Node : DefaultEvents)
    {
        FBlueprintEditorUtils::RemoveNode(Init, Node, true);
    }
    auto* Tick = Build.Make<UK2Node_Event>([](UK2Node_Event* Event) {
        Event->EventReference.SetExternalMember(TEXT("ReceiveTick"), AActor::StaticClass());
        Event->bOverrideFunction = true;
    });

    auto* Camera = Build.Call(UGameplayStatics::StaticClass(), TEXT("GetPlayerCameraManager"));
    auto* Valid = Build.Call(UKismetSystemLibrary::StaticClass(), TEXT("IsValid"));
    Build.Input(Valid, TEXT("Object"), Build.Out(Camera));
    auto* LocalView = Build.Branch(Build.Out(Tick, TEXT("then")), Build.Out(Valid));
    auto* Sequence = Build.Make<UK2Node_ExecutionSequence>();
    Build.Connect(Build.Out(LocalView, TEXT("then")), Sequence);
    Scan(Build, Loop, Sequence->GetThenPinGivenIndex(0), Build.Out(Camera), Enemy, EnemyLight->GeneratedClass,
        true, Temperature, Health);
    Scan(Build, Loop, Sequence->GetThenPinGivenIndex(1), Build.Out(Camera), Sticky, StickyLight->GeneratedClass,
        false, nullptr, nullptr);

    Build.NextRow();
    auto* Begin = Build.Make<UK2Node_Event>([](UK2Node_Event* Event) {
        Event->EventReference.SetExternalMember(TEXT("ReceiveBeginPlay"), AActor::StaticClass());
        Event->bOverrideFunction = true;
    });
    ReadSettings(Build, Build.Out(Begin, TEXT("then")));

    Build.NextRow();
    auto* Reload = Build.Make<UK2Node_CustomEvent>([](UK2Node_CustomEvent* Event) {
        Event->CustomFunctionName = TEXT("ReloadFlameSettings");
    });
    ReadSettings(Build, Build.Out(Reload, TEXT("then")));

    FBlueprintEditorUtils::MarkBlueprintAsModified(Init);
    FKismetEditorUtilities::CompileBlueprint(Init);
    if (!Build.Valid || Init->Status == BS_Error || EnemyLight->Status == BS_Error
        || StickyLight->Status == BS_Error || SettingFlag->Status == BS_Error)
    {
        UE_LOG(LogFlameLightEditor, Error, TEXT("Blueprint generation failed. No assets were saved."));
        return;
    }

    UBlueprint* SettingsPage = CreateSettingsWidget(Names[4], SettingFlag->GeneratedClass, Init->GeneratedClass, Loop);
    if (!SettingsPage)
    {
        UE_LOG(LogFlameLightEditor, Error, TEXT("Settings widget generation failed. No assets were saved."));
        return;
    }

    auto* Defaults = Init->GeneratedClass->GetDefaultObject<AActor>();
    Defaults->PrimaryActorTick.bCanEverTick = true;
    Defaults->PrimaryActorTick.bStartWithTickEnabled = true;
    Defaults->PrimaryActorTick.bAllowTickOnDedicatedServer = false;
    Defaults->PrimaryActorTick.TickInterval = ScanInterval;

    if (Save(EnemyLight) && Save(StickyLight) && Save(SettingFlag) && Save(Init) && Save(SettingsPage))
    {
        UE_LOG(LogFlameLightEditor, Display, TEXT("Generated Flame Light assets in /Game/FlameLight."));
    }
    else
    {
        UE_LOG(LogFlameLightEditor, Error, TEXT("Failed to save one or more Flame Light assets."));
    }
}

FAutoConsoleCommand GenerateCommand(TEXT("FlameLight.Generate"), TEXT("Create Flame Light Blueprints in the FSD project"), FConsoleCommandDelegate::CreateStatic(Generate));
}

IMPLEMENT_MODULE(FDefaultModuleImpl, FlameLightEditor)
