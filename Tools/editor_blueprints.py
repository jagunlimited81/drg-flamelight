"""Access graph editing APIs missing from UE 4.27's Win64 editor Python bindings."""

import ctypes as c
import json
from pathlib import Path

import unreal

P = c.c_void_p
W = c.c_wchar_p
B = c.c_bool
I = c.c_int32
engine = c.WinDLL("UE4Editor-Engine.dll")
editor = c.WinDLL("UE4Editor-UnrealEd.dll")
k2 = c.WinDLL("UE4Editor-BlueprintGraph.dll")
core = c.WinDLL("UE4Editor-Core.dll")
objects = c.WinDLL("UE4Editor-CoreUObject.dll")


def native(module, name, result, *args):
    fn = getattr(module, name)
    fn.restype = result
    fn.argtypes = args
    return fn


find = native(objects, "?StaticFindObject@@YAPEAVUObject@@PEAVUClass@@PEAV1@PEB_W_N@Z", P, P, P, W, B)
find_property = native(objects, "?FindPropertyByName@UStruct@@QEBAPEAVFProperty@@VFName@@@Z", P, P, P)
make_name = native(core, "??0FName@@QEAA@PEB_WW4EFindName@@@Z", P, P, W, I)
event_graph = native(editor, "?FindEventGraph@FBlueprintEditorUtils@@SAPEAVUEdGraph@@PEBVUBlueprint@@@Z", P, P)
find_pin = native(engine, "?FindPin@UEdGraphNode@@QEBAPEAVUEdGraphPin@@PEB_WW4EEdGraphPinDirection@@@Z",
                  P, P, W, c.c_uint8)
schema = native(engine, "?GetSchema@UEdGraph@@QEBAPEBVUEdGraphSchema@@XZ", P, P)
set_value = native(k2, "?TrySetDefaultValue@UEdGraphSchema_K2@@UEBAXAEAVUEdGraphPin@@AEBVFString@@_N@Z",
                   None, P, P, P, B)
set_object = native(k2, "?TrySetDefaultObject@UEdGraphSchema_K2@@UEBAXAEAVUEdGraphPin@@PEAVUObject@@_N@Z",
                    None, P, P, P, B)
link = native(k2, "?TryCreateConnection@UEdGraphSchema_K2@@UEBA_NPEAVUEdGraphPin@@0@Z", B, P, P, P)
compile_blueprint = native(editor, "?CompileBlueprint@FKismetEditorUtilities@@SAXPEAVUBlueprint@@W4EBlueprintCompileOptions@@PEAVFCompilerResultsLog@@@Z",
                           None, P, I, P)
remove_node = native(editor, "?RemoveNode@FBlueprintEditorUtils@@SAXPEAVUBlueprint@@PEAVUEdGraphNode@@_N@Z",
                     None, P, P, B)
get_array = native(objects, "?GetPropertyValue_InContainer@?$TProperty@VFScriptArray@@VFProperty@@@@QEBAAEBVFScriptArray@@PEBXH@Z",
                   P, P, P, I)
get_int = native(objects, "?GetPropertyValue_InContainer@?$TProperty@HVFNumericProperty@@@@QEBAAEBHPEBXH@Z",
                 c.POINTER(I), P, P, I)
get_byte = native(objects, "?GetPropertyValue_InContainer@?$TProperty@EVFNumericProperty@@@@QEBAAEBEPEBXH@Z",
                  c.POINTER(c.c_uint8), P, P, I)
can_import = native(editor, "?CanImportNodesFromText@FEdGraphUtilities@@SA_NPEBVUEdGraph@@AEBVFString@@@Z", B, P, P)
import_nodes = native(editor, "?ImportNodesFromText@FEdGraphUtilities@@SAXPEAVUEdGraph@@AEBVFString@@AEAV?$TSet@PEAVUEdGraphNode@@U?$DefaultKeyFuncs@PEAVUEdGraphNode@@$0A@@@VFDefaultSetAllocator@@@@@Z",
                      None, P, P, P)
free = native(core, "?Free@FMemory@@SAXPEAX@Z", None, P)
init_struct = native(objects, "?InitializeStruct@UScriptStruct@@UEBAXPEAXH@Z", None, P, P, I)
destroy_struct = native(objects, "?DestroyStruct@UScriptStruct@@UEBAXPEAXH@Z", None, P, P, I)
import_struct = native(objects, "?ImportText@UScriptStruct@@QEAAPEB_WPEB_WPEAXPEAVUObject@@HPEAVFOutputDevice@@AEBVFString@@_N@Z",
                       P, P, W, P, P, I, P, P, B)
add_member = native(editor, "?AddMemberVariable@FBlueprintEditorUtils@@SA_NPEAVUBlueprint@@AEBVFName@@AEBUFEdGraphPinType@@AEBVFString@@@Z",
                    B, P, P, P, P)
mark_structure = native(editor, "?MarkBlueprintAsStructurallyModified@FBlueprintEditorUtils@@SAXPEAVUBlueprint@@@Z",
                        None, P)


class Array(c.Structure):
    _fields_ = [("data", P), ("count", I), ("capacity", I)]


class String(Array):
    def __init__(self, value):
        self.buffer = c.create_unicode_buffer(value)
        count = c.sizeof(self.buffer) // c.sizeof(c.c_wchar) if value else 0
        super().__init__(c.addressof(self.buffer) if count else None, count, count)


class NodeSet(c.Structure):
    # UE 4.27 Win64 TSet<UEdGraphNode*>. Empty TSparseArray with inline bits
    # and an inline hash bucket. Only the heap allocations need releasing.
    _fields_ = [
        ("elements", Array), ("bits_inline", c.c_uint32 * 4), ("bits_heap", P),
        ("bit_count", I), ("bit_capacity", I), ("first_free", I), ("free_count", I),
        ("hash_inline", I), ("hash_heap", P), ("hash_size", I),
    ]

    def __init__(self):
        super().__init__()
        self.first_free = -1


def object_ptr(path):
    pointer = find(None, None, path, False)
    if not pointer:
        raise RuntimeError("Could not find " + path)
    return pointer


def fname(value):
    storage = (c.c_uint64 * 2)()
    make_name(c.byref(storage), value, 1)
    return storage


def property_ptr(class_pointer, name):
    result = find_property(class_pointer, c.byref(fname(name)))
    if not result:
        raise RuntimeError("Missing property " + name)
    return result


def graph_nodes(graph):
    prop = property_ptr(object_ptr("/Script/Engine.EdGraph"), "Nodes")
    nodes = Array.from_address(get_array(prop, graph, 0))
    return list((P * nodes.count).from_address(nodes.data)) if nodes.count else []


def nodes_by_position(nodes):
    node_class = object_ptr("/Script/Engine.EdGraphNode")
    props = [property_ptr(node_class, name) for name in ("NodePosX", "NodePosY")]
    result = {}
    for node in nodes:
        position = tuple(get_int(prop, node, 0)[0] for prop in props)
        if position in result:
            raise RuntimeError("Ambiguous node position {}".format(position))
        result[position] = node
    return result


def pin(node, name, output=False):
    result = find_pin(node, name, int(output))
    if not result:
        raise RuntimeError("Missing {} pin {}".format("output" if output else "input", name))
    return result


def default(graph, node, name, value):
    set_value(schema(graph), pin(node, name), c.byref(String(value)), True)


def paste(graph, layout):
    text = String("\n".join(node.serialize() for node in layout))
    if not can_import(graph, c.byref(text)):
        raise RuntimeError("Graph rejected generated Blueprint text")
    old_nodes = set(graph_nodes(graph))
    result = NodeSet()
    try:
        import_nodes(graph, c.byref(text), c.byref(result))
        new_nodes = [node for node in graph_nodes(graph) if node not in old_nodes]
        if len(new_nodes) != len(layout) or result.elements.count != len(layout):
            raise RuntimeError("Expected {} imported nodes, got {}".format(len(layout), len(new_nodes)))
    finally:
        for allocation in (result.elements.data, result.bits_heap, result.hash_heap):
            if allocation:
                free(allocation)

    by_position = nodes_by_position(new_nodes)
    mapping = {item: by_position[(item.x, item.y)] for item in layout}
    for item, node in mapping.items():
        for source in item.pins.values():
            if source.hidden or source.output or source.links:
                continue
            if source.obj:
                set_object(schema(graph), pin(node, source.name), object_ptr(source.obj), True)
            elif source.default is not None:
                default(graph, node, source.name, source.default)
    return mapping


def member(blueprint, name, category, default_value="", class_path=None):
    struct = object_ptr("/Script/Engine.EdGraphPinType")
    pin_type = (c.c_uint64 * 16)()
    init_struct(struct, c.byref(pin_type), 1)
    try:
        expression = '(PinCategory="{}")'.format(category)
        if class_path:
            expression = '(PinCategory="{}",PinSubCategoryObject="{}")'.format(category, class_path)
        if not import_struct(struct, expression, c.byref(pin_type), blueprint, 0, None, c.byref(String(name)), False):
            raise RuntimeError("Cannot initialize pin type for " + name)
        if not add_member(blueprint, c.byref(fname(name)), c.byref(pin_type), c.byref(String(default_value))):
            raise RuntimeError("Cannot add Blueprint member " + name)
    finally:
        destroy_struct(struct, c.byref(pin_type), 1)


class Blueprint:
    def __init__(self, name):
        self.path = "/Game/FlameLight/{0}.{0}".format(name)
        self.asset = unreal.load_asset(self.path)
        if not self.asset:
            raise RuntimeError("Cannot load " + self.path)
        self.pointer = object_ptr(self.path)
        self.graph = event_graph(self.pointer)

    def compile(self):
        compile_blueprint(self.pointer, 0, None)
        status_property = property_ptr(object_ptr("/Script/Engine.Blueprint"), "Status")
        status = get_byte(status_property, self.pointer, 0)[0]
        if status not in (3, 5):  # BS_UpToDate and BS_UpToDateWithWarnings
            raise RuntimeError("Blueprint compile status {} for {}".format(status, self.path))

    def snapshot(self, path):
        unreal.MeatloadLibrary.export_graph_snapshot(self.path, str(path))
        return json.loads(Path(path).read_text(encoding="utf-8"))

    def save(self):
        if not unreal.EditorAssetLibrary.save_loaded_asset(self.asset, only_if_is_dirty=False):
            raise RuntimeError("Could not save " + self.path)
