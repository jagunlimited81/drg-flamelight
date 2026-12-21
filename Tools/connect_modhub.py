"""Register the Lighting page with Mod Hub in missions and on the Space Rig."""

from pathlib import Path
import sys

import unreal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import create_lighting_graph as g
import editor_blueprints as ed

report = Path(__file__).resolve().parents[1] / ".toolchain" / "modhub-interface"
REGISTRATION = "/Game/FlameLight/BP_FlameLightHubRegistration.BP_FlameLightHubRegistration_C"
PAGE = "/Game/FlameLight/WBP_FlameLightSettings.WBP_FlameLightSettings_C"
INTERFACE = "/Game/_ModHub/IHubPageWidget.IHubPageWidget_C"
CONTROLLER = "/Script/Engine.PlayerController"
USER_WIDGET = "/Script/UMG.UserWidget"
get_cast_result = ed.native(ed.k2, "?GetCastResultPin@UK2Node_DynamicCast@@QEBAPEAVUEdGraphPin@@XZ", ed.P, ed.P)


def connect(graph, source, target):
    if not ed.link(ed.schema(graph), source, target):
        raise RuntimeError("Could not connect Blueprint pins")


def graph_node(graph, pin_name, output=False):
    matches = [node for node in ed.graph_nodes(graph) if ed.find_pin(node, pin_name, int(output))]
    if len(matches) != 1:
        raise RuntimeError("Expected one match for " + pin_name)
    return matches[0]


def get_page(x, y):
    get = g.Node("VariableGet", x, y, ('VariableReference=(MemberName="LightingPage",bSelfContext=True)',))
    return get.pin("LightingPage", ("object", PAGE), output=True)


def register_page():
    registration = ed.Blueprint("BP_FlameLightHubRegistration")
    if not unreal.EditorAssetLibrary.load_blueprint_class(PAGE.split(".")[0]):
        raise RuntimeError("Missing Flame Light settings widget")
    ed.member(registration.pointer, "LightingPage", "object", class_path=PAGE)

    info = ed.object_ptr(registration.path + ":GetModInfo")
    result = graph_node(info, "ModName")
    ed.default(info, result, "ModName", "Flame Light")
    ed.default(info, result, "ModVersion", "0.9.1")

    pages = ed.object_ptr(registration.path + ":GetModPages")
    entry = graph_node(pages, "then", True)
    result = graph_node(pages, "HubPages")

    g.NODES.clear()
    branch = g.Node("IfThenElse", 320, -160)
    condition = g.is_valid(get_page(0, 120), 180, 120)
    g.connect(condition, branch.pin("Condition", "bool"))
    need_page = branch.pin("else", "exec", output=True)

    player = g.call("GameplayStatics", "GetPlayerController", 320, 190, library=True)
    player.pin("WorldContextObject", ("object", g.CORE_OBJECT), hidden=True)
    player.pin("PlayerIndex", "int", default="0")
    create = g.Node("CreateWidget", 600, -60, module="UMGEditor")
    g.connect(need_page, create.pin("execute", "exec"))
    create.pin("Class", ("class", USER_WIDGET), obj=PAGE)
    g.connect(player.pin("ReturnValue", ("object", CONTROLLER), output=True),
              create.pin("OwningPlayer", ("object", CONTROLLER)))

    cache = g.Node("VariableSet", 900, -60, ('VariableReference=(MemberName="LightingPage",bSelfContext=True)',))
    g.connect(create.pin("then", "exec", output=True), cache.pin("execute", "exec"))
    g.connect(create.pin("ReturnValue", ("object", PAGE), output=True), cache.pin("LightingPage", ("object", PAGE)))

    cast = g.Node("DynamicCast", 900, 250, (
        'TargetType=BlueprintGeneratedClass\x27{}\x27'.format(g.q(INTERFACE)), "bIsPureCast=True",
    ))
    g.connect(get_page(640, 250), cast.pin("Object", ("object", g.CORE_OBJECT)))
    array = g.Node("MakeArray", 1160, 250, ("NumInputs=1",))
    array.pin("[0]", ("interface", INTERFACE))
    array.pin("Array", ("interface", INTERFACE, True), output=True)

    nodes = ed.paste(pages, g.NODES)
    connect(pages, ed.pin(nodes[array], "Array", True), ed.pin(result, "HubPages"))
    connect(pages, get_cast_result(nodes[cast]), ed.pin(nodes[array], "[0]"))
    connect(pages, ed.pin(entry, "then", True), ed.pin(nodes[branch], "execute"))
    connect(pages, ed.pin(nodes[branch], "then", True), ed.pin(result, "execute"))
    connect(pages, ed.pin(nodes[cache], "then", True), ed.pin(result, "execute"))
    registration.compile()
    registration.snapshot(report / "BP_FlameLightHubRegistration.json")
    registration.save()


def add_spawn(blueprint, start_node, start_pin, y):
    g.NODES.clear()
    transform = g.call("KismetMathLibrary", "MakeTransform", 420, y + 220, library=True)
    transform.pin("Scale", g.VECTOR, default="1.0,1.0,1.0")
    spawn = g.Node("SpawnActorFromClass", 740, y)
    spawn.pin("Class", ("class", g.ACTOR), obj=REGISTRATION)
    spawn.pin("CollisionHandlingOverride", ("byte", "/Script/Engine.ESpawnActorCollisionHandlingMethod"),
              default="AlwaysSpawn")
    g.connect(transform.pin("ReturnValue", g.TRANSFORM, output=True), spawn.pin("SpawnTransform", g.TRANSFORM))
    nodes = ed.paste(blueprint.graph, g.NODES)
    connect(blueprint.graph, ed.pin(start_node, start_pin, True), ed.pin(nodes[spawn], "execute"))
    blueprint.compile()
    snapshot = blueprint.snapshot(report / (blueprint.asset.get_name() + ".json"))
    matches = [node for graph in snapshot["Graphs"] for node in graph["Nodes"]
               if any(pin["Name"] == "Class" and pin.get("Value") == REGISTRATION for pin in node["Pins"])]
    if len(matches) != 1 or not any(pin["Name"] == "execute" and pin.get("Links") for pin in matches[0]["Pins"]):
        raise RuntimeError("Could not verify the registration spawn on " + blueprint.path)
    blueprint.save()


register_page()
cave = ed.Blueprint("InitCave")
cave_state = cave.snapshot(report / "InitCave.json")
startup = next(node for graph in cave_state["Graphs"] for node in graph["Nodes"]
               if node["Class"] == "K2Node_ExecutionSequence" and node["Pos"] == [340, -510])
cave_nodes = ed.nodes_by_position(ed.graph_nodes(cave.graph))
add_spawn(cave, cave_nodes[tuple(startup["Pos"])], "then_1", -1480)

rig = ed.Blueprint("InitSpacerig")
for node in ed.graph_nodes(rig.graph):
    ed.remove_node(rig.pointer, node, False)
g.NODES.clear()
begin = g.Node("Event", 0, 0, (
    'EventReference=(MemberParent=Class\x27"/Script/Engine.Actor"\x27,MemberName="ReceiveBeginPlay")',
    "bOverrideFunction=True",
))
begin.pin("then", "exec", output=True)
rig_nodes = ed.paste(rig.graph, g.NODES)
add_spawn(rig, rig_nodes[begin], "then", 0)
(report / "registration-verified.txt").write_text("Mod Hub registration and both map entry points compiled.\n")
