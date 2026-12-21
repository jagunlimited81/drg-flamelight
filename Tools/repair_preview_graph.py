"""Restore and verify the cooked preview's intended Blueprint pin defaults."""

import ctypes
import json
import sys
from pathlib import Path

import unreal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import create_lighting_graph as layout

P = ctypes.c_void_p
W = ctypes.c_wchar_p
B = ctypes.c_bool
I = ctypes.c_int32
engine = ctypes.WinDLL("UE4Editor-Engine.dll")
editor = ctypes.WinDLL("UE4Editor-UnrealEd.dll")
k2 = ctypes.WinDLL("UE4Editor-BlueprintGraph.dll")
core = ctypes.WinDLL("UE4Editor-Core.dll")
objects = ctypes.WinDLL("UE4Editor-CoreUObject.dll")


def native(module, name, result, *args):
    fn = getattr(module, name)
    fn.argtypes = args
    fn.restype = result
    return fn


find = native(objects, "?StaticFindObject@@YAPEAVUObject@@PEAVUClass@@PEAV1@PEB_W_N@Z", P, P, P, W, B)
find_property = native(objects, "?FindPropertyByName@UStruct@@QEBAPEAVFProperty@@VFName@@@Z", P, P, P)
make_name = native(core, "??0FName@@QEAA@PEB_WW4EFindName@@@Z", P, P, W, I)
event_graph = native(editor, "?FindEventGraph@FBlueprintEditorUtils@@SAPEAVUEdGraph@@PEBVUBlueprint@@@Z", P, P)
find_pin = native(engine, "?FindPin@UEdGraphNode@@QEBAPEAVUEdGraphPin@@PEB_WW4EEdGraphPinDirection@@@Z",
                  P, P, W, ctypes.c_uint8)
get_schema = native(engine, "?GetSchema@UEdGraph@@QEBAPEBVUEdGraphSchema@@XZ", P, P)
set_value = native(k2, "?TrySetDefaultValue@UEdGraphSchema_K2@@UEBAXAEAVUEdGraphPin@@AEBVFString@@_N@Z",
                   None, P, P, P, B)
set_object = native(k2, "?TrySetDefaultObject@UEdGraphSchema_K2@@UEBAXAEAVUEdGraphPin@@PEAVUObject@@_N@Z",
                    None, P, P, P, B)
compile_blueprint = native(editor, "?CompileBlueprint@FKismetEditorUtilities@@SAXPEAVUBlueprint@@W4EBlueprintCompileOptions@@PEAVFCompilerResultsLog@@@Z",
                           None, P, I, P)
get_array = native(objects, "?GetPropertyValue_InContainer@?$TProperty@VFScriptArray@@VFProperty@@@@QEBAAEBVFScriptArray@@PEBXH@Z",
                   P, P, P, I)
get_int = native(objects, "?GetPropertyValue_InContainer@?$TProperty@HVFNumericProperty@@@@QEBAAEBHPEBXH@Z",
                 ctypes.POINTER(I), P, P, I)


class UnrealArray(ctypes.Structure):
    _fields_ = [("data", P), ("count", I), ("capacity", I)]


def object_pointer(path):
    pointer = find(None, None, path, False)
    if not pointer:
        raise RuntimeError("Could not find " + path)
    return pointer


def property_pointer(class_path, name):
    # UE 4.27 Win64 passes its 12-byte editor FName by reference.
    storage = (ctypes.c_uint64 * 2)()
    make_name(ctypes.byref(storage), name, 1)
    pointer = find_property(object_pointer(class_path), ctypes.byref(storage))
    if not pointer:
        raise RuntimeError("Could not find property {}.{}".format(class_path, name))
    return pointer


def load_sticky_flame_class():
    package, _ = layout.STICKY_FLAME_CLASS.split(".")
    assets = unreal.EditorAssetLibrary
    if not assets.load_blueprint_class(package):
        raise RuntimeError("Load the native Sticky Flame Blueprint or an editor-only dummy at " + package)


path = "/Game/FlameLight/InitCave.InitCave"
output = Path(__file__).resolve().parents[1] / ".toolchain" / "preview-inspection" / "InitCave.repaired.json"
output.parent.mkdir(exist_ok=True)
asset = unreal.load_asset(path)
blueprint = object_pointer(path)
graph = event_graph(blueprint)
if not graph:
    raise RuntimeError("InitCave has no event graph")
schema = get_schema(graph)


def snapshot():
    unreal.MeatloadLibrary.export_graph_snapshot(path, str(output))
    return json.loads(output.read_text(encoding="utf-8"))["Graphs"][0]["Nodes"]


layout.build()
before = snapshot()
if len(before) != len(layout.NODES) + 1:
    raise RuntimeError("Unexpected preview graph revision")

node_class = "/Script/Engine.EdGraphNode"
x_property = property_pointer(node_class, "NodePosX")
y_property = property_pointer(node_class, "NodePosY")
array = UnrealArray.from_address(get_array(property_pointer("/Script/Engine.EdGraph", "Nodes"), graph, 0))
by_position = {}
for node in (P * array.count).from_address(array.data):
    position = (get_int(x_property, node, 0)[0], get_int(y_property, node, 0)[0])
    by_position.setdefault(position, []).append(node)

load_sticky_flame_class()
changes = {}
for expected, saved in zip(layout.NODES, before):
    if expected.kind != saved["Class"]:
        raise RuntimeError("Unexpected node at " + saved["Id"])
    if expected.kind == "K2Node_CallFunction":
        method = expected.attributes[0].split('MemberName="', 1)[1].split('"', 1)[0]
        if not saved["Identity"].endswith(":" + method):
            raise RuntimeError("Unexpected function at " + saved["Id"])
    defaults = [pin for pin in expected.pins.values()
                if not (pin.hidden or pin.output or pin.links) and (pin.default is not None or pin.obj)]
    if not defaults:
        continue
    matches = by_position.get(tuple(saved["Pos"]), [])
    if len(matches) != 1:
        raise RuntimeError("Ambiguous node " + saved["Id"])
    for pin in defaults:
        target = find_pin(matches[0], pin.name, 0)
        if not target:
            raise RuntimeError("Missing pin " + saved["Id"] + "." + pin.name)
        if pin.obj:
            set_object(schema, target, object_pointer(pin.obj), True)
        else:
            chars = ctypes.create_unicode_buffer(pin.default)
            value = UnrealArray(ctypes.addressof(chars), len(chars), len(chars))
            set_value(schema, target, ctypes.byref(value), True)
    changes[saved["Id"]] = defaults


def normalized(kind, value):
    if kind == "float":
        return float(value)
    if kind == "struct":
        return tuple(float(part) for part in value.split(","))
    return value.lower()


compile_blueprint(blueprint, 0, None)
after = {node["Id"]: node for node in snapshot()}
ids = {expected: saved["Id"] for expected, saved in zip(layout.NODES, before)}
for expected_node, node_id in ids.items():
    saved_pins = {pin["Name"]: pin for pin in after[node_id]["Pins"]}
    for pin in expected_node.pins.values():
        if pin.output or not pin.links:
            continue
        wanted = {ids[link.node] + "." + link.name for link in pin.links}
        actual = set(saved_pins.get(pin.name, {}).get("Links", []))
        if wanted != actual:
            raise RuntimeError("Changed graph wiring at {}.{}".format(node_id, pin.name))

begin_play = next(node for node in after.values() if node["Identity"].endswith(":ReceiveBeginPlay"))
timer_id = ids[layout.NODES[0]]
timer_flow = next(pin for pin in after[timer_id]["Pins"] if pin["Name"] == "execute")
if timer_flow.get("Links") != [begin_play["Id"] + ".then"]:
    raise RuntimeError("BeginPlay does not start the refresh timer")

for node_id, defaults in changes.items():
    saved_pins = {pin["Name"]: pin for pin in after[node_id]["Pins"]}
    for expected in defaults:
        actual = saved_pins[expected.name].get("Value", "")
        if expected.obj:
            valid = actual == expected.obj
        else:
            valid = normalized(expected.kind[0], actual) == normalized(expected.kind[0], expected.default)
        if not valid:
            raise RuntimeError("{}.{}, expected {!r}, got {!r}".format(
                node_id, expected.name, expected.obj or expected.default, actual
            ))

if not unreal.EditorAssetLibrary.save_loaded_asset(asset, only_if_is_dirty=False):
    raise RuntimeError("Could not save repaired InitCave")
print("FLAME_LIGHT_PREVIEW_REPAIR_VERIFIED")
