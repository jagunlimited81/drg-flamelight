"""Build the Mod Hub lighting page and persist each checkbox independently."""

from pathlib import Path
import sys

import unreal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import create_lighting_graph as g
import editor_blueprints as ed

report = Path(__file__).resolve().parents[1] / ".toolchain" / "modhub-interface"
widget = ed.Blueprint("WBP_FlameLightSettings")
module = ed.native
get_object = module(ed.objects, "?GetObjectPropertyValue_InContainer@FObjectPropertyBase@@QEBAPEAVUObject@@PEBXH@Z",
                    ed.P, ed.P, ed.P, ed.I)
set_object = module(ed.objects, "?SetObjectPropertyValue_InContainer@FObjectPropertyBase@@QEBAXPEAXPEAVUObject@@H@Z",
                    None, ed.P, ed.P, ed.P, ed.I)
set_bool = module(ed.objects, "?SetPropertyValue_InContainer@FBoolProperty@@QEBAXPEAX_NH@Z",
                  None, ed.P, ed.P, ed.B, ed.I)
add_node = module(ed.engine, "?AddNode@UEdGraph@@QEAAXPEAVUEdGraphNode@@_N1@Z",
                  None, ed.P, ed.P, ed.B, ed.B)
new_guid = module(ed.engine, "?CreateNewGuid@UEdGraphNode@@QEAAXXZ", None, ed.P)
init_event = module(ed.k2, "?InitializeComponentBoundEventParams@UK2Node_ComponentBoundEvent@@QEAAXPEBVFObjectProperty@@PEBVFMulticastDelegateProperty@@@Z",
                    None, ed.P, ed.P, ed.P)
allocate_event = module(ed.k2, "?AllocateDefaultPins@UK2Node_Event@@UEAAXXZ", None, ed.P)

CHECKBOX = ("object", "/Script/UMG.CheckBox")
SLIDER = ("object", "/Script/UMG.Slider")
TEXT_BLOCK = ("object", "/Script/UMG.TextBlock")
SLIDERS = tuple(zip(("LightIntensity", "LightRadius"), ("Light intensity", "Light radius"), g.FLOAT_SETTINGS))
SAVE_GAME = ("object", "/Script/Engine.SaveGame")
SETTINGS = tuple(zip(("BurningEnemies", "StickyFlames"), ("Burning enemies", "CRSPR Sticky Flames"),
                     (slot for _, slot in g.SETTINGS)))


def class_path(name):
    return "/Game/FlameLight/{0}.{0}_C".format(name)


def override(owner, name, x, y):
    event = g.Node("Event", x, y, (
        'EventReference=(MemberParent=Class\x27{}\x27,MemberName={})'.format(g.q(owner), g.q(name)),
        "bOverrideFunction=True",
    ))
    return event.pin("then", "exec", output=True)


def slot_pins(node, slot):
    node.pin("SlotName", "string", default=slot)
    node.pin("UserIndex", "int", default="0")


def checked_setting(flow, name, slot, x, y):
    exists = g.call("GameplayStatics", "DoesSaveGameExist", x, y, flow=flow, library=True)
    slot_pins(exists, slot)
    invert = g.call("KismetMathLibrary", "Not_PreBool", x + 300, y + 180, library=True)
    g.connect(exists.pin("ReturnValue", "bool", output=True), invert.pin("A", "bool"))
    get = g.Node("VariableGet", x + 300, y + 115, (
        'VariableReference=(MemberName={},bSelfContext=True)'.format(g.q(name)),
    ))
    setter = g.call("UMG.CheckBox", "SetIsChecked", x + 560, y, target=get.pin(name, CHECKBOX, output=True),
                    flow=exists.pins["then"])
    g.connect(invert.pin("ReturnValue", "bool", output=True), setter.pin("InIsChecked", "bool"))
    return setter.pins["then"]


def change_setting(name, slot, y):
    branch = g.Node("IfThenElse", 310, y)
    enabled = branch.pin("then", "exec", output=True)
    disabled = branch.pin("else", "exec", output=True)
    delete = g.call("GameplayStatics", "DeleteGameInSlot", 560, y, flow=enabled, library=True)
    slot_pins(delete, slot)
    create = g.call("GameplayStatics", "CreateSaveGameObject", 560, y + 260, flow=disabled, library=True)
    create.pin("SaveGameClass", ("class", SAVE_GAME[1]), obj=class_path("BP_FlameLightSettingFlag"))
    save = g.call("GameplayStatics", "SaveGameToSlot", 860, y + 260, flow=create.pins["then"], library=True)
    g.connect(create.pin("ReturnValue", SAVE_GAME, output=True), save.pin("SaveGameObject", SAVE_GAME))
    slot_pins(save, slot)
    refresh = checked_setting(delete.pins["then"], name, slot, 1170, y)
    sync_input = delete.pins["then"].links[0]
    g.connect(save.pins["then"], sync_input)
    reload_in_mission(refresh, 1990, y)
    return branch


def reload_in_mission(flow, x, y):
    scan, actors = g.actors(flow, class_path("InitCave"), x, y)
    body, actor = g.foreach(scan, actors, x + 320, y)
    timer = g.call("KismetSystemLibrary", "K2_SetTimer", x + 590, y, flow=body, library=True)
    g.connect(actor, timer.pin("Object", ("object", g.CORE_OBJECT)))
    timer.pin("FunctionName", "string", default="ReloadFlameSettings")
    timer.pin("Time", "float", default="0.01")
    timer.pin("bLooping", "bool", default="false")


def update_percentage(name, x, y, flow=None):
    slider = g.get_variable(name, SLIDER, x, y + 175)
    get = g.call("UMG.Slider", "GetValue", x + 230, y + 175, target=slider)
    percent = g.call("KismetTextLibrary", "AsPercent_Float", x + 445, y + 175, library=True)
    g.connect(get.pin("ReturnValue", "float", output=True), percent.pin("Value", "float"))
    percent.pin("MaximumFractionalDigits", "int", default="0")
    label = g.get_variable(name + "Percent", TEXT_BLOCK, x + 445, y + 95)
    setter = g.call("UMG.TextBlock", "SetText", x + 680, y, target=label, flow=flow)
    g.connect(percent.pin("ReturnValue", "text", output=True), setter.pin("InText", "text"))
    return setter


def set_slider(name, flow, value, x, y):
    slider = g.get_variable(name, SLIDER, x, y + 100)
    setter = g.call("UMG.Slider", "SetValue", x + 235, y, target=slider, flow=flow)
    value_pin = setter.pin("InValue", "float", default=value if isinstance(value, str) else None)
    if not isinstance(value, str):
        g.connect(value, value_pin)
    display = update_percentage(name, x + 490, y, setter.pins["then"])
    return setter.pins["execute"], display.pins["then"]


def slider_events(name, member, slot, y):
    event_name = "Save" + name
    display = update_percentage(name, 270, y)
    display.pin("execute", "exec")
    display.pin("then", "exec", output=True)
    schedule = g.call("KismetSystemLibrary", "K2_SetTimer", 1220, y, flow=display.pins["then"], library=True)
    schedule.pin("FunctionName", "string", default=event_name)
    schedule.pin("Time", "float", default="0.20")
    schedule.pin("bLooping", "bool", default="false")

    y += 400
    commit = g.Node("CustomEvent", 0, y, ('CustomFunctionName=' + g.q(event_name),))
    create = g.call("GameplayStatics", "CreateSaveGameObject", 310, y,
                    flow=commit.pin("then", "exec", output=True), library=True)
    create.pin("SaveGameClass", ("class", SAVE_GAME[1]), obj=g.SAVE_FLAG)
    flag = create.pin("ReturnValue", ("object", g.SAVE_FLAG), output=True)
    slider = g.get_variable(name, SLIDER, 310, y + 160)
    get = g.call("UMG.Slider", "GetValue", 560, y + 160, target=slider)
    written = g.set_variable(member, "float", create.pins["then"],
                             get.pin("ReturnValue", "float", output=True), 805, y, g.SAVE_FLAG, flag)
    save = g.call("GameplayStatics", "SaveGameToSlot", 1110, y, flow=written, library=True)
    g.connect(flag, save.pin("SaveGameObject", SAVE_GAME))
    slot_pins(save, slot)
    reload_in_mission(save.pins["then"], 1430, y)
    return display


tree_path = widget.path + ":WidgetTree"
tree = unreal.find_object(None, tree_path)
if not tree:
    raise RuntimeError("Missing WidgetTree")
variable = ed.property_ptr(ed.object_ptr("/Script/UMG.Widget"), "bIsVariable")

def control(widget_type, name, is_variable=False):
    result = unreal.find_object(None, tree_path + "." + name)
    if not result:
        result = unreal.new_object(widget_type, outer=tree, name=name)
    if is_variable:
        set_bool(variable, ed.object_ptr(result.get_path_name()), True, 0)
    return result


def label_control(name, value, size, color, is_variable=False):
    label = control(unreal.TextBlock, name, is_variable)
    font = label.get_editor_property("font")
    font.set_editor_property("size", size)
    label.set_font(font)
    label.set_color_and_opacity(unreal.SlateColor(specified_color=color))
    label.set_text(value)
    return label


accent = unreal.LinearColor(1.0, 0.62, 0.26, 1.0)
text_color = unreal.LinearColor(0.94, 0.90, 0.83, 1.0)
card = control(unreal.Border, "LightingCard")
card.set_brush_color(unreal.LinearColor(0.045, 0.055, 0.072, 0.98))
card.set_padding(unreal.Margin(16, 13, 16, 13))
column = control(unreal.VerticalBox, "LightingSettings")
column.clear_children()
card.set_content(column)
set_object(ed.property_ptr(ed.object_ptr("/Script/UMG.WidgetTree"), "RootWidget"),
           ed.object_ptr(tree_path), ed.object_ptr(card.get_path_name()), 0)

effects_row = control(unreal.HorizontalBox, "EffectToggles")
effects_row.clear_children()
for name, label, _ in SETTINGS:
    check = control(unreal.CheckBox, name, is_variable=True)
    check.set_content(label_control(name + "Label", label, 14, text_color))
    effects_row.add_child_to_horizontal_box(check).set_padding(unreal.Margin(0, 0, 18, 0))
column.add_child_to_vertical_box(effects_row)

for name, label, (_, _, minimum) in SLIDERS:
    heading = label_control(name + "Label", label, 14, text_color)
    column.add_child_to_vertical_box(heading).set_padding(unreal.Margin(0, 10, 0, 3))
    row = control(unreal.HorizontalBox, name + "Row")
    row.clear_children()
    slider = control(unreal.Slider, name, is_variable=True)
    slider.set_min_value(float(minimum))
    slider.set_max_value(float(g.MAX_LIGHT_SCALE))
    slider.set_value(float(g.DEFAULT_LIGHT_SCALE))
    slider.set_slider_bar_color(unreal.LinearColor(0.40, 0.47, 0.55, 1.0))
    slider.set_slider_handle_color(accent)
    slot = row.add_child_to_horizontal_box(slider)
    slot.set_size(unreal.SlateChildSize(value=1.0, size_rule=unreal.SlateSizeRule.FILL))
    slot.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)
    value_box = control(unreal.SizeBox, name + "ValueBox")
    value_box.set_width_override(64.0)
    amount = label_control(name + "Percent", str(int(float(g.DEFAULT_LIGHT_SCALE) * 100)) + "%", 15, accent, is_variable=True)
    amount.set_editor_property("justification", unreal.TextJustify.RIGHT)
    value_box.set_content(amount)
    row.add_child_to_horizontal_box(value_box).set_padding(unreal.Margin(10, 0, 0, 0))
    column.add_child_to_vertical_box(row)

ed.mark_structure(widget.pointer)
widget.compile()
for node in ed.graph_nodes(widget.graph):
    ed.remove_node(widget.pointer, node, False)

construct = override("/Script/UMG.UserWidget", "Construct", 0, 0)
for index, (name, _, slot) in enumerate(SETTINGS):
    construct = checked_setting(construct, name, slot, 320 + index * 820, 0)
outputs = (construct,)
for index, (name, _, (member, slot, minimum)) in enumerate(SLIDERS):
    start = 1960 + index * 2870
    loaded, missing, value = g.read_float_setting(outputs[0], member, slot, minimum, start, 0)
    for previous in outputs[1:]:
        g.connect(previous, outputs[0].links[0])
    _, ready = set_slider(name, loaded, value, start + 1380, 0)
    fallback_input, fallback = set_slider(name, missing[0], g.DEFAULT_LIGHT_SCALE, start + 1380, 400)
    g.connect(missing[1], fallback_input)
    outputs = (ready, fallback)

bindings = [(name, change_setting(name, slot, 600 + index * 670), "/Script/UMG.CheckBox",
             "OnCheckStateChanged", (("then", "execute"), ("bIsChecked", "Condition")))
            for index, (name, _, slot) in enumerate(SETTINGS)]
for index, (name, _, (member, slot, _)) in enumerate(SLIDERS):
    bindings.append((name, slider_events(name, member, slot, 2020 + index * 820),
                     "/Script/UMG.Slider", "OnValueChanged", (("then", "execute"),)))

for path in (class_path("InitCave"), class_path("BP_FlameLightSettingFlag")):
    if not unreal.EditorAssetLibrary.load_blueprint_class(path.split(".")[0]):
        raise RuntimeError("Missing " + path)
nodes = ed.paste(widget.graph, g.NODES)
graph_object = unreal.find_object(None, widget.path + ":EventGraph")
event_class = unreal.load_class(None, "/Script/BlueprintGraph.K2Node_ComponentBoundEvent")
skeleton = get_object(ed.property_ptr(ed.object_ptr("/Script/Engine.Blueprint"), "SkeletonGeneratedClass"), widget.pointer, 0)
for name, target_node, owner, signal, pins in bindings:
    delegate = ed.property_ptr(ed.object_ptr(owner), signal)
    node = unreal.new_object(event_class, outer=graph_object, name="On" + name + "Changed")
    ptr = ed.object_ptr(node.get_path_name())
    add_node(widget.graph, ptr, False, False)
    new_guid(ptr)
    init_event(ptr, ed.property_ptr(skeleton, name), delegate)
    allocate_event(ptr)
    schema = ed.schema(widget.graph)
    for source, target in pins:
        if not ed.link(schema, ed.pin(ptr, source, True), ed.pin(nodes[target_node], target)):
            raise RuntimeError("Could not bind {}.{}".format(name, source))

def set_result(graph_name, field, value):
    graph = ed.object_ptr(widget.path + ":" + graph_name)
    result = next((node for node in ed.graph_nodes(graph) if ed.find_pin(node, field, 0)), None)
    if not result:
        raise RuntimeError("Missing {}.{}".format(graph_name, field))
    ed.default(graph, result, field, value)


set_result("GetPageInfo", "PageName", "Lighting")
set_result("GetContainerMode", "bStretchToContainer", "true")
widget.compile()
snapshot = widget.snapshot(report / "WBP_FlameLightSettings.json")
saved_nodes = [node for graph in snapshot["Graphs"] for node in graph["Nodes"]]
for _, _, slot in SETTINGS:
    values = [pin.get("Value") for node in saved_nodes for pin in node["Pins"] if pin["Name"] == "SlotName"]
    if values.count(slot) != 4:
        raise RuntimeError("Expected construct, refresh, save and delete to share the slot " + slot)
for _, slot, _ in g.FLOAT_SETTINGS:
    if values.count(slot) != 3:
        raise RuntimeError("Expected the slider to check, read and write " + slot)
if sum(node["Class"] == "K2Node_ComponentBoundEvent" for node in saved_nodes) != len(bindings):
    raise RuntimeError("Expected the widget's checkbox and slider events")
widget.save()
(report / "widget-settings-verified.txt").write_text("Checkbox and slider handlers compiled and inspected.\n")
