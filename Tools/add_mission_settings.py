"""Bind the saved lighting options to the mission's scans."""

from pathlib import Path
import sys

import unreal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import create_lighting_graph as layout
import editor_blueprints as ed

report = Path(__file__).resolve().parents[1] / ".toolchain" / "modhub-interface"
report.mkdir(exist_ok=True)
snapshot_path = report / "InitCave.json"
mission = ed.Blueprint("InitCave")
before = mission.snapshot(snapshot_path)
event = next(row for row in before["Graphs"] if row["Name"] == "EventGraph")
begin = next(node for node in event["Nodes"] if node["Identity"].endswith(":ReceiveBeginPlay"))
existing = ed.nodes_by_position(ed.graph_nodes(mission.graph))
begin_node = existing[tuple(begin["Pos"])]
registration = next((node for node in event["Nodes"] if any(
    pin.get("Value") == "/Game/FlameLight/BP_FlameLightHubRegistration.BP_FlameLightHubRegistration_C"
    for pin in node["Pins"]
)), None)
preserved = {begin_node}
if registration:
    spawn = existing[tuple(registration["Pos"])]
    transform_pin = next(pin for pin in registration["Pins"] if pin["Name"] == "SpawnTransform")
    transform_id = transform_pin["Links"][0].split(".")[0]
    transform = next(node for node in event["Nodes"] if node["Id"] == transform_id)
    preserved.update((spawn, existing[tuple(transform["Pos"])]))

variables = {member["Name"] for member in before["Variables"]}
for name, kind, default in [(item, "bool", "true") for item, _ in layout.SETTINGS] + [
    (member, "float", layout.DEFAULT_LIGHT_SCALE) for member, _, _ in layout.FLOAT_SETTINGS
]:
    if name not in variables:
        ed.member(mission.pointer, name, kind, default)

for node in existing.values():
    if node not in preserved:
        ed.remove_node(mission.pointer, node, False)

save_flag = ed.Blueprint("BP_FlameLightSettingFlag")
flag_snapshot = save_flag.snapshot(report / "BP_FlameLightSettingFlag.json")
existing_settings = {member["Name"] for member in flag_snapshot["Variables"]}
missing_settings = [name for name, _, _ in layout.FLOAT_SETTINGS if name not in existing_settings]
if missing_settings:
    for name in missing_settings:
        ed.member(save_flag.pointer, name, "float", layout.DEFAULT_LIGHT_SCALE)
    save_flag.compile()
    save_flag.save()

for path in (layout.STICKY_FLAME_CLASS, layout.SAVE_FLAG, "/Game/FlameLight/BP_BurningEnemyLight.BP_BurningEnemyLight_C",
             "/Game/FlameLight/BP_StickyFlameLight.BP_StickyFlameLight_C"):
    if not unreal.EditorAssetLibrary.load_blueprint_class(path.split(".")[0]):
        raise RuntimeError("Could not load " + path)

layout.build(with_settings=True)
nodes = ed.paste(mission.graph, layout.NODES)
startup = layout.NODES[1]
if startup.kind != "K2Node_ExecutionSequence" or not ed.link(
    ed.schema(mission.graph), ed.pin(begin_node, "then", True), ed.pin(nodes[startup], "execute")
):
    raise RuntimeError("Could not connect mission startup")
if registration and not ed.link(
    ed.schema(mission.graph), ed.pin(nodes[startup], "then_1", True), ed.pin(spawn, "execute")
):
    raise RuntimeError("Could not reconnect Mod Hub registration")
mission.compile()

after = mission.snapshot(snapshot_path)
scans = next(row for row in after["Graphs"] if row["Name"] == "EventGraph")
by_position = {tuple(node["Pos"]): node for node in scans["Nodes"]}
ids = {node: by_position[(node.x, node.y)]["Id"] for node in layout.NODES}
for node in layout.NODES:
    saved = by_position[(node.x, node.y)]
    pins = {pin["Name"]: pin for pin in saved["Pins"]}
    for pin in node.pins.values():
        if pin.hidden or pin.output:
            continue
        actual = pins.get(pin.name, {})
        if pin.links:
            wanted = {ids[link.node] + "." + link.name for link in pin.links}
            if wanted != set(actual.get("Links", [])):
                raise RuntimeError("Invalid wiring on {}.{}".format(saved["Identity"], pin.name))
        elif pin.obj and actual.get("Value") != pin.obj:
            raise RuntimeError("Invalid class on {}.{}".format(saved["Identity"], pin.name))
        elif pin.default is not None:
            value = actual.get("Value", "")
            kind = pin.kind[0]
            if kind == "float":
                valid = float(value) == float(pin.default)
            elif kind == "struct":
                valid = [float(v) for v in value.split(",")] == [float(v) for v in pin.default.split(",")]
            else:
                valid = value.lower() == pin.default.lower()
            if not valid:
                raise RuntimeError("Invalid default {!r} on {}.{}".format(value, saved["Identity"], pin.name))

mission.save()
(report / "mission-settings-verified.txt").write_text("Settings and lighting graph compiled and inspected.\n")
