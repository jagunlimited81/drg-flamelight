"""Exercise the compiled Mod Hub page and SaveGame logic inside Unreal."""

import ctypes as c
import json
import sys
from pathlib import Path

import unreal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import create_lighting_graph as g
import editor_blueprints as ed

find_function = ed.native(ed.objects, "?FindFunction@UObject@@QEBAPEAVUFunction@@VFName@@@Z",
                         ed.P, ed.P, ed.P)
process_event = ed.native(ed.objects, "?ProcessEvent@UObject@@UEAAXPEAVUFunction@@PEAX@Z",
                          None, ed.P, ed.P, ed.P)


def get_page(actor):
    pointer = ed.object_ptr(actor.get_path_name())
    function = find_function(pointer, c.byref(ed.fname("GetModPages")))
    assert function
    # GetModPages has one output, an array of FScriptInterface values.
    output = ed.Array()
    process_event(pointer, function, c.byref(output))
    try:
        assert output.count == 1 and output.data
        page = actor.get_editor_property("LightingPage")
        assert ed.object_ptr(page.get_path_name()) == ed.P.from_address(output.data).value
        return page
    finally:
        if output.data:
            ed.free(output.data)


slots = ("FlameLight_EnemyLightsOff", "FlameLight_StickyLightsOff",
         "FlameLight_StreamLightsOff", "FlameLight_IncendiaryLightsOff")
members = ("EnemyLightsEnabled", "StickyLightsEnabled", "StreamLightsEnabled", "IncendiaryLightsEnabled")
saves = unreal.GameplayStatics
level = unreal.EditorLevelLibrary
flicker_member, flicker_slot = g.FLICKER_SETTING
test_slots = slots + (flicker_slot,) + tuple(slot for _, slot, *_ in g.ALL_FLOAT_SETTINGS)
assert not any(saves.does_save_game_exist(slot, 0) for slot in test_slots), "Existing test save slots"
actor_class = unreal.load_class(None, "/Game/FlameLight/BP_FlameLightHubRegistration.BP_FlameLightHubRegistration_C")
mission_class = unreal.load_class(None, "/Game/FlameLight/InitCave.InitCave_C")
assert actor_class and mission_class
actor = level.spawn_actor_from_class(actor_class, unreal.Vector())
mission = level.spawn_actor_from_class(mission_class, unreal.Vector())
assert actor and mission, "Could not instantiate Flame Light actors in the editor"

try:
    assert mission.get_editor_property("StickyIntensityScale") == 0.5
    assert mission.get_editor_property("StickyRadiusScale") == 2.0
    assert actor.call_method("GetModInfo")[0] == "Flame Light"
    page = get_page(actor)
    assert page == get_page(actor), "Mod Hub page was not cached"
    assert page.call_method("GetPageInfo") == "Lighting"
    page.call_method("Construct")
    enemy = page.get_editor_property("BurningEnemies")
    sticky = page.get_editor_property("StickyFlames")
    stream = page.get_editor_property("FlameStream")
    incendiary = page.get_editor_property("Incendiary")
    flicker = page.get_editor_property("FireFlicker")
    assert flicker.is_checked()
    flicker.on_check_state_changed.broadcast(False)
    assert saves.does_save_game_exist(flicker_slot, 0)
    mission.call_method("ReloadFlameSettings")
    page.call_method("Construct")
    assert not flicker.is_checked() and not mission.get_editor_property(flicker_member)
    for member, _, minimum, maximum, default in g.FLOAT_SETTINGS:
        slider = page.get_editor_property(member)
        assert slider.get_value() == float(default)
        assert slider.get_editor_property("min_value") == float(minimum)
        assert slider.get_editor_property("max_value") == float(maximum)
        suffix, displayed = ("Value", "20") if member in g.HUE_MEMBERS else ("Percent", f"{float(default):.0%}")
        assert str(page.get_editor_property(member + suffix).get_text()) == displayed
    states = []
    for control, on, expected in [
        (enemy, False, (True, False, False, False)),
        (sticky, False, (True, True, False, False)),
        (stream, False, (True, True, True, False)),
        (incendiary, False, (True, True, True, True)),
        (enemy, True, (False, True, True, True)),
        (sticky, True, (False, False, True, True)),
        (stream, True, (False, False, False, True)),
        (incendiary, True, (False, False, False, False)),
    ]:
        control.on_check_state_changed.broadcast(on)
        saved = tuple(saves.does_save_game_exist(slot, 0) for slot in slots)
        assert saved == expected, (saved, expected)
        mission.call_method("ReloadFlameSettings")
        enabled = tuple(mission.get_editor_property(name) for name in members)
        assert enabled == tuple(not off for off in expected), (enabled, expected)
        page.call_method("Construct")
        assert tuple(control.is_checked() for control in (enemy, sticky, stream, incendiary)) == enabled
        states.append({"disabled_save_slots": saved, "mission_lights_enabled": enabled})
    flag_class = unreal.load_class(None, g.SAVE_FLAG)
    set_float = ed.native(ed.objects, "?SetPropertyValue_InContainer@?$TProperty@MVFNumericProperty@@@@QEBAXPEAXAEBMH@Z",
                          None, ed.P, ed.P, ed.P, ed.I)
    legacy_values = {}
    for (member, slot, *_), value in zip(g.LEGACY_SETTINGS, (5.25, 4.5, 65.0)):
        flag = saves.create_save_game_object(flag_class)
        field = ed.property_ptr(ed.object_ptr(flag_class.get_path_name()), member)
        set_float(field, ed.object_ptr(flag.get_path_name()), c.byref(c.c_float(value)), 0)
        assert saves.save_game_to_slot(flag, slot, 0)
        legacy_values[member] = value

    page.call_method("Construct")
    mission.call_method("ReloadFlameSettings")
    expected = {member: legacy_values[g.FALLBACK_SETTINGS[member]] for member, *_ in g.FLOAT_SETTINGS}
    for member, value in expected.items():
        assert mission.get_editor_property(member) == value
        assert page.get_editor_property(member).get_value() == value

    values = (0.25, 0.50, 1.25, 2.0, 3.25, 4.0, 5.25, 6.0, 220.0, 120.0, 300.0)
    assert len(values) == len(g.FLOAT_SETTINGS)
    for (member, slot, *_), value in zip(g.FLOAT_SETTINGS, values):
        slider = page.get_editor_property(member)
        slider.set_value(value)
        slider.on_value_changed.broadcast(value)
        suffix, display = ("Value", str(int(value))) if member in g.HUE_MEMBERS else ("Percent", f"{value:.0%}")
        assert str(page.get_editor_property(member + suffix).get_text()) == display
        assert unreal.SystemLibrary.timer_exists(page, "Save" + member)
        page.call_method("Save" + member)
        expected[member] = value
        assert saves.load_game_from_slot(slot, 0).get_editor_property(member) == value
        page.call_method("Construct")
        mission.call_method("ReloadFlameSettings")
        for field, saved in expected.items():
            assert page.get_editor_property(field).get_value() == saved
            assert mission.get_editor_property(field) == saved

    sticky.on_check_state_changed.broadcast(False)
    member = g.SCALE_SETTINGS[0][0]
    pending = page.get_editor_property(member)
    pending.set_value(4.0)
    pending.on_value_changed.broadcast(4.0)
    assert unreal.SystemLibrary.timer_exists(page, "Save" + member)
    unreal.SystemLibrary.clear_timer(mission, "ReloadFlameSettings")
    page.get_editor_property("ResetLighting").on_clicked.broadcast()
    assert unreal.SystemLibrary.timer_exists(mission, "ReloadFlameSettings")
    assert not any(saves.does_save_game_exist(slot, 0) for slot in test_slots)
    assert all(control.is_checked() for control in (enemy, sticky, stream, incendiary, flicker))
    mission.call_method("ReloadFlameSettings")
    assert all(mission.get_editor_property(name) for name in (*members, flicker_member))
    for member, _, _, _, default in g.FLOAT_SETTINGS:
        assert not unreal.SystemLibrary.timer_exists(page, "Save" + member)
        assert page.get_editor_property(member).get_value() == float(default)
        assert mission.get_editor_property(member) == float(default)
    report = Path(__file__).resolve().parents[1] / ".toolchain" / "flame-light-settings-runtime.json"
    report.write_text(json.dumps({"switch_cases": states,
                                  "saved_and_independent_settings": expected,
                                  "inherited_previous_shared_settings": True,
                                  "reset_cleared_saved_values_and_pending_timers": True}, indent=2))
finally:
    for slot in test_slots:
        if saves.does_save_game_exist(slot, 0):
            saves.delete_game_in_slot(slot, 0)
    level.destroy_actor(mission)
    level.destroy_actor(actor)
