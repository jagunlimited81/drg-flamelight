"""Exercise the compiled Mod Hub page and SaveGame logic inside Unreal."""

import ctypes as c
import json
import sys
from pathlib import Path

import unreal

sys.path.insert(0, str(Path(__file__).resolve().parent))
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


slots = ("FlameLight_EnemyLightsOff", "FlameLight_StickyLightsOff")
intensity_slot = "FlameLight_Intensity"
radius_slot = "FlameLight_Radius"
assets = unreal.EditorAssetLibrary
saves = unreal.GameplayStatics
level = unreal.EditorLevelLibrary
test_slots = slots + (intensity_slot, radius_slot)
assert not any(saves.does_save_game_exist(slot, 0) for slot in test_slots), "Existing test save slots"
actor_class = assets.load_blueprint_class("/Game/FlameLight/BP_FlameLightHubRegistration")
mission_class = assets.load_blueprint_class("/Game/FlameLight/InitCave")
assert actor_class and mission_class
actor = level.spawn_actor_from_class(actor_class, unreal.Vector())
mission = level.spawn_actor_from_class(mission_class, unreal.Vector())
assert actor and mission, "Could not instantiate Flame Light actors in the editor"

try:
    assert actor.call_method("GetModInfo")[0] == "Flame Light"
    page = get_page(actor)
    assert page == get_page(actor), "Mod Hub page was not cached"
    assert page.call_method("GetPageInfo") == "Lighting"
    page.call_method("Construct")
    enemy = page.get_editor_property("BurningEnemies")
    sticky = page.get_editor_property("StickyFlames")
    intensity = page.get_editor_property("LightIntensity")
    radius = page.get_editor_property("LightRadius")
    intensity_label = page.get_editor_property("LightIntensityPercent")
    radius_label = page.get_editor_property("LightRadiusPercent")
    for slider, label in ((intensity, intensity_label), (radius, radius_label)):
        assert abs(slider.get_value() - 3.0) < 0.001
        assert abs(slider.get_editor_property("max_value") - 6.0) < 0.001
        assert str(label.get_text()) == "300%"
    states = []
    for control, on, expected in [
        (enemy, False, (True, False)),
        (sticky, False, (True, True)),
        (enemy, True, (False, True)),
        (sticky, True, (False, False)),
    ]:
        control.on_check_state_changed.broadcast(on)
        saved = tuple(saves.does_save_game_exist(slot, 0) for slot in slots)
        assert saved == expected, (saved, expected)
        mission.call_method("ReloadFlameSettings")
        enabled = tuple(mission.get_editor_property(name) for name in ("EnemyLightsEnabled", "StickyLightsEnabled"))
        assert enabled == tuple(not off for off in expected), (enabled, expected)
        page.call_method("Construct")
        assert (enemy.is_checked(), sticky.is_checked()) == enabled
        states.append({"disabled_save_slots": saved, "mission_lights_enabled": enabled})
    intensity.set_value(5.25)
    intensity.on_value_changed.broadcast(5.25)
    assert str(intensity_label.get_text()) == "525%"
    assert unreal.SystemLibrary.timer_exists(page, "SaveLightIntensity")
    page.call_method("SaveLightIntensity")
    saved_value = saves.load_game_from_slot(intensity_slot, 0).get_editor_property("LightIntensityScale")
    assert abs(saved_value - 5.25) < 0.001
    mission.call_method("ReloadFlameSettings")
    assert abs(mission.get_editor_property("LightIntensityScale") - saved_value) < 0.001
    intensity.set_value(0.5)
    page.call_method("Construct")
    assert abs(intensity.get_value() - saved_value) < 0.001
    assert abs(radius.get_value() - 3.0) < 0.001
    radius.set_value(6.0)
    radius.on_value_changed.broadcast(6.0)
    assert str(radius_label.get_text()) == "600%"
    assert unreal.SystemLibrary.timer_exists(page, "SaveLightRadius")
    page.call_method("SaveLightRadius")
    saved_radius = saves.load_game_from_slot(radius_slot, 0).get_editor_property("LightRadiusScale")
    assert abs(saved_radius - 6.0) < 0.001
    assert abs(saves.load_game_from_slot(intensity_slot, 0).get_editor_property("LightIntensityScale") - saved_value) < 0.001
    mission.call_method("ReloadFlameSettings")
    assert abs(mission.get_editor_property("LightRadiusScale") - 6.0) < 0.001
    radius.set_value(0.5)
    page.call_method("Construct")
    assert abs(radius.get_value() - saved_radius) < 0.001
    assert abs(intensity.get_value() - saved_value) < 0.001
    assert str(radius_label.get_text()) == "600%"
    assert str(intensity_label.get_text()) == "525%"
    report = Path(__file__).resolve().parents[1] / ".toolchain" / "flame-light-settings-runtime.json"
    report.write_text(json.dumps({"switch_cases": states, "saved_intensity": saved_value,
                                  "saved_radius": saved_radius,
                                  "intensity_label": str(intensity_label.get_text()),
                                  "radius_label": str(radius_label.get_text())}, indent=2))
finally:
    for slot in test_slots:
        if saves.does_save_game_exist(slot, 0):
            saves.delete_game_in_slot(slot, 0)
    level.destroy_actor(mission)
    level.destroy_actor(actor)
