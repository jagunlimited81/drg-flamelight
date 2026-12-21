using UnrealBuildTool;

public class FlameLightEditor : ModuleRules
{
    public FlameLightEditor(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PrivateDependencyModuleNames.AddRange(new[]
        {
            "Core", "CoreUObject", "Engine", "UnrealEd", "BlueprintGraph",
            "KismetCompiler", "AssetRegistry", "UMG", "UMGEditor"
        });
    }
}
