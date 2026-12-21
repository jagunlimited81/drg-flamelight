"""Set up the client-only light actors and their frame-by-frame fade."""

from pathlib import Path
import sys

import unreal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import create_lighting_graph as g
import editor_blueprints as ed

ASSETS = unreal.EditorAssetLibrary
FACTORY = unreal.BlueprintFactory()
FACTORY.set_editor_property("parent_class", unreal.PointLight)
REPORT = Path(__file__).resolve().parents[1] / ".toolchain" / "modhub-interface"


def elapsed(method, x, y):
    node = g.call("Actor", method, x, y)
    node.pin("self", ("object", g.ACTOR), hidden=True)
    return node.pin("ReturnValue", "float", output=True)


def fade_fraction(value, x, y, duration=g.FADE_DURATION):
    node = g.call("KismetMathLibrary", "MapRangeClamped", x, y, library=True)
    g.connect(value, node.pin("Value", "float"))
    node.pin("InRangeA", "float", default="0.0")
    node.pin("InRangeB", "float", default=duration)
    node.pin("OutRangeA", "float", default="0.0")
    node.pin("OutRangeB", "float", default="1.0")
    return node.pin("ReturnValue", "float", output=True)


def move_pulse(flow, delta):
    advance = g.call("KismetMathLibrary", "Add_FloatFloat", 1950, 300, library=True)
    g.connect(g.get_variable("TravelAge", "float", 1710, 740), advance.pin("A", "float"))
    g.connect(delta, advance.pin("B", "float"))
    age = g.set_variable("TravelAge", "float", flow, advance.pin("ReturnValue", "float", output=True), 2220, 0)
    fraction = g.call("KismetMathLibrary", "MapRangeClamped", 2480, 300, library=True)
    g.connect(g.get_variable("TravelAge", "float", 2210, 320), fraction.pin("Value", "float"))
    fraction.pin("InRangeA", "float", default="0.0")
    g.connect(g.get_variable("TravelDuration", "float", 2210, 475), fraction.pin("InRangeB", "float"))
    fraction.pin("OutRangeA", "float", default="0.0")
    fraction.pin("OutRangeB", "float", default="1.0")
    position = g.call("KismetMathLibrary", "VLerp", 2740, 300, library=True)
    g.connect(g.get_variable("TravelStart", g.VECTOR, 2480, 630), position.pin("A", g.VECTOR))
    g.connect(g.get_variable("TravelEnd", g.VECTOR, 2480, 780), position.pin("B", g.VECTOR))
    g.connect(fraction.pin("ReturnValue", "float", output=True), position.pin("Alpha", "float"))
    g.actor_position(age, None, position.pin("ReturnValue", g.VECTOR, output=True), 3020, 0)


def apply_flicker(flow, delta, brightness):
    elapsed = g.call("KismetMathLibrary", "Multiply_FloatFloat", 0, -440, library=True)
    g.connect(delta, elapsed.pin("A", "float"))
    elapsed.pin("B", "float", default="2.0")
    advance = g.call("KismetMathLibrary", "Add_FloatFloat", 240, -440, library=True)
    g.connect(elapsed.pin("ReturnValue", "float", output=True), advance.pin("A", "float"))
    g.connect(g.get_variable("FlickerTime", "float", 0, -650), advance.pin("B", "float"))
    flow = g.set_variable("FlickerTime", "float", flow, advance.pin("ReturnValue", "float", output=True), 960, 0)
    noise = g.call("KismetMathLibrary", "PerlinNoise1D", 750, -390, library=True)
    g.connect(g.get_variable("FlickerTime", "float", 490, -390), noise.pin("Value", "float"))
    factor = g.call("KismetMathLibrary", "MapRangeClamped", 990, -390, library=True)
    g.connect(noise.pin("ReturnValue", "float", output=True), factor.pin("Value", "float"))
    factor.pin("InRangeA", "float", default="-1.0")
    factor.pin("InRangeB", "float", default="1.0")
    factor.pin("OutRangeA", "float", default=g.FLICKER_MIN)
    factor.pin("OutRangeB", "float", default=g.FLICKER_MAX)
    select = g.call("KismetMathLibrary", "SelectFloat", 1230, -390, library=True)
    g.connect(factor.pin("ReturnValue", "float", output=True), select.pin("A", "float"))
    select.pin("B", "float", default="1.0")
    g.connect(g.get_variable(g.FLICKER_SETTING[0], "bool", 990, -140), select.pin("bPickA", "bool"))
    modulated = g.call("KismetMathLibrary", "Multiply_FloatFloat", 1460, -390, library=True)
    g.connect(brightness, modulated.pin("A", "float"))
    g.connect(select.pin("ReturnValue", "float", output=True), modulated.pin("B", "float"))
    return flow, modulated.pin("ReturnValue", "float", output=True)


def build_fade(grow=False, pulse=False, shrink=False, flicker=False):
    fade_duration = g.STREAM_PULSE_FADE if pulse else g.FADE_DURATION
    event = g.Node("Event", 0, 0, (
        'EventReference=(MemberParent=Class\'"/Script/Engine.Actor"\',MemberName="ReceiveTick")',
        "bOverrideFunction=True",
    ))
    delta = event.pin("DeltaSeconds", "float", output=True)
    increment = g.call("KismetMathLibrary", "Add_FloatFloat", 230, 230, library=True)
    g.connect(g.get_variable("FadeAge", "float", 0, 365), increment.pin("A", "float"))
    g.connect(delta, increment.pin("B", "float"))
    age_cap = g.call("KismetMathLibrary", "FMin", 470, 230, library=True)
    g.connect(increment.pin("ReturnValue", "float", output=True), age_cap.pin("A", "float"))
    age_cap.pin("B", "float", default=fade_duration)
    flow = g.set_variable("FadeAge", "float", event.pin("then", "exec", output=True),
                          age_cap.pin("ReturnValue", "float", output=True), 700, 0)
    age = fade_fraction(g.get_variable("FadeAge", "float", 710, 245), 955, 245, fade_duration)
    fade_out = g.STICKY_FADE_OUT if shrink else fade_duration
    remaining = fade_fraction(elapsed("GetLifeSpan", 0, 500), 240, 500, fade_out)
    alpha = g.call("KismetMathLibrary", "FMin", 1200, 245, library=True)
    g.connect(age, alpha.pin("A", "float"))
    g.connect(remaining, alpha.pin("B", "float"))
    strength = g.call("KismetMathLibrary", "FInterpEaseInOut", 1440, 245, library=True)
    strength.pin("A", "float", default="0.0")
    g.connect(g.get_variable("TargetIntensity", "float", 1200, 425), strength.pin("B", "float"))
    g.connect(alpha.pin("ReturnValue", "float", output=True), strength.pin("alpha", "float"))
    strength.pin("Exponent", "float", default="2.0")
    point_light = g.call("Actor", "GetComponentByClass", 1440, 480)
    point_light.pin("self", ("object", g.ACTOR), hidden=True)
    point_light.pin("ComponentClass", ("class", "/Script/Engine.ActorComponent"), obj=g.POINT_LIGHT)
    light = point_light.pin("ReturnValue", ("object", g.POINT_LIGHT), output=True)
    brightness = strength.pin("ReturnValue", "float", output=True)
    if flicker:
        flow, brightness = apply_flicker(flow, delta, brightness)
    setter = g.call("LightComponent", "SetIntensity", 1710, 0, target=light, flow=flow)
    g.connect(brightness, setter.pin("NewIntensity", "float"))

    if shrink:
        radius = g.call("KismetMathLibrary", "FInterpEaseInOut", 1940, 300, library=True)
        radius.pin("A", "float", default="0.0")
        g.connect(g.get_variable("TargetRadius", "float", 1710, 525), radius.pin("B", "float"))
        g.connect(remaining, radius.pin("alpha", "float"))
        radius.pin("Exponent", "float", default="2.0")
        apply = g.call("LocalLightComponent", "SetAttenuationRadius", 2200, 0, target=light,
                       flow=setter.pins["then"])
        g.connect(radius.pin("ReturnValue", "float", output=True), apply.pin("NewRadius", "float"))

    if pulse:
        move_pulse(setter.pins["then"], delta)
    if grow:
        add = g.call("KismetMathLibrary", "Add_FloatFloat", 1950, 500, library=True)
        g.connect(g.get_variable("SpreadAge", "float", 1710, 600), add.pin("A", "float"))
        g.connect(delta, add.pin("B", "float"))
        parent = g.call("Actor", "GetAttachParentActor", 1710, 800)
        parent.pin("self", ("object", g.ACTOR), hidden=True)
        source = parent.pin("ReturnValue", ("object", g.ACTOR), output=True)
        present, _ = g.branch(setter.pins["then"], g.is_valid(source, 1950, 825), 1980, 0)
        source_age = g.call("Actor", "GetGameTimeSinceCreation", 2190, 830, target=source)
        age_of_fire = g.call("KismetMathLibrary", "FMax", 2450, 830, library=True)
        g.connect(source_age.pin("ReturnValue", "float", output=True), age_of_fire.pin("A", "float"))
        g.connect(add.pin("ReturnValue", "float", output=True), age_of_fire.pin("B", "float"))
        cap = g.call("KismetMathLibrary", "FMin", 2190, 500, library=True)
        g.connect(age_of_fire.pin("ReturnValue", "float", output=True), cap.pin("A", "float"))
        cap.pin("B", "float", default=g.INCENDIARY_SPREAD_TIME)
        age = g.set_variable("SpreadAge", "float", present,
                             cap.pin("ReturnValue", "float", output=True), 2190, 0)
        fraction = fade_fraction(g.get_variable("SpreadAge", "float", 2190, 320),
                                 2450, 320, g.INCENDIARY_SPREAD_TIME)
        spread = g.call("KismetMathLibrary", "FInterpEaseInOut", 2700, 320, library=True)
        spread.pin("A", "float", default=g.INCENDIARY_START_RADIUS)
        spread.pin("B", "float", default="1.0")
        spread.pin("Exponent", "float", default="2.0")
        g.connect(fraction, spread.pin("alpha", "float"))
        radius = g.call("KismetMathLibrary", "Multiply_FloatFloat", 2960, 320, library=True)
        g.connect(spread.pin("ReturnValue", "float", output=True), radius.pin("A", "float"))
        g.connect(g.get_variable("TargetRadius", "float", 2700, 535), radius.pin("B", "float"))
        apply = g.call("LocalLightComponent", "SetAttenuationRadius", 3220, 0, target=light, flow=age)
        g.connect(radius.pin("ReturnValue", "float", output=True), apply.pin("NewRadius", "float"))


REPORT.mkdir(exist_ok=True)
for name, (_, radius) in g.LIGHTS.items():
    path = "/Game/FlameLight/" + name
    if not ASSETS.does_asset_exist(path):
        unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, "/Game/FlameLight", unreal.Blueprint, FACTORY)
    blueprint = ed.Blueprint(name)
    snapshot = blueprint.snapshot(REPORT / (name + ".json"))
    members = {member["Name"] for member in snapshot["Variables"]}
    grow = name == "BP_IncendiaryLight"
    pulse = name == g.STREAM_PULSE
    shrink = name == g.STICKY_LIGHT
    flicker = name in g.FLICKER_LIGHTS
    floats = ["TargetIntensity", "FadeAge"]
    if grow or shrink:
        floats.append("TargetRadius")
    if grow:
        floats.append("SpreadAge")
    if flicker:
        floats.append("FlickerTime")
        if g.FLICKER_SETTING[0] not in members:
            ed.member(blueprint.pointer, g.FLICKER_SETTING[0], "bool", "false")
    if pulse:
        floats.extend(("TravelDuration", "TravelAge"))
        for member in ("TravelStart", "TravelEnd"):
            if member not in members:
                ed.member(blueprint.pointer, member, "struct", "(X=0,Y=0,Z=0)", g.VECTOR[1])
    for member in floats:
        if member not in members:
            ed.member(blueprint.pointer, member, "float", "0.0")
    for node in ed.graph_nodes(blueprint.graph):
        ed.remove_node(blueprint.pointer, node, False)
    g.NODES.clear()
    build_fade(grow, pulse, shrink, flicker)
    ed.paste(blueprint.graph, g.NODES)
    blueprint.compile()

    defaults = unreal.get_default_object(ASSETS.load_blueprint_class(path))
    defaults.set_editor_property("replicates", False)
    tick = defaults.get_editor_property("primary_actor_tick")
    tick.set_editor_property("start_with_tick_enabled", True)
    defaults.set_editor_property("primary_actor_tick", tick)
    light = defaults.get_editor_property("point_light_component")
    light.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
    if shrink:
        # The attachment identifies the patch during scans while its light
        # stays in world space through pooling and destruction.
        light.set_absolute(True, True, True)
    light.set_editor_property("cast_shadows", False)
    light.set_editor_property("use_inverse_squared_falloff", False)
    light.set_editor_property("intensity", 0.0)
    light.set_editor_property("attenuation_radius", float(radius) * float(g.INCENDIARY_START_RADIUS) if grow else float(radius))
    blueprint.save()
