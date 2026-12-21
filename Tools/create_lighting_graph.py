"""Build a UE4 Blueprint clipboard graph for the Flame Light mission actor."""

import argparse
import uuid
from pathlib import Path


TOOLS = Path(__file__).resolve().parent
OUTPUT = TOOLS.parent / ".toolchain" / "flame-light-graph.txt"
ACTOR = "/Script/Engine.Actor"
CORE_OBJECT = "/Script/CoreUObject.Object"
TEMP = "/Script/FSD.TemperatureComponent"
HEALTH = "/Script/FSD.EnemyHealthComponent"
PARTICLES = "/Script/Engine.ParticleSystemComponent"
STICKY_FLAME_CLASS = "/Game/WeaponsNTools/FlameThrower/BP_StickyFlame.BP_StickyFlame_C"
TRANSFORM = ("struct", "/Script/CoreUObject.Transform")
VECTOR = ("struct", "/Script/CoreUObject.Vector")
ARRAY = ("object", ACTOR, True)
NODES = []
SETTINGS = (
    ("EnemyLightsEnabled", "FlameLight_EnemyLightsOff"),
    ("StickyLightsEnabled", "FlameLight_StickyLightsOff"),
)
INTENSITY_MEMBER = "LightIntensityScale"
INTENSITY_SLOT = "FlameLight_Intensity"
RADIUS_MEMBER = "LightRadiusScale"
RADIUS_SLOT = "FlameLight_Radius"
FLOAT_SETTINGS = ((INTENSITY_MEMBER, INTENSITY_SLOT, "0.25"),
                  (RADIUS_MEMBER, RADIUS_SLOT, "0.5"))
DEFAULT_LIGHT_SCALE = "3.0"
MAX_LIGHT_SCALE = "6.0"
SAVE_FLAG = "/Game/FlameLight/BP_FlameLightSettingFlag.BP_FlameLightSettingFlag_C"
POINT_LIGHT = "/Script/Engine.PointLightComponent"
BASE_INTENSITY = {"BP_BurningEnemyLight": "20.0", "BP_StickyFlameLight": "16.0"}
BASE_RADIUS = {"BP_BurningEnemyLight": "450.0", "BP_StickyFlameLight": "350.0"}
STICKY_LIGHT_SPACING = "150.0"


def q(value):
    return '"{}"'.format(str(value).replace("\\", "\\\\").replace('"', '\\"'))


class Pin:
    def __init__(self, node, name, kind, output, default, obj, hidden):
        self.node = node
        self.id = uuid.uuid4().hex.upper()
        self.name = name
        self.kind = (kind,) if isinstance(kind, str) else kind
        self.output = output
        self.default = default
        self.obj = obj
        self.hidden = hidden
        self.links = []

    def serialize(self):
        category = self.kind[0]
        fields = ["PinId=" + self.id, "PinName=" + q(self.name)]
        if self.output:
            fields.append('Direction="EGPD_Output"')
        fields.append("PinType.PinCategory=" + q(category))
        if len(self.kind) > 1 and self.kind[1]:
            path = self.kind[1]
            type_name = {
                "struct": "ScriptStruct",
                "byte": "Enum",
            }.get(category, "BlueprintGeneratedClass" if path.startswith("/Game/") else "Class")
            fields.append("PinType.PinSubCategoryObject={}\x27{}\x27".format(type_name, q(path)))
        if len(self.kind) > 2 and self.kind[2]:
            fields.append("PinType.ContainerType=Array")
        if self.default is not None:
            fields.append("DefaultValue=" + q(self.default))
        if self.obj:
            fields.append("DefaultObject=" + q(self.obj))
        if self.hidden:
            fields.append("bHidden=True")
        if self.links:
            fields.append("LinkedTo=({})".format("".join(
                "{} {},".format(pin.node.name, pin.id) for pin in self.links
            )))
        return "   CustomProperties Pin ({},)".format(",".join(fields))


class Node:
    def __init__(self, kind, x, y, attributes=(), module="BlueprintGraph"):
        self.kind = "K2Node_" + kind
        self.module = module
        self.name = "{}_{}".format(self.kind, len(NODES))
        self.x = x
        self.y = y
        self.attributes = attributes
        self.pins = {}
        NODES.append(self)

    def pin(self, name, kind, output=False, default=None, obj=None, hidden=False):
        pin = Pin(self, name, kind, output, default, obj, hidden)
        self.pins[name] = pin
        return pin

    def serialize(self):
        lines = ['Begin Object Class=/Script/{}.{} Name={}'.format(self.module, self.kind, q(self.name))]
        lines.extend("   " + attr for attr in self.attributes)
        lines.extend((
            "   NodePosX={}".format(self.x),
            "   NodePosY={}".format(self.y),
            "   NodeGuid=" + uuid.uuid4().hex.upper(),
        ))
        lines.extend(pin.serialize() for pin in self.pins.values())
        lines.append("End Object")
        return "\n".join(lines)


def connect(output, target):
    assert output.output and not target.output
    assert not target.links or target.kind == ("exec",), target.name
    output.links.append(target)
    target.links.append(output)


def call(owner, method, x, y, target=None, flow=None, library=False, kind="CallFunction"):
    path = "/Script/" + (owner if "." in owner else "Engine." + owner)
    node = Node(kind, x, y, (
        'FunctionReference=(MemberParent=Class\x27{}\x27,MemberName={})'.format(q(path), q(method)),
    ))
    if target:
        connect(target, node.pin("self", ("object", path)))
    elif library:
        node.pin("self", ("object", path), obj="/Script/Engine.Default__" + owner, hidden=True)
    if flow:
        connect(flow, node.pin("execute", "exec"))
        node.pin("then", "exec", output=True)
    return node


def branch(flow, condition, x, y):
    node = Node("IfThenElse", x, y)
    connect(flow, node.pin("execute", "exec"))
    connect(condition, node.pin("Condition", "bool", default="true"))
    return node.pin("then", "exec", output=True), node.pin("else", "exec", output=True)


def enabled_setting(flow, name, x, y):
    get = Node("VariableGet", x, y + 225, (
        'VariableReference=(MemberName={},bSelfContext=True)'.format(q(name)),
    ))
    enabled, _ = branch(flow, get.pin(name, "bool", output=True), x + 225, y)
    return enabled


def read_setting(flow, name, slot, x, y):
    exists = call("GameplayStatics", "DoesSaveGameExist", x, y, flow=flow, library=True)
    exists.pin("SlotName", "string", default=slot)
    exists.pin("UserIndex", "int", default="0")
    invert = call("KismetMathLibrary", "Not_PreBool", x + 295, y + 175, library=True)
    connect(exists.pin("ReturnValue", "bool", output=True), invert.pin("A", "bool", default="false"))
    assign = Node("VariableSet", x + 520, y, (
        'VariableReference=(MemberName={},bSelfContext=True)'.format(q(name)),
    ))
    connect(exists.pins["then"], assign.pin("execute", "exec"))
    connect(invert.pin("ReturnValue", "bool", output=True), assign.pin(name, "bool", default="true"))
    return assign.pin("then", "exec", output=True)


def get_variable(name, kind, x, y, owner=None, target=None):
    reference = 'VariableReference=(MemberName={},bSelfContext=True)'.format(q(name))
    if owner:
        reference = 'VariableReference=(MemberParent=BlueprintGeneratedClass\x27{}\x27,MemberName={})'.format(q(owner), q(name))
    get = Node("VariableGet", x, y, (reference,))
    if target:
        connect(target, get.pin("self", ("object", owner)))
    return get.pin(name, kind, output=True)


def set_variable(name, kind, flow, value, x, y, owner=None, target=None):
    reference = 'VariableReference=(MemberName={},bSelfContext=True)'.format(q(name))
    if owner:
        reference = 'VariableReference=(MemberParent=BlueprintGeneratedClass\x27{}\x27,MemberName={})'.format(q(owner), q(name))
    assign = Node("VariableSet", x, y, (reference,))
    connect(flow, assign.pin("execute", "exec"))
    if target:
        connect(target, assign.pin("self", ("object", owner)))
    value_pin = assign.pin(name, kind, default=value if isinstance(value, str) else None)
    if not isinstance(value, str):
        connect(value, value_pin)
    return assign.pin("then", "exec", output=True)


def cast_save_flag(value, flow, x, y):
    cast = Node("DynamicCast", x, y, (
        'TargetType=BlueprintGeneratedClass\x27{}\x27'.format(q(SAVE_FLAG)),
        "bIsPureCast=False",
    ))
    connect(flow, cast.pin("execute", "exec"))
    connect(value, cast.pin("Object", ("object", CORE_OBJECT)))
    return (cast.pin("then", "exec", output=True), cast.pin("CastFailed", "exec", output=True),
            cast.pin("AsBP Flame Light Setting Flag", ("object", SAVE_FLAG), output=True))


def read_float_setting(flow, member, slot, minimum, x, y):
    exists = call("GameplayStatics", "DoesSaveGameExist", x, y, flow=flow, library=True)
    exists.pin("SlotName", "string", default=slot)
    exists.pin("UserIndex", "int", default="0")
    found, absent = branch(exists.pins["then"], exists.pin("ReturnValue", "bool", output=True), x + 240, y)
    load = call("GameplayStatics", "LoadGameFromSlot", x + 450, y, flow=found, library=True)
    load.pin("SlotName", "string", default=slot)
    load.pin("UserIndex", "int", default="0")
    loaded, missing, flag = cast_save_flag(load.pin("ReturnValue", ("object", "/Script/Engine.SaveGame"), output=True),
                                          load.pins["then"], x + 700, y)
    strength = get_variable(member, "float", x + 900, y + 115, SAVE_FLAG, flag)
    clamp = call("KismetMathLibrary", "FClamp", x + 1150, y + 115, library=True)
    connect(strength, clamp.pin("Value", "float"))
    clamp.pin("Min", "float", default=minimum)
    clamp.pin("Max", "float", default=MAX_LIGHT_SCALE)
    return (loaded, (absent, missing), clamp.pin("ReturnValue", "float", output=True))


def read_settings(flow, x, y):
    for index, (name, slot) in enumerate(SETTINGS):
        flow = read_setting(flow, name, slot, x + index * 740, y)
    outputs = (flow,)
    for index, (member, slot, minimum) in enumerate(FLOAT_SETTINGS):
        start = x + 1490 + index * 1670
        loaded, missing, value = read_float_setting(outputs[0], member, slot, minimum, start, y)
        for previous in outputs[1:]:
            connect(previous, outputs[0].links[0])
        ready = set_variable(member, "float", loaded, value, start + 1400, y)
        fallback = set_variable(member, "float", missing[0], DEFAULT_LIGHT_SCALE, start + 1400, y + 280)
        connect(missing[1], fallback.node.pins["execute"])
        outputs = (ready, fallback)
    return outputs


def foreach(flow, array, x, y):
    node = Node("MacroInstance", x, y, (
        'MacroGraphReference=(MacroGraph=EdGraph\x27"/Engine/EditorBlueprintResources/StandardMacros.StandardMacros:ForEachLoop"\x27,'
        'GraphBlueprint=Blueprint\x27"/Engine/EditorBlueprintResources/StandardMacros.StandardMacros"\x27,'
        'GraphGuid=99DBFD5540A796041F72A5A9DA655026)',
        'ResolvedWildcardType=(PinCategory="object",PinSubCategoryObject=Class\x27"/Script/Engine.Actor"\x27,ContainerType=Array)',
    ))
    connect(flow, node.pin("Exec", "exec"))
    connect(array, node.pin("Array", ARRAY))
    node.pin("Array Index", "int", output=True)
    node.pin("Completed", "exec", output=True)
    return node.pin("LoopBody", "exec", output=True), node.pin("Array Element", ("object", ACTOR), output=True)


def actors(flow, actor_class, x, y):
    node = call("GameplayStatics", "GetAllActorsOfClass", x, y, flow=flow, library=True)
    node.pin("WorldContextObject", ("object", CORE_OBJECT), hidden=True)
    node.pin("ActorClass", ("class", ACTOR), obj=actor_class)
    return node.pins["then"], node.pin("OutActors", ARRAY, output=True)


def is_valid(value, x, y):
    node = call("KismetSystemLibrary", "IsValid", x, y, library=True)
    connect(value, node.pin("Object", ("object", CORE_OBJECT)))
    return node.pin("ReturnValue", "bool", output=True)


def check_component(flow, source, component, owner, method, x, y):
    node = call("Actor", "GetComponentByClass", x, y + 225, target=source)
    node.pin("ComponentClass", ("class", "/Script/Engine.ActorComponent"), obj=component)
    value = node.pin("ReturnValue", ("object", component), output=True)
    exists, _ = branch(flow, is_valid(value, x + 235, y + 225), x + 460, y)
    state = call(owner, method, x + 680, y + 225, target=value)
    allowed, _ = branch(exists, state.pin("ReturnValue", "bool", output=True), x + 900, y)
    return allowed


def less_than(value, kind, limit, x, y):
    fn = "Less_FloatFloat" if kind == "float" else "Less_IntInt"
    node = call("KismetMathLibrary", fn, x, y, library=True)
    connect(value, node.pin("A", kind))
    node.pin("B", kind, default=limit)
    return node.pin("ReturnValue", "bool", output=True)


def count(array, x, y):
    node = call("KismetArrayLibrary", "Array_Length", x, y, library=True, kind="CallArrayFunction")
    connect(array, node.pin("TargetArray", ARRAY))
    return node.pin("ReturnValue", "int", output=True)


def scaled_setting(member, baseline, x, y):
    scale = get_variable(member, "float", x, y)
    multiply = call("KismetMathLibrary", "Multiply_FloatFloat", x + 235, y, library=True)
    connect(scale, multiply.pin("A", "float"))
    multiply.pin("B", "float", default=baseline)
    return multiply.pin("ReturnValue", "float", output=True)


def renew(flow, light, x, y, light_name):
    node = call("Actor", "SetLifeSpan", x, y, target=light, flow=flow)
    node.pin("InLifespan", "float", default="0.28")
    if light_name is None:
        return node.pins["then"]
    component = call("Actor", "GetComponentByClass", x + 230, y + 240, target=light)
    component.pin("ComponentClass", ("class", "/Script/Engine.ActorComponent"), obj=POINT_LIGHT)
    component_value = component.pin("ReturnValue", ("object", POINT_LIGHT), output=True)
    strength = scaled_setting(INTENSITY_MEMBER, BASE_INTENSITY[light_name], x + 230, y + 400)
    intensity = call("LightComponent", "SetIntensity", x + 690, y, target=component_value, flow=node.pins["then"])
    connect(strength, intensity.pin("NewIntensity", "float"))
    reach = scaled_setting(RADIUS_MEMBER, BASE_RADIUS[light_name], x + 230, y + 550)
    radius = call("LocalLightComponent", "SetAttenuationRadius", x + 940, y,
                  target=component_value, flow=intensity.pins["then"])
    connect(reach, radius.pin("NewRadius", "float"))
    return radius.pins["then"]


def make_light(flow, source, light_class, height, y, light_name):
    transform = call("Actor", "GetTransform", 5540, y + 260, target=source)
    spawn = Node("SpawnActorFromClass", 5780, y)
    connect(flow, spawn.pin("execute", "exec"))
    spawn.pin("Class", ("class", ACTOR), obj=light_class)
    connect(transform.pin("ReturnValue", TRANSFORM, output=True), spawn.pin("SpawnTransform", TRANSFORM))
    spawn.pin("CollisionHandlingOverride", ("byte", "/Script/Engine.ESpawnActorCollisionHandlingMethod"),
              default="AlwaysSpawn")
    spawn.pin("Owner", ("object", ACTOR))
    spawn.pin("Instigator", ("object", "/Script/Engine.Pawn"))
    spawned = spawn.pin("ReturnValue", ("object", light_class), output=True)
    flow, _ = branch(spawn.pin("then", "exec", output=True), is_valid(spawned, 6110, y + 260), 6340, y)
    flow = renew(flow, spawned, 6560, y, light_name)
    attach = call("Actor", "K2_AttachToActor", 7820, y, target=spawned, flow=flow)
    connect(source, attach.pin("ParentActor", ("object", ACTOR)))
    attach.pin("SocketName", "name", default="None")
    for name in ("LocationRule", "RotationRule", "ScaleRule"):
        attach.pin(name, ("byte", "/Script/Engine.EAttachmentRule"),
                   default="KeepWorld" if name == "ScaleRule" else "SnapToTarget")
    attach.pin("bWeldSimulatedBodies", "bool", default="false")
    offset = call("Actor", "K2_SetActorRelativeLocation", 8160, y, target=spawned, flow=attach.pins["then"])
    offset.pin("NewRelativeLocation", VECTOR, default="0.0,0.0,{}".format(height))
    offset.pin("bSweep", "bool", default="false")
    offset.pin("bTeleport", "bool", default="true")
    offset.pin("SweepHitResult", ("struct", "/Script/Engine.HitResult"), output=True)


def scan(flow, camera, source_class, light_name, height, statuses, y, with_settings):
    light_class = "/Game/FlameLight/{0}.{0}_C".format(light_name)
    scan_flow, sources = actors(flow, source_class, 1000, y)
    actor_flow, source = foreach(scan_flow, sources, 1340, y)
    distance = call("Actor", "GetDistanceTo", 1560, y + 225, target=source)
    connect(camera, distance.pin("OtherActor", ("object", ACTOR)))
    near = less_than(distance.pin("ReturnValue", "float", output=True), "float", "2600.0", 1820, y + 225)
    eligible, _ = branch(actor_flow, near, 2040, y)
    for index, (comp, owner, method) in enumerate(statuses):
        eligible = check_component(eligible, source, comp, owner, method, 2260 + index * 950, y)

    attached = call("Actor", "GetAttachedActors", 4150, y + 250, target=source)
    attached.pin("bResetArray", "bool", default="true")
    filtered = call("KismetArrayLibrary", "FilterArray", 4390, y, flow=eligible, library=True)
    connect(attached.pin("OutActors", ARRAY, output=True), filtered.pin("TargetArray", ARRAY))
    filtered.pin("FilterClass", ("class", ACTOR), obj=light_class)
    matching = filtered.pin("FilteredArray", ARRAY, output=True)
    none = less_than(count(matching, 4580, y + 250), "int", "1", 4800, y + 250)
    add_flow, existing_flow = branch(filtered.pins["then"], none, 5020, y)
    existing, light = foreach(existing_flow, matching, 5270, y + 450)
    configured_light = light_name if with_settings else None
    renew(existing, light, 5530, y + 450, configured_light)

    create_flow = add_flow
    if source_class == STICKY_FLAME_CLASS:
        check_coverage, active = actors(add_flow, light_class, 5080, y - 300)
        location = call("Actor", "K2_GetActorLocation", 5330, y - 760, target=source)
        nearest = call("GameplayStatics", "FindNearestActor", 5600, y - 750, library=True)
        connect(location.pin("ReturnValue", VECTOR, output=True), nearest.pin("Origin", VECTOR))
        connect(active, nearest.pin("ActorsToCheck", ARRAY))
        uncovered = call("KismetMathLibrary", "GreaterEqual_FloatFloat", 5890, y - 750, library=True)
        connect(nearest.pin("Distance", "float", output=True), uncovered.pin("A", "float"))
        uncovered.pin("B", "float", default=STICKY_LIGHT_SPACING)
        # A nearby light already covers this patch.
        create_flow, _ = branch(check_coverage, uncovered.pin("ReturnValue", "bool", output=True), 6160, y - 300)
    make_light(create_flow, source, light_class, height, y, configured_light)


def build(with_settings=False):
    # The plain preview connects BeginPlay directly to this timer.
    timer = Node("CallFunction", 5430 if with_settings else 340, -510, (
        'FunctionReference=(MemberParent=Class\x27"/Script/Engine.KismetSystemLibrary"\x27,MemberName="K2_SetTimer")',
    ))
    timer.pin("execute", "exec")
    timer.pin("then", "exec", output=True)
    timer.pin("self", ("object", "/Script/Engine.KismetSystemLibrary"),
              obj="/Script/Engine.Default__KismetSystemLibrary", hidden=True)
    timer.pin("Object", ("object", CORE_OBJECT))
    timer.pin("FunctionName", "string", default="RefreshFlameLights")
    timer.pin("Time", "float", default="0.125")
    timer.pin("bLooping", "bool", default="true")
    timer.pin("InitialStartDelay", "float", default="0.0")
    timer.pin("InitialStartDelayVariance", "float", default="0.0")
    timer.pin("ReturnValue", ("struct", "/Script/Engine.TimerHandle"), output=True)

    if with_settings:
        # Connect BeginPlay to this sequence to load both settings before scanning.
        startup = Node("ExecutionSequence", 340, -510)
        startup.pin("execute", "exec")
        initial_flow = startup.pin("then_0", "exec", output=True)
        startup.pin("then_1", "exec", output=True)
        initial, fallback = read_settings(initial_flow, 620, -510)
        connect(initial, timer.pins["execute"])
        connect(fallback, timer.pins["execute"])
        reload = Node("CustomEvent", 340, -1130, ('CustomFunctionName="ReloadFlameSettings"',))
        read_settings(reload.pin("then", "exec", output=True), 620, -1130)

    event = Node("CustomEvent", 0, 0, ('CustomFunctionName="RefreshFlameLights"',))
    camera_node = call("GameplayStatics", "GetPlayerCameraManager", 0, 260, library=True)
    camera_node.pin("WorldContextObject", ("object", CORE_OBJECT), hidden=True)
    camera_node.pin("PlayerIndex", "int", default="0")
    camera = camera_node.pin("ReturnValue", ("object", "/Script/Engine.PlayerCameraManager"), output=True)
    local, _ = branch(event.pin("then", "exec", output=True), is_valid(camera, 250, 260), 480, 0)
    seq = Node("ExecutionSequence", 740, 0)
    connect(local, seq.pin("execute", "exec"))
    enemy_flow = seq.pin("then_0", "exec", output=True)
    sticky_flow = seq.pin("then_1", "exec", output=True)
    if with_settings:
        # Shift the scan rows to leave room for the two settings guards.
        enemy_flow = enabled_setting(enemy_flow, SETTINGS[0][0], 970, 0)
        sticky_flow = enabled_setting(sticky_flow, SETTINGS[1][0], 970, 1150)
        scan_start = len(NODES)
    scan(
        enemy_flow, camera, "/Script/Engine.Pawn",
        "BP_BurningEnemyLight", "32.0",
        ((TEMP, "FSD.TemperatureComponent", "IsOnFire"),
         (HEALTH, "FSD.HealthComponentBase", "IsAlive")),
        0, with_settings,
    )
    scan(
        sticky_flow, camera,
        STICKY_FLAME_CLASS,
        "BP_StickyFlameLight", "34.0",
        ((PARTICLES, "ActorComponent", "IsActive"),), 1150, with_settings,
    )
    if with_settings:
        for node in NODES[scan_start:]:
            node.x += 460


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--with-settings", action="store_true", help="Include persisted light settings.")
    args = parser.parse_args()
    build(args.with_settings)
    if args.with_settings:
        OUTPUT = OUTPUT.with_name("flame-light-settings-graph.txt")
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text("\n".join(node.serialize() for node in NODES) + "\n", encoding="utf-8")
    print("Wrote {} nodes to {}".format(len(NODES), OUTPUT))
