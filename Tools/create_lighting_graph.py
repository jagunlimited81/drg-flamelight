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
INCENDIARY_CLASS = "/Game/WeaponsNTools/Grenades/Incendiary/BP_Grenade_Incendiary_Flame.BP_Grenade_Incendiary_Flame_C"
FLAMETHROWER_CLASS = "/Script/FSD.FlameThrowerItem"
CRSPR_CLASS = "/Game/WeaponsNTools/FlameThrower/WPN_FlameThrower.WPN_FlameThrower_C"
CRSPR_STOCK_RANGE = "1000.0"
FLAME_WALL_CLASS = "/Game/WeaponsNTools/FlameThrower/Projectile/PRJ_FlameWall.PRJ_FlameWall_C"
TRANSFORM = ("struct", "/Script/CoreUObject.Transform")
VECTOR = ("struct", "/Script/CoreUObject.Vector")
ROTATOR = ("struct", "/Script/CoreUObject.Rotator")
COLOR = ("struct", "/Script/CoreUObject.LinearColor")
HIT_RESULT = ("struct", "/Script/Engine.HitResult")
ARRAY = ("object", ACTOR, True)
NODES = []
FLICKER_SETTING = ("FireFlickerEnabled", "FlameLight_FireFlickerOff")
SETTINGS = (
    ("EnemyLightsEnabled", "FlameLight_EnemyLightsOff"),
    ("StickyLightsEnabled", "FlameLight_StickyLightsOff"),
    ("StreamLightsEnabled", "FlameLight_StreamLightsOff"),
    ("IncendiaryLightsEnabled", "FlameLight_IncendiaryLightsOff"),
    FLICKER_SETTING,
)
INTENSITY_MEMBER = "LightIntensityScale"
INTENSITY_SLOT = "FlameLight_Intensity"
RADIUS_MEMBER = "LightRadiusScale"
RADIUS_SLOT = "FlameLight_Radius"
DEFAULT_LIGHT_SCALE = "3.0"
MAX_LIGHT_SCALE = "6.0"
MISSING_LEGACY_SCALE = "-1.0"
STICKY_SCALE_DEFAULTS = {"Intensity": "0.5", "Radius": "2.0"}
LEGACY_HUE = ("LightHue", "FlameLight_Hue", "0.0", "360.0", "20.0")
HUE_SETTINGS = (
    ("CrsprHue", "FlameLight_CrsprHue", "0.0", "360.0", "20.0"),
    ("EnemyHue", "FlameLight_EnemyHue", "0.0", "360.0", "20.0"),
    ("IncendiaryHue", "FlameLight_IncendiaryHue", "0.0", "360.0", "20.0"),
)
LEGACY_SETTINGS = (
    (INTENSITY_MEMBER, INTENSITY_SLOT, "0.25", MAX_LIGHT_SCALE, MISSING_LEGACY_SCALE),
    (RADIUS_MEMBER, RADIUS_SLOT, "0.5", MAX_LIGHT_SCALE, MISSING_LEGACY_SCALE),
    LEGACY_HUE,
)
TUNING_GROUPS = (
    ("Stream", "CRSPR flame stream", "FlameStream", ("BP_FlameStreamLight", "BP_FlameStreamPulseLight")),
    ("Sticky", "CRSPR Sticky Flames", "StickyFlames", ("BP_StickyFlameLight",)),
    ("Incendiary", "Incendiary grenade", "Incendiary", ("BP_IncendiaryLight",)),
    ("Enemy", "Burning enemies", "BurningEnemies", ("BP_BurningEnemyLight",)),
)
SCALE_SETTINGS = tuple(
    (group + kind + "Scale", "FlameLight_" + group + kind, minimum, maximum,
     STICKY_SCALE_DEFAULTS[kind] if group == "Sticky" else DEFAULT_LIGHT_SCALE)
    for group, *_ in TUNING_GROUPS
    for kind, (_, _, minimum, maximum, _) in zip(("Intensity", "Radius"), LEGACY_SETTINGS)
)
FLOAT_SETTINGS = SCALE_SETTINGS + HUE_SETTINGS
ALL_FLOAT_SETTINGS = LEGACY_SETTINGS + FLOAT_SETTINGS
FALLBACK_SETTINGS = {
    **{member: (INTENSITY_MEMBER if member.endswith("IntensityScale") else RADIUS_MEMBER)
       for member, *_ in SCALE_SETTINGS},
    **{member: LEGACY_HUE[0] for member, *_ in HUE_SETTINGS},
}
LIGHT_TUNING = {
    light: (group + "IntensityScale", group + "RadiusScale")
    for group, _, _, lights in TUNING_GROUPS
    for light in lights
}
HUE_MEMBERS = {member for member, *_ in HUE_SETTINGS}
SAVE_FLAG = "/Game/FlameLight/BP_FlameLightSettingFlag.BP_FlameLightSettingFlag_C"
POINT_LIGHT = "/Script/Engine.PointLightComponent"
LIGHTS = {
    "BP_BurningEnemyLight": ("20.0", "450.0"),
    "BP_StickyFlameLight": ("16.0", "350.0"),
    "BP_FlameStreamLight": ("12.0", "190.0"),
    # Preserve average light per meter: the former 9 units per 350 cm
    # are now shared by two full-strength equivalents every 200 cm.
    "BP_FlameStreamPulseLight": ("2.57", "120.0"),
    "BP_IncendiaryLight": ("16.0", "400.0"),
}
LIGHT_HUES = {
    "BP_BurningEnemyLight": "EnemyHue",
    "BP_StickyFlameLight": "CrsprHue",
    "BP_FlameStreamLight": "CrsprHue",
    "BP_FlameStreamPulseLight": "CrsprHue",
    "BP_IncendiaryLight": "IncendiaryHue",
}
INCENDIARY_SPREAD_TIME = "3.0"
INCENDIARY_START_RADIUS = "0.12"
STICKY_LIGHT = "BP_StickyFlameLight"
FLICKER_LIGHTS = (STICKY_LIGHT, "BP_IncendiaryLight", "BP_BurningEnemyLight")
FLICKER_MIN = "0.96"
FLICKER_MAX = "1.04"
STICKY_LIGHT_SPACING = "150.0"
STICKY_LIFESPAN = "0.60"
STICKY_FADE_OUT = "0.43"
FADE_DURATION = "0.12"
LIGHT_LIFESPAN = "0.28"
STREAM_PULSE = "BP_FlameStreamPulseLight"
# Align with whole frames at 30, 60, 90 and 120 FPS.
STREAM_SAMPLES_PER_SECOND = 15
STREAM_SAMPLE_INTERVAL = str(1 / STREAM_SAMPLES_PER_SECOND)
# Stock CRSPR FlameGrowthPerSecond, in centimeters per second.
STREAM_SPEED = "5000.0"
# Two overlapping pairs of complementary ramps sum to two at steady aim.
STREAM_PULSE_FADE = str(2 / STREAM_SAMPLES_PER_SECOND)
STREAM_WINDOW = str(4 / STREAM_SAMPLES_PER_SECOND)
STREAM_SPACING = "200.0"
STREAM_MIN_TRAVEL = "100.0"


def light_class_path(name):
    return "/Game/FlameLight/{0}.{0}_C".format(name)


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
        module, name = path.rsplit(".", 1)
        node.pin("self", ("object", path), obj=module + ".Default__" + name, hidden=True)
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
        owner_type = "BlueprintGeneratedClass" if owner.startswith("/Game/") else "Class"
        reference = 'VariableReference=(MemberParent={}\x27{}\x27,MemberName={})'.format(owner_type, q(owner), q(name))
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


def cast_object(value, flow, target_class, output_name, x, y):
    owner_type = "BlueprintGeneratedClass" if target_class.startswith("/Game/") else "Class"
    cast = Node("DynamicCast", x, y, (
        'TargetType={}\x27{}\x27'.format(owner_type, q(target_class)),
        "bIsPureCast=False",
    ))
    connect(flow, cast.pin("execute", "exec"))
    connect(value, cast.pin("Object", ("object", CORE_OBJECT)))
    return (cast.pin("then", "exec", output=True), cast.pin("CastFailed", "exec", output=True),
            cast.pin(output_name, ("object", target_class), output=True))


def read_float_setting(flow, member, slot, minimum, maximum, x, y):
    exists = call("GameplayStatics", "DoesSaveGameExist", x, y, flow=flow, library=True)
    exists.pin("SlotName", "string", default=slot)
    exists.pin("UserIndex", "int", default="0")
    found, absent = branch(exists.pins["then"], exists.pin("ReturnValue", "bool", output=True), x + 240, y)
    load = call("GameplayStatics", "LoadGameFromSlot", x + 450, y, flow=found, library=True)
    load.pin("SlotName", "string", default=slot)
    load.pin("UserIndex", "int", default="0")
    loaded, missing, flag = cast_object(load.pin("ReturnValue", ("object", "/Script/Engine.SaveGame"), output=True),
                                        load.pins["then"], SAVE_FLAG, "AsBP Flame Light Setting Flag", x + 700, y)
    strength = get_variable(member, "float", x + 900, y + 115, SAVE_FLAG, flag)
    clamp = call("KismetMathLibrary", "FClamp", x + 1150, y + 115, library=True)
    connect(strength, clamp.pin("Value", "float"))
    clamp.pin("Min", "float", default=minimum)
    clamp.pin("Max", "float", default=maximum)
    return (loaded, (absent, missing), clamp.pin("ReturnValue", "float", output=True))


def inherited_setting(member, legacy_member, default, x, y):
    inherited = get_variable(legacy_member, "float", x, y)
    if member in HUE_MEMBERS:
        return inherited
    missing = less_than(inherited, "float", "0.0", x + 215, y + 130)
    choose = call("KismetMathLibrary", "SelectFloat", x + 460, y, library=True)
    choose.pin("A", "float", default=default)
    connect(inherited, choose.pin("B", "float"))
    connect(missing, choose.pin("bPickA", "bool"))
    return choose.pin("ReturnValue", "float", output=True)


def read_settings(flow, x, y):
    for index, (name, slot) in enumerate(SETTINGS):
        flow = read_setting(flow, name, slot, x + index * 740, y)
    outputs = (flow,)
    for index, (member, slot, minimum, maximum, default) in enumerate(ALL_FLOAT_SETTINGS):
        start = x + len(SETTINGS) * 740 + 10 + index * 1670
        loaded, missing, value = read_float_setting(outputs[0], member, slot, minimum, maximum, start, y)
        for previous in outputs[1:]:
            connect(previous, outputs[0].links[0])
        ready = set_variable(member, "float", loaded, value, start + 1400, y)
        if member in FALLBACK_SETTINGS:
            default = inherited_setting(member, FALLBACK_SETTINGS[member], default, start + 230, y + 465)
        fallback = set_variable(member, "float", missing[0], default, start + 1400, y + 280)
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


def hue_color(hue, x, y):
    hsv = call("KismetMathLibrary", "HSVToRGB", x, y, library=True)
    connect(hue, hsv.pin("H", "float"))
    hsv.pin("S", "float", default="0.82")
    hsv.pin("V", "float", default="1.0")
    hsv.pin("A", "float", default="1.0")
    return hsv.pin("ReturnValue", COLOR, output=True)


def renew(flow, light, x, y, light_name, lifespan=None):
    if lifespan is None:
        lifespan = STICKY_LIFESPAN if light_name == STICKY_LIGHT else LIGHT_LIFESPAN
    node = call("Actor", "SetLifeSpan", x, y, target=light, flow=flow)
    lifetime = node.pin("InLifespan", "float", default=lifespan if isinstance(lifespan, str) else None)
    if not isinstance(lifespan, str):
        connect(lifespan, lifetime)
    if light_name is None:
        return node.pins["then"]
    component = call("Actor", "GetComponentByClass", x + 230, y + 240, target=light)
    component.pin("ComponentClass", ("class", "/Script/Engine.ActorComponent"), obj=POINT_LIGHT)
    component_value = component.pin("ReturnValue", ("object", POINT_LIGHT), output=True)
    intensity, radius = LIGHTS[light_name]
    intensity_member, radius_member = LIGHT_TUNING[light_name]
    strength = scaled_setting(intensity_member, intensity, x + 230, y + 400)
    flow = set_variable("TargetIntensity", "float", node.pins["then"], strength,
                        x + 690, y, light_class_path(light_name), light)
    reach = scaled_setting(radius_member, radius, x + 230, y + 550)
    if light_name in (STICKY_LIGHT, "BP_IncendiaryLight"):
        flow = set_variable("TargetRadius", "float", flow, reach, x + 940, y, light_class_path(light_name), light)
    else:
        size = call("LocalLightComponent", "SetAttenuationRadius", x + 940, y,
                    target=component_value, flow=flow)
        connect(reach, size.pin("NewRadius", "float"))
        flow = size.pins["then"]
    hue = get_variable(LIGHT_HUES[light_name], "float", x + 700, y + 245)
    color = call("LightComponent", "SetLightColor", x + 1210, y, target=component_value, flow=flow)
    connect(hue_color(hue, x + 940, y + 245), color.pin("NewLightColor", COLOR))
    color.pin("bSRGB", "bool", default="false")
    flow = color.pins["then"]
    if light_name in FLICKER_LIGHTS:
        member = FLICKER_SETTING[0]
        enabled = get_variable(member, "bool", x + 1210, y + 210)
        flow = set_variable(member, "bool", flow, enabled, x + 1460, y, light_class_path(light_name), light)
    return flow


def actor_position(flow, actor, position, x, y):
    move = call("Actor", "K2_SetActorLocation", x, y, target=actor, flow=flow)
    connect(position, move.pin("NewLocation", VECTOR))
    move.pin("bSweep", "bool", default="false")
    move.pin("bTeleport", "bool", default="true")
    move.pin("SweepHitResult", HIT_RESULT, output=True)
    return move.pins["then"]


def stream_path(flow, source, y):
    muzzle = call("FSD.AnimatedItem", "GetMuzzle", 2730, y + 225, target=source)
    transform = call("KismetMathLibrary", "BreakTransform", 3000, y + 225, library=True)
    connect(muzzle.pin("ReturnValue", TRANSFORM, output=True), transform.pin("InTransform", TRANSFORM))
    origin = transform.pin("Location", VECTOR, output=True)
    source_rotation = call("Actor", "K2_GetActorRotation", 2730, y - 420, target=source)
    rotation = source_rotation.pin("ReturnValue", ROTATOR, output=True)
    player_type = "/Script/FSD.PlayerCharacter"
    player = get_variable("Character", ("object", player_type), 2740, y + 480, "/Script/FSD.Item", source)
    with_player, without_player = branch(flow, is_valid(player, 3010, y + 480), 2770, y)
    aim = call("FSD.PlayerCharacter", "GetAimRotation", 3190, y + 540, target=player)
    fallback = set_variable("StreamAim", ROTATOR, without_player, rotation, 3040, y - 250)
    set_aim = set_variable("StreamAim", ROTATOR, with_player, aim.pin("ReturnValue", ROTATOR, output=True), 3060, y)
    get_state = call("FSD.PlayerCharacter", "GetPlayerState", 3150, y + 780, target=player)
    player_state = get_state.pin("ReturnValue", ("object", "/Script/FSD.FSDPlayerState"), output=True)
    ready, missing = branch(set_aim, is_valid(player_state, 3400, y + 780), 3310, y)
    stock = set_variable("StreamRange", "float", fallback, CRSPR_STOCK_RANGE, 3310, y - 250)
    connect(missing, stock.node.pins["execute"])
    upgraded = call("FSD.FlameThrowerUpgrade", "GetUpgradedValue", 3670, y + 1700, library=True)
    upgraded.pin("Item", ("class", "/Script/FSD.Item"), obj=CRSPR_CLASS)
    connect(player_state, upgraded.pin("Player", ("object", "/Script/FSD.FSDPlayerState")))
    upgraded.pin("upgradeType", ("byte", "/Script/FSD.EFlameThrowerUpgradeType"), default="EFlameThrowerUpgradeType::LongReach")
    values = ("struct", "/Script/FSD.UpgradeValues")
    fields = ("BaseValue", "UpgradedValue", "UpgradedPercentageValue", "OldUpgradedValue",
              "OldUpgradedPercentageValue", "CurrentValue", "CalculationType", "PreviewStatus")
    data = Node("BreakStruct", 3920, y + 1700, (
        'StructType="/Script/FSD.UpgradeValues"',
        *(f'ShowPinForProperties({index})=(PropertyName={q(field)},bShowPin={str(field == "CurrentValue")},bCanToggleVisibility=True)'
          for index, field in enumerate(fields)),
    ))
    connect(upgraded.pin("ReturnValue", values, output=True), data.pin("UpgradeValues", values))
    valid_range = call("KismetMathLibrary", "FMax", 4170, y + 1700, library=True)
    connect(data.pin("CurrentValue", "float", output=True), valid_range.pin("A", "float"))
    valid_range.pin("B", "float", default=CRSPR_STOCK_RANGE)
    range_flow = set_variable("StreamRange", "float", ready, valid_range.pin("ReturnValue", "float", output=True), 3540, y - 220)
    height = y + 1150
    direction = call("KismetMathLibrary", "GetForwardVector", 2990, height, library=True)
    connect(get_variable("StreamAim", ROTATOR, 2740, height), direction.pin("InRot", ROTATOR))
    distance = call("KismetMathLibrary", "Multiply_VectorFloat", 3220, height, library=True)
    connect(direction.pin("ReturnValue", VECTOR, output=True), distance.pin("A", VECTOR))
    connect(get_variable("StreamRange", "float", 2990, height + 165), distance.pin("B", "float"))
    end = call("KismetMathLibrary", "Add_VectorVector", 3470, height, library=True)
    connect(origin, end.pin("A", VECTOR))
    connect(distance.pin("ReturnValue", VECTOR, output=True), end.pin("B", VECTOR))
    endpoint = end.pin("ReturnValue", VECTOR, output=True)

    # WorldStatic includes the cave. Ignore pawns and the weapon itself.
    object_type = ("byte", "/Script/Engine.EObjectTypeQuery")
    objects = Node("MakeArray", 3230, y + 590, ("NumInputs=1",))
    objects.pin("[0]", object_type, default="ObjectTypeQuery1")
    trace = call("KismetSystemLibrary", "LineTraceSingleForObjects", 3790, y, flow=range_flow, library=True)
    connect(stock, trace.pins["execute"])
    trace.pin("WorldContextObject", ("object", CORE_OBJECT), hidden=True)
    connect(origin, trace.pin("Start", VECTOR))
    connect(endpoint, trace.pin("End", VECTOR))
    connect(objects.pin("Array", (*object_type, True), output=True), trace.pin("ObjectTypes", (*object_type, True)))
    trace.pin("ActorsToIgnore", ARRAY)
    trace.pin("bTraceComplex", "bool", default="false")
    trace.pin("bIgnoreSelf", "bool", default="true")
    trace.pin("DrawDebugType", ("byte", "/Script/Engine.EDrawDebugTrace"), default="None")
    hit = call("GameplayStatics", "BreakHitResult", 3740, y + 320, library=True)
    connect(trace.pin("OutHit", HIT_RESULT, output=True), hit.pin("Hit", HIT_RESULT))
    fraction = call("KismetMathLibrary", "SelectFloat", 3980, y + 510, library=True)
    connect(trace.pin("ReturnValue", "bool", output=True), fraction.pin("bPickA", "bool"))
    connect(hit.pin("Time", "float", output=True), fraction.pin("A", "float"))
    fraction.pin("B", "float", default="1.0")
    stop = call("KismetMathLibrary", "VLerp", 4270, y + 680, library=True)
    connect(origin, stop.pin("A", VECTOR))
    connect(endpoint, stop.pin("B", VECTOR))
    connect(fraction.pin("ReturnValue", "float", output=True), stop.pin("Alpha", "float"))
    return trace.pins["then"], origin, stop.pin("ReturnValue", VECTOR, output=True)


def spawn_light(flow, transform, light_class, x, y):
    spawn = Node("SpawnActorFromClass", x, y)
    connect(flow, spawn.pin("execute", "exec"))
    spawn.pin("Class", ("class", ACTOR), obj=light_class)
    connect(transform, spawn.pin("SpawnTransform", TRANSFORM))
    spawn.pin("CollisionHandlingOverride", ("byte", "/Script/Engine.ESpawnActorCollisionHandlingMethod"),
              default="AlwaysSpawn")
    spawn.pin("Owner", ("object", ACTOR))
    spawn.pin("Instigator", ("object", "/Script/Engine.Pawn"))
    spawned = spawn.pin("ReturnValue", ("object", light_class), output=True)
    ready, _ = branch(spawn.pin("then", "exec", output=True), is_valid(spawned, x + 330, y + 260), x + 560, y)
    return ready, spawned


def emit_pulse(flow, weapon, y):
    flow, start, end = stream_path(flow, weapon, y)
    length = call("KismetMathLibrary", "Vector_Distance", 4520, y + 580, library=True)
    connect(start, length.pin("V1", VECTOR))
    connect(end, length.pin("V2", VECTOR))
    distance = length.pin("ReturnValue", "float", output=True)
    too_short = less_than(distance, "float", STREAM_MIN_TRAVEL, 4760, y + 580)
    _, flow = branch(flow, too_short, 4800, y)
    # Sample a fixed grid along the clipped ray. A changing hit distance
    # affects only the far end, leaving the rest of the stream stable.
    span = call("KismetMathLibrary", "Subtract_FloatFloat", 5000, y + 580, library=True)
    connect(distance, span.pin("A", "float"))
    span.pin("B", "float", default=STREAM_MIN_TRAVEL)
    steps = call("KismetMathLibrary", "Divide_FloatFloat", 5240, y + 580, library=True)
    connect(span.pin("ReturnValue", "float", output=True), steps.pin("A", "float"))
    steps.pin("B", "float", default=STREAM_SPACING)
    last = call("KismetMathLibrary", "FFloor", 5480, y + 580, library=True)
    connect(steps.pin("ReturnValue", "float", output=True), last.pin("A", "float"))
    loop = Node("MacroInstance", 5710, y, (
        'MacroGraphReference=(MacroGraph=EdGraph\x27"/Engine/EditorBlueprintResources/StandardMacros.StandardMacros:ForLoop"\x27,'
        'GraphBlueprint=Blueprint\x27"/Engine/EditorBlueprintResources/StandardMacros.StandardMacros"\x27)',
    ))
    connect(flow, loop.pin("execute", "exec"))
    loop.pin("FirstIndex", "int", default="0")
    connect(last.pin("ReturnValue", "int", output=True), loop.pin("LastIndex", "int"))
    loop.pin("Completed", "exec", output=True)
    index = call("KismetMathLibrary", "Conv_IntToFloat", 5960, y + 300, library=True)
    connect(loop.pin("Index", "int", output=True), index.pin("InInt", "int"))
    offset = call("KismetMathLibrary", "Multiply_FloatFloat", 6200, y + 300, library=True)
    connect(index.pin("ReturnValue", "float", output=True), offset.pin("A", "float"))
    offset.pin("B", "float", default=STREAM_SPACING)
    depth = call("KismetMathLibrary", "Add_FloatFloat", 6440, y + 300, library=True)
    connect(offset.pin("ReturnValue", "float", output=True), depth.pin("A", "float"))
    depth.pin("B", "float", default=STREAM_MIN_TRAVEL)
    along = depth.pin("ReturnValue", "float", output=True)
    fraction = call("KismetMathLibrary", "Divide_FloatFloat", 6680, y + 300, library=True)
    connect(along, fraction.pin("A", "float"))
    connect(distance, fraction.pin("B", "float"))
    position = call("KismetMathLibrary", "VLerp", 6920, y + 300, library=True)
    connect(start, position.pin("A", VECTOR))
    connect(end, position.pin("B", VECTOR))
    connect(fraction.pin("ReturnValue", "float", output=True), position.pin("Alpha", "float"))
    origin = call("KismetMathLibrary", "MakeTransform", 7160, y + 300, library=True)
    connect(position.pin("ReturnValue", VECTOR, output=True), origin.pin("Location", VECTOR))
    origin.pin("Scale", VECTOR, default="1.0,1.0,1.0")
    pulse_class = light_class_path(STREAM_PULSE)
    flow, pulse = spawn_light(loop.pin("LoopBody", "exec", output=True),
                              origin.pin("ReturnValue", TRANSFORM, output=True), pulse_class, 7420, y)

    # Delay each crossfade until the flame front arrives at this depth.
    age = call("KismetMathLibrary", "Divide_FloatFloat", 7800, y + 540, library=True)
    connect(along, age.pin("A", "float"))
    age.pin("B", "float", default="-" + STREAM_SPEED)
    initial = age.pin("ReturnValue", "float", output=True)
    flow = set_variable("FadeAge", "float", flow, initial, 8230, y, pulse_class, pulse)
    lifetime = call("KismetMathLibrary", "Subtract_FloatFloat", 8230, y + 340, library=True)
    lifetime.pin("A", "float", default=STREAM_WINDOW)
    connect(initial, lifetime.pin("B", "float"))
    renew(flow, pulse, 8480, y, STREAM_PULSE, lifetime.pin("ReturnValue", "float", output=True))


def make_light(flow, source, light_class, height, y, light_name):
    transform = call("Actor", "GetTransform", 5540, y + 260, target=source)
    flow, spawned = spawn_light(flow, transform.pin("ReturnValue", TRANSFORM, output=True), light_class, 5780, y)
    if light_name in FLICKER_LIGHTS:
        phase = call("KismetMathLibrary", "RandomFloatInRange", 6330, y - 600, library=True)
        phase.pin("Min", "float", default="0.0")
        phase.pin("Max", "float", default="256.0")
        flow = set_variable("FlickerTime", "float", flow, phase.pin("ReturnValue", "float", output=True),
                            6570, y - 600, light_class, spawned)
    flow = renew(flow, spawned, 6560, y, light_name)
    attach = call("Actor", "K2_AttachToActor", 8300, y, target=spawned, flow=flow)
    connect(source, attach.pin("ParentActor", ("object", ACTOR)))
    attach.pin("SocketName", "name", default="None")
    for name in ("LocationRule", "RotationRule", "ScaleRule"):
        attach.pin(name, ("byte", "/Script/Engine.EAttachmentRule"),
                   default="KeepWorld" if light_name == STICKY_LIGHT or name == "ScaleRule" else "SnapToTarget")
    attach.pin("bWeldSimulatedBodies", "bool", default="false")
    if light_name == STICKY_LIGHT:
        base = call("Actor", "K2_GetActorLocation", 7960, y - 210, target=source)
        offset = call("KismetMathLibrary", "Add_VectorVector", 8230, y - 210, library=True)
        connect(base.pin("ReturnValue", VECTOR, output=True), offset.pin("A", VECTOR))
        offset.pin("B", VECTOR, default="0.0,0.0," + height)
        actor_position(attach.pins["then"], spawned, offset.pin("ReturnValue", VECTOR, output=True), 8490, y)
        return
    offset = call("Actor", "K2_SetActorRelativeLocation", 8490, y, target=spawned, flow=attach.pins["then"])
    offset.pin("NewRelativeLocation", VECTOR, default="0.0,0.0,{}".format(height))
    offset.pin("bSweep", "bool", default="false")
    offset.pin("bTeleport", "bool", default="true")
    offset.pin("SweepHitResult", ("struct", "/Script/Engine.HitResult"), output=True)


def scan(flow, camera, source_class, light_name, height, statuses, y, with_settings):
    # A native search class keeps the output typed as an actor array. The
    # modkit cannot refresh wildcard pins whose type is a cooked Blueprint.
    native_class = {
        INCENDIARY_CLASS: "/Script/FSD.StickyFlame",
        FLAME_WALL_CLASS: "/Script/FSD.FlameWallProjectile",
    }.get(source_class, source_class)
    scan_flow, sources = actors(flow, native_class, 1000, y)
    actor_flow, source = foreach(scan_flow, sources, 1340, y)
    if native_class != source_class:
        class_of = call("GameplayStatics", "GetObjectClass", 1560, y - 620, library=True)
        connect(source, class_of.pin("Object", ("object", CORE_OBJECT)))
        matches = call("KismetMathLibrary", "ClassIsChildOf", 1810, y - 620, library=True)
        connect(class_of.pin("ReturnValue", ("class", CORE_OBJECT), output=True),
                matches.pin("TestClass", ("class", CORE_OBJECT)))
        matches.pin("ParentClass", ("class", CORE_OBJECT), obj=source_class)
        actor_flow, _ = branch(actor_flow, matches.pin("ReturnValue", "bool", output=True), 1590, y - 310)
    distance = call("Actor", "GetDistanceTo", 1560, y + 225, target=source)
    connect(camera, distance.pin("OtherActor", ("object", ACTOR)))
    near = less_than(distance.pin("ReturnValue", "float", output=True), "float", "2600.0", 1820, y + 225)
    eligible, _ = branch(actor_flow, near, 2040, y)
    for index, (comp, owner, method) in enumerate(statuses):
        eligible = check_component(eligible, source, comp, owner, method, 2260 + index * 950, y)

    if source_class == FLAMETHROWER_CLASS:
        cast, _, weapon = cast_object(source, eligible, FLAMETHROWER_CLASS, "AsFlame Thrower Item", 2260, y)
        firing = get_variable("IsFiring", "bool", 2260, y + 225, "/Script/FSD.AmmoDrivenWeapon", weapon)
        eligible, _ = branch(cast, firing, 2500, y)
        emit_pulse(eligible, weapon, y)
        return
    maintain_light(eligible, source, light_name, height, y, with_settings,
                   share=source_class == STICKY_FLAME_CLASS)


def maintain_light(eligible, source, light_name, height, y, with_settings, share=False):
    light_class = light_class_path(light_name)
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
    if configured_light:
        output_name = "As" + {"BP_BurningEnemyLight": "BP Burning Enemy Light",
                              "BP_StickyFlameLight": "BP Sticky Flame Light",
                              "BP_FlameStreamLight": "BP Flame Stream Light",
                              "BP_IncendiaryLight": "BP Incendiary Light"}[light_name]
        existing, _, light = cast_object(light, existing, light_class, output_name, 5530, y + 780)
    if share and configured_light:
        origin_distance = call("Actor", "GetDistanceTo", 5810, y + 1030, target=light)
        connect(source, origin_distance.pin("OtherActor", ("object", ACTOR)))
        still_here = less_than(origin_distance.pin("ReturnValue", "float", output=True), "float", "100.0", 6070, y + 1030)
        existing, moved = branch(existing, still_here, 5800, y + 1390)
        detach = call("Actor", "K2_DetachFromActor", 6060, y + 1390, target=light, flow=moved)
        for rule in ("LocationRule", "RotationRule", "ScaleRule"):
            detach.pin(rule, ("byte", "/Script/Engine.EDetachmentRule"), default="KeepWorld")
    renew(existing, light, 6320 if share and configured_light else 5810, y + 780, configured_light)

    create_flow = add_flow
    if share:
        check_coverage, active = actors(add_flow, light_class, 5080, y - 300)
        location = call("Actor", "K2_GetActorLocation", 5330, y - 760, target=source)
        nearest = call("GameplayStatics", "FindNearestActor", 5600, y - 750, library=True)
        connect(location.pin("ReturnValue", VECTOR, output=True), nearest.pin("Origin", VECTOR))
        connect(active, nearest.pin("ActorsToCheck", ARRAY))
        uncovered = call("KismetMathLibrary", "GreaterEqual_FloatFloat", 5890, y - 750, library=True)
        connect(nearest.pin("Distance", "float", output=True), uncovered.pin("A", "float"))
        uncovered.pin("B", "float", default=STICKY_LIGHT_SPACING)
        create_flow, covered = branch(check_coverage, uncovered.pin("ReturnValue", "bool", output=True), 6160, y - 300)
        if configured_light:
            connect(detach.pins["then"], check_coverage.node.pins["execute"])
            closest = nearest.pin("ReturnValue", ("object", ACTOR), output=True)
            alive = call("Actor", "GetLifeSpan", 6450, y - 730, target=closest)
            ending = less_than(alive.pin("ReturnValue", "float", output=True), "float", STICKY_FADE_OUT, 6690, y - 730)
            handoff, _ = branch(covered, ending, 6930, y - 300)
            # A fading light can overlap its replacement without delaying it.
            make_light(create_flow, source, light_class, height, y, configured_light)
            connect(handoff, create_flow.links[0])
            return
    make_light(create_flow, source, light_class, height, y, configured_light)


def timer(name, interval, x, y):
    node = call("KismetSystemLibrary", "K2_SetTimer", x, y, library=True)
    node.pin("execute", "exec")
    node.pin("then", "exec", output=True)
    node.pin("Object", ("object", CORE_OBJECT))
    node.pin("FunctionName", "string", default=name)
    node.pin("Time", "float", default=interval)
    node.pin("bLooping", "bool", default="true")
    node.pin("InitialStartDelay", "float", default="0.0")
    node.pin("InitialStartDelayVariance", "float", default="0.0")
    node.pin("ReturnValue", ("struct", "/Script/Engine.TimerHandle"), output=True)
    return node


def build(with_settings=False):
    settings_end = 720 + len(SETTINGS) * 740 + len(ALL_FLOAT_SETTINGS) * 1670
    refresh = timer("RefreshFlameLights", "0.125", settings_end if with_settings else 340, -510)
    if with_settings:
        startup = Node("ExecutionSequence", 340, -510)
        startup.pin("execute", "exec")
        initial_flow = startup.pin("then_0", "exec", output=True)
        startup.pin("then_1", "exec", output=True)
        initial, fallback = read_settings(initial_flow, 620, -510)
        connect(initial, refresh.pins["execute"])
        connect(fallback, refresh.pins["execute"])
        stream = timer("RefreshFlameStream", STREAM_SAMPLE_INTERVAL, settings_end + 300, -510)
        connect(refresh.pins["then"], stream.pins["execute"])
        reload = Node("CustomEvent", 340, -1130, ('CustomFunctionName="ReloadFlameSettings"',))
        read_settings(reload.pin("then", "exec", output=True), 620, -1130)

    build_scans("RefreshFlameLights", [
        (0, "/Script/Engine.Pawn", "BP_BurningEnemyLight", "32.0",
         ((TEMP, "FSD.TemperatureComponent", "IsOnFire"),
          (HEALTH, "FSD.HealthComponentBase", "IsAlive"))),
        (1, STICKY_FLAME_CLASS, "BP_StickyFlameLight", "34.0",
         ((PARTICLES, "ActorComponent", "IsActive"),)),
    ] + ([
        (3, INCENDIARY_CLASS, "BP_IncendiaryLight", "42.0",
         ((PARTICLES, "ActorComponent", "IsActive"),)),
    ] if with_settings else []), 0, with_settings)

    if with_settings:
        build_scans("RefreshFlameStream", [
            (2, FLAMETHROWER_CLASS, STREAM_PULSE, "0.0", ()),
            (2, FLAME_WALL_CLASS, "BP_FlameStreamLight", "0.0", ()),
        ], 6600, True)


def build_scans(event_name, sources, start_y, with_settings):
    event = Node("CustomEvent", 0, start_y, ('CustomFunctionName=' + q(event_name),))
    camera_node = call("GameplayStatics", "GetPlayerCameraManager", 0, start_y + 260, library=True)
    camera_node.pin("WorldContextObject", ("object", CORE_OBJECT), hidden=True)
    camera_node.pin("PlayerIndex", "int", default="0")
    camera = camera_node.pin("ReturnValue", ("object", "/Script/Engine.PlayerCameraManager"), output=True)
    local, _ = branch(event.pin("then", "exec", output=True), is_valid(camera, 250, start_y + 260), 480, start_y)
    seq = Node("ExecutionSequence", 740, start_y)
    connect(local, seq.pin("execute", "exec"))
    for index, (setting, source, light, height, conditions) in enumerate(sources):
        y = start_y + index * (4000 if event_name == "RefreshFlameStream" else 2200)
        flow = seq.pin("then_" + str(index), "exec", output=True)
        if with_settings:
            flow = enabled_setting(flow, SETTINGS[setting][0], 970, y)
        first = len(NODES)
        scan(flow, camera, source, light, height, conditions, y, with_settings)
        if with_settings:
            for node in NODES[first:]:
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
