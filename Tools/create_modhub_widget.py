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
SCALE_SLIDERS = tuple(
    (spec[0], "Intensity" if spec[0].endswith("IntensityScale") else "Radius", spec)
    for spec in g.SCALE_SETTINGS
)
COLOR_SLIDERS = tuple(
    (spec[0], label, spec)
    for spec, label in zip(g.HUE_SETTINGS, ("CRSPR stream and Sticky Flames", "Burning enemies", "Incendiary grenade"))
)
SLIDERS = SCALE_SLIDERS + COLOR_SLIDERS
SAVE_GAME = ("object", "/Script/Engine.SaveGame")
SETTINGS = tuple(zip(("BurningEnemies", "StickyFlames", "FlameStream", "Incendiary", "FireFlicker"),
                     (slot for _, slot in g.SETTINGS)))
IMPORTED = {
    g.INTENSITY_MEMBER: "ImportedIntensity",
    g.RADIUS_MEMBER: "ImportedRadius",
    g.LEGACY_HUE[0]: "ImportedHue",
}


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


def update_slider_display(name, x, y, flow):
    slider = g.get_variable(name, SLIDER, x, y + 175)
    get = g.call("UMG.Slider", "GetValue", x + 230, y + 175, target=slider)
    value = get.pin("ReturnValue", "float", output=True)
    is_hue = name in g.HUE_MEMBERS
    number = g.call("KismetTextLibrary", "Conv_FloatToText" if is_hue else "AsPercent_Float",
                    x + 445, y + 175, library=True)
    g.connect(value, number.pin("Value", "float"))
    number.pin("MaximumFractionalDigits", "int", default="0")
    number.pin("MinimumFractionalDigits", "int", default="0")
    label = g.get_variable(name + ("Value" if is_hue else "Percent"), TEXT_BLOCK, x + 445, y + 95)
    setter = g.call("UMG.TextBlock", "SetText", x + 680, y, target=label, flow=flow)
    g.connect(number.pin("ReturnValue", "text", output=True), setter.pin("InText", "text"))
    if not flow:
        setter.pin("execute", "exec")
        setter.pin("then", "exec", output=True)
    done = setter.pins["then"]
    if is_hue:
        swatch = g.get_variable(name + "Swatch", ("object", "/Script/UMG.Border"), x + 910, y + 130)
        preview = g.call("UMG.Border", "SetBrushColor", x + 1440, y, target=swatch, flow=done)
        g.connect(g.hue_color(value, x + 1160, y + 170), preview.pin("InBrushColor", g.COLOR))
        done = preview.pins["then"]
    return setter.pins["execute"], done


def set_slider(name, flow, value, x, y):
    slider = g.get_variable(name, SLIDER, x, y + 100)
    setter = g.call("UMG.Slider", "SetValue", x + 235, y, target=slider, flow=flow)
    value_pin = setter.pin("InValue", "float", default=value if isinstance(value, str) else None)
    if not isinstance(value, str):
        g.connect(value, value_pin)
    _, done = update_slider_display(name, x + 490, y, setter.pins["then"])
    return setter.pins["execute"], done


def slider_events(name, member, slot, y):
    event_name = "Save" + name
    execute, updated = update_slider_display(name, 270, y, None)
    schedule = g.call("KismetSystemLibrary", "K2_SetTimer", 2010, y, flow=updated, library=True)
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
    return execute.node


for node in ed.graph_nodes(widget.graph):
    ed.remove_node(widget.pointer, node, False)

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

scroll = control(unreal.ScrollBox, "LightingScroll")
scroll.clear_children()
content_slot = column.add_child_to_vertical_box(scroll)
content_slot.set_size(unreal.SlateChildSize(value=1.0, size_rule=unreal.SlateSizeRule.FILL))

def section(name):
    background = control(unreal.Border, name + "Section")
    background.set_brush_color(unreal.LinearColor(0.070, 0.087, 0.112, 1.0))
    background.set_padding(unreal.Margin(12, 8, 12, 8))
    panel = control(unreal.VerticalBox, name + "Controls")
    panel.clear_children()
    background.set_content(panel)
    scroll.add_child(background)
    gutter = control(unreal.Spacer, name + "Spacing")
    gutter.set_size(unreal.Vector2D(0, 7))
    scroll.add_child(gutter)
    return panel


def add_slider(panel, name, label, spec):
    _, _, minimum, maximum, default = spec
    row = control(unreal.HorizontalBox, name + "Row")
    row.clear_children()
    hue = name in g.HUE_MEMBERS
    if hue:
        heading = label_control(name + "Label", label, 13, text_color)
        panel.add_child_to_vertical_box(heading).set_padding(unreal.Margin(0, 6, 0, 2))
    else:
        caption = control(unreal.SizeBox, name + "LabelBox")
        caption.set_width_override(82)
        caption.set_content(label_control(name + "Label", label, 13, text_color))
        row.add_child_to_horizontal_box(caption).set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)
    slider = control(unreal.Slider, name, is_variable=True)
    slider.set_min_value(float(minimum))
    slider.set_max_value(float(maximum))
    slider.set_value(float(default))
    slider.set_slider_bar_color(unreal.LinearColor(0.40, 0.47, 0.55, 1.0))
    slider.set_slider_handle_color(accent)
    slot = row.add_child_to_horizontal_box(slider)
    slot.set_size(unreal.SlateChildSize(value=1.0, size_rule=unreal.SlateSizeRule.FILL))
    slot.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)
    value_box = control(unreal.SizeBox, name + "ValueBox")
    value_box.set_width_override(64.0)
    value = str(int(float(default) if hue else float(default) * 100))
    amount = label_control(name + ("Value" if hue else "Percent"), value if hue else value + "%", 15, accent, is_variable=True)
    amount.set_editor_property("justification", unreal.TextJustify.RIGHT)
    value_box.set_content(amount)
    row.add_child_to_horizontal_box(value_box).set_padding(unreal.Margin(10, 0, 0, 0))
    if hue:
        row.add_child_to_horizontal_box(label_control(name + "Degrees", "°", 15, accent))
        swatch_box = control(unreal.SizeBox, name + "SwatchSize")
        swatch_box.set_width_override(24.0)
        swatch_box.set_height_override(16.0)
        swatch = control(unreal.Border, name + "Swatch", is_variable=True)
        swatch.set_brush_color(accent)
        swatch_box.set_content(swatch)
        swatch_slot = row.add_child_to_horizontal_box(swatch_box)
        swatch_slot.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)
        swatch_slot.set_padding(unreal.Margin(8, 0, 0, 0))
    panel.add_child_to_vertical_box(row).set_padding(unreal.Margin(0, 2, 0, 2))


for index, (group, label, toggle, _) in enumerate(g.TUNING_GROUPS):
    panel = section(group)
    check = control(unreal.CheckBox, toggle, is_variable=True)
    check.set_content(label_control(toggle + "Label", label, 15, accent))
    toggle_slot = panel.add_child_to_vertical_box(check)
    toggle_slot.set_horizontal_alignment(unreal.HorizontalAlignment.H_ALIGN_LEFT)
    toggle_slot.set_padding(unreal.Margin(0, 0, 0, 4))
    for slider in SCALE_SLIDERS[index * 2:index * 2 + 2]:
        add_slider(panel, *slider)

panel = section("Colors")
panel.add_child_to_vertical_box(label_control("ColorsLabel", "Light colors", 15, accent))
for slider in COLOR_SLIDERS:
    add_slider(panel, *slider)

footer = control(unreal.HorizontalBox, "LightingFooter")
footer.clear_children()
column.add_child_to_vertical_box(footer).set_padding(unreal.Margin(0, 10, 0, 0))
flicker = control(unreal.CheckBox, "FireFlicker", is_variable=True)
flicker.set_content(label_control("FireFlickerLabel", "Subtle fire flicker", 14, text_color))
flicker_slot = footer.add_child_to_horizontal_box(flicker)
flicker_slot.set_size(unreal.SlateChildSize(value=1.0, size_rule=unreal.SlateSizeRule.FILL))
flicker_slot.set_vertical_alignment(unreal.VerticalAlignment.V_ALIGN_CENTER)

reset = control(unreal.Button, "ResetLighting", is_variable=True)
reset.set_background_color(unreal.LinearColor(0.52, 0.34, 0.18, 1.0))
reset.set_content(label_control("ResetLightingLabel", "Reset to defaults", 14, text_color))
footer.add_child_to_horizontal_box(reset).set_padding(unreal.Margin(12, 0, 0, 0))

saved = widget.snapshot(report / "WBP_FlameLightSettings-before.json")
old_members = {member["Name"] for member in saved["Variables"]}
for field, _, _, _, default in g.LEGACY_SETTINGS:
    member = IMPORTED[field]
    if member not in old_members:
        ed.member(widget.pointer, member, "float", default)

ed.mark_structure(widget.pointer)
widget.compile()

construct = override("/Script/UMG.UserWidget", "Construct", 0, 0)
refresh_controls = construct
for index, (name, slot) in enumerate(SETTINGS):
    construct = checked_setting(construct, name, slot, 320 + index * 820, 0)
legacy_x = 320 + len(SETTINGS) * 820
outputs = (construct,)
for index, (field, slot, minimum, maximum, default) in enumerate(g.LEGACY_SETTINGS):
    start = legacy_x + index * 1670
    loaded, missing, value = g.read_float_setting(outputs[0], field, slot, minimum, maximum, start, 0)
    for previous in outputs[1:]:
        g.connect(previous, outputs[0].links[0])
    ready = g.set_variable(IMPORTED[field], "float", loaded, value, start + 1400, 0)
    fallback = g.set_variable(IMPORTED[field], "float", missing[0], default, start + 1400, 300)
    g.connect(missing[1], fallback.node.pins["execute"])
    outputs = (ready, fallback)

for index, (name, _, (member, slot, minimum, maximum, default)) in enumerate(SLIDERS):
    start = legacy_x + len(g.LEGACY_SETTINGS) * 1670 + index * 3170
    loaded, missing, value = g.read_float_setting(outputs[0], member, slot, minimum, maximum, start, 0)
    for previous in outputs[1:]:
        g.connect(previous, outputs[0].links[0])
    _, ready = set_slider(name, loaded, value, start + 1380, 0)
    inherited = g.inherited_setting(member, IMPORTED[g.FALLBACK_SETTINGS[member]], default, start + 350, 510)
    fallback_input, fallback = set_slider(name, missing[0], inherited, start + 1380, 400)
    g.connect(missing[1], fallback_input)
    outputs = (ready, fallback)

bindings = [(name, change_setting(name, slot, 600 + index * 670), "/Script/UMG.CheckBox",
             "OnCheckStateChanged", (("then", "execute"), ("bIsChecked", "Condition")))
            for index, (name, slot) in enumerate(SETTINGS)]
for index, (name, _, (member, slot, _, _, _)) in enumerate(SLIDERS):
    bindings.append((name, slider_events(name, member, slot, 600 + len(SETTINGS) * 670 + index * 820),
                     "/Script/UMG.Slider", "OnValueChanged", (("then", "execute"),)))

# Cancel debounced writes before clearing the saved values.
reset_y = 600 + len(SETTINGS) * 670 + len(SLIDERS) * 820
reset_flow = None
for index, (name, _, _) in enumerate(SLIDERS):
    clear = g.call("KismetSystemLibrary", "K2_ClearTimer", 320 + index * 305, reset_y,
                   flow=reset_flow, library=True)
    clear.pin("FunctionName", "string", default="Save" + name)
    if not reset_flow:
        clear.pin("execute", "exec")
        clear.pin("then", "exec", output=True)
        bindings.append(("ResetLighting", clear, "/Script/UMG.Button", "OnClicked", (("then", "execute"),)))
    reset_flow = clear.pins["then"]
reset_slots = [slot for _, slot in SETTINGS] + [slot for _, slot, *_ in g.ALL_FLOAT_SETTINGS]
delete_x = 320 + len(SLIDERS) * 305
for index, slot in enumerate(reset_slots):
    delete = g.call("GameplayStatics", "DeleteGameInSlot", delete_x + index * 300, reset_y,
                    flow=reset_flow, library=True)
    slot_pins(delete, slot)
    reset_flow = delete.pins["then"]
end_x = delete_x + len(reset_slots) * 300
refresh = g.Node("ExecutionSequence", end_x, reset_y)
g.connect(reset_flow, refresh.pin("execute", "exec"))
g.connect(refresh.pin("then_0", "exec", output=True), refresh_controls.links[0])
reload_in_mission(refresh.pin("then_1", "exec", output=True), end_x + 260, reset_y)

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
for _, slot in SETTINGS:
    values = [pin.get("Value") for node in saved_nodes for pin in node["Pins"] if pin["Name"] == "SlotName"]
    if values.count(slot) != 5:
        raise RuntimeError("Expected construct, refresh, save, delete, and reset to share the slot " + slot)
for _, slot, _, _, _ in g.FLOAT_SETTINGS:
    if values.count(slot) != 4:
        raise RuntimeError("Expected the slider to check, read, write, and reset " + slot)
if sum(node["Class"] == "K2Node_ComponentBoundEvent" for node in saved_nodes) != len(bindings):
    raise RuntimeError("Expected the widget's checkbox and slider events")
widget.save()
(report / "widget-settings-verified.txt").write_text("Checkbox and slider handlers compiled and inspected.\n")
