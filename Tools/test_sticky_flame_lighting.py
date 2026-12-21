"""Run the compiled Sticky Flame scan against controlled editor actors."""

import ctypes
import json
from pathlib import Path
import sys

import unreal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import create_lighting_graph as g
import editor_blueprints as ed

level = unreal.EditorLevelLibrary
game = unreal.GameplayStatics
add_controller = ed.native(ed.engine, "?AddController@UWorld@@QEAAXPEAVAController@@@Z", None, ed.P, ed.P)
spawn_camera = ed.native(ed.engine, "?SpawnPlayerCameraManager@APlayerController@@UEAAXXZ", None, ed.P)
register_component = ed.native(ed.engine, "?RegisterComponent@UActorComponent@@QEAAXXZ", None, ed.P)
add_owned_component = ed.native(ed.engine, "?AddOwnedComponent@AActor@@QEAAXPEAVUActorComponent@@@Z", None, ed.P, ed.P)
set_active = ed.native(ed.engine, "?SetActiveFlag@UActorComponent@@QEAAX_N@Z", None, ed.P, ed.B)
set_float = ed.native(ed.objects, "?SetPropertyValue_InContainer@?$TProperty@MVFNumericProperty@@@@QEBAXPEAXAEBMH@Z",
                      None, ed.P, ed.P, ed.P, ed.I)
timer_manager = ed.native(ed.engine, "?GetTimerManager@UWorld@@QEBAAEAVFTimerManager@@XZ", ed.P, ed.P)
tick_timers = ed.native(ed.engine, "?Tick@FTimerManager@@QEAAXM@Z", None, ed.P, ctypes.c_float)


def pointer(obj):
    return ed.object_ptr(obj.get_path_name())


def spawn(cls, position):
    actor = level.spawn_actor_from_class(cls, position)
    assert actor, cls
    return actor


def add_particles(actor, active):
    component = unreal.new_object(unreal.ParticleSystemComponent, outer=actor)
    add_owned_component(pointer(actor), pointer(component))
    register_component(pointer(component))
    # The headless editor has no emitter rendering. Supply the active state
    # the game component reports while a Sticky Flame is running.
    set_active(pointer(component), active)
    assert component.is_active() == active
    return component


def check_expiry_and_handoff(mission, expired, light, survivor):
    # This commandlet has no play loop. Advance the editor world's timers
    # explicitly and run one scan between ticks as the mission would.
    unreal.SystemLibrary.clear_timer(mission, "RefreshFlameLights")
    point = light.get_editor_property("point_light_component")
    original_intensity = point.get_editor_property("intensity")
    original_radius = point.get_editor_property("attenuation_radius")
    assert original_intensity > 0.0 and original_radius > 0.0, (
        original_intensity, original_radius, light.get_life_span(),
        light.get_editor_property("FadeAge"), light.get_editor_property("TargetIntensity"),
    )
    origin = light.get_actor_location()
    set_active(pointer(expired), False)
    close.set_actor_location(origin + unreal.Vector(6000, 0, 0), False, True)
    assert light.get_actor_location() == origin, "Pooled patch moved the fading light"
    timers = timer_manager(pointer(world))
    frame = ctypes.c_uint64.in_dll(ed.core, "?GFrameCounter@@3_KA")
    original_frame = frame.value
    levels = []
    try:
        for delta in (0.0, 0.25, 0.25):
            frame.value += 1
            tick_timers(timers, delta)
            mission.call_method("RefreshFlameLights")
            light.call_method("ReceiveTick", (0.016,))
            levels.append((point.get_editor_property("intensity"), point.get_editor_property("attenuation_radius")))
            if len(levels) == 2:
                parents = [actor.get_attach_parent_actor() for actor in game.get_all_actors_of_class(world, light_class)]
                assert close in parents and survivor in parents, "A nearby active patch should take over during the fade"
        frame.value += 1
        tick_timers(timers, 0.14)
        mission.call_method("RefreshFlameLights")
    finally:
        frame.value = original_frame
    for initial, early, late in zip(levels[0], levels[1], levels[2]):
        assert 0.0 < late < early < initial, levels
    parents = [actor.get_attach_parent_actor() for actor in game.get_all_actors_of_class(world, light_class)]
    assert close not in parents, "Light survived past its fade"
    assert survivor in parents, "An active patch did not take over lighting"
    return levels


world = level.get_editor_world()
assert world and not game.get_player_controller(world, 0)
controller = spawn(unreal.PlayerController, unreal.Vector())
add_controller(pointer(world), pointer(controller))
spawn_camera(pointer(controller))
camera = game.get_player_camera_manager(world, 0)
assert camera, "Missing the local camera manager"
origin = camera.get_actor_location()

mission_class = unreal.load_class(None, "/Game/FlameLight/InitCave.InitCave_C")
flame_class = unreal.load_class(None, "/Game/WeaponsNTools/FlameThrower/BP_StickyFlame.BP_StickyFlame_C")
light_class = unreal.load_class(None, "/Game/FlameLight/BP_StickyFlameLight.BP_StickyFlameLight_C")
flag_class = unreal.load_class(None, "/Game/FlameLight/BP_FlameLightSettingFlag.BP_FlameLightSettingFlag_C")
hub_class = unreal.load_class(None, "/Game/FlameLight/BP_FlameLightHubRegistration.BP_FlameLightHubRegistration_C")
slot = "FlameLight_StickyLightsOff"
intensity_slot = "FlameLight_StickyIntensity"
radius_slot = "FlameLight_StickyRadius"
flicker_member, flicker_slot = g.FLICKER_SETTING
assert mission_class and flame_class and light_class and flag_class
assert not any(game.does_save_game_exist(name, 0) for name in (slot, intensity_slot, radius_slot, flicker_slot)), "Existing lighting save slot"
mission = spawn(mission_class, origin)
close = spawn(flame_class, origin + unreal.Vector(350, 0, 0))
inactive = spawn(flame_class, origin + unreal.Vector(420, 0, 0))
distant = spawn(flame_class, origin + unreal.Vector(3500, 0, 0))
close_particles = add_particles(close, True)
add_particles(inactive, False)
add_particles(distant, True)
trail = []
isolated = []

try:
    mission.call_method("ReceiveBeginPlay")
    assert unreal.SystemLibrary.timer_exists(mission, "RefreshFlameLights"), "The mission scan timer never started"
    assert game.save_game_to_slot(game.create_save_game_object(flag_class), slot, 0)
    mission.call_method("ReloadFlameSettings")
    mission.call_method("RefreshFlameLights")
    assert not game.get_all_actors_of_class(world, light_class), "Lights disabled"
    assert game.delete_game_in_slot(slot, 0)
    mission.call_method("ReloadFlameSettings")
    mission.call_method("RefreshFlameLights")
    lights = game.get_all_actors_of_class(world, light_class)
    assert len(lights) == 1, "Expected one light, got {}".format(len(lights))
    light = lights[0]
    assert light.get_attach_parent_actor() == close
    offset = light.get_actor_location() - close.get_actor_location()
    assert abs(offset.z - 34.0) < 0.1
    lifetime = light.get_life_span()
    assert 0.5 < lifetime < 0.65
    component = light.get_editor_property("point_light_component")
    baseline = light.get_editor_property("TargetIntensity")
    assert abs(baseline - 8.0) < 0.001
    assert light.get_editor_property(flicker_member)
    phase = light.get_editor_property("FlickerTime")
    mission.call_method("RefreshFlameLights")
    assert light.get_editor_property("FlickerTime") == phase, "Scanning restarted the flicker"
    flicker_levels = []
    light.call_method("ReceiveTick", (0.12,))
    for _ in range(20):
        light.call_method("ReceiveTick", (0.05,))
        flicker_levels.append(component.get_editor_property("intensity"))
        assert abs(component.get_editor_property("attenuation_radius") - 700.0) < 0.001
    minimum, maximum = min(flicker_levels), max(flicker_levels)
    assert 0.959 * baseline < minimum < maximum < 1.041 * baseline, (minimum, maximum)
    assert all(abs(b - a) < 0.02 * baseline for a, b in zip(flicker_levels, flicker_levels[1:]))
    assert game.save_game_to_slot(game.create_save_game_object(flag_class), flicker_slot, 0)
    mission.call_method("ReloadFlameSettings")
    mission.call_method("RefreshFlameLights")
    assert not light.get_editor_property(flicker_member)
    light.call_method("ReceiveTick", (0.016,))
    assert abs(component.get_editor_property("attenuation_radius") - 700.0) < 0.001
    assert abs(component.get_editor_property("intensity") - 8.0) < 0.001, (
        component.get_editor_property("intensity"), light.get_editor_property("FadeAge"), light.get_life_span(),
    )
    settings = game.create_save_game_object(flag_class)
    scale = ed.property_ptr(pointer(flag_class), "StickyIntensityScale")
    set_float(scale, pointer(settings), ctypes.byref(ctypes.c_float(6.0)), 0)
    assert game.save_game_to_slot(settings, intensity_slot, 0)
    mission.call_method("ReloadFlameSettings")
    mission.call_method("RefreshFlameLights")
    assert game.get_all_actors_of_class(world, light_class) == lights, "Duplicate sticky light"
    scaled_intensity = light.get_editor_property("TargetIntensity")
    assert abs(scaled_intensity - 96.0) < 0.001
    assert abs(component.get_editor_property("attenuation_radius") - 700.0) < 0.001
    radius = ed.property_ptr(pointer(flag_class), "StickyRadiusScale")
    set_float(radius, pointer(settings), ctypes.byref(ctypes.c_float(6.0)), 0)
    assert game.save_game_to_slot(settings, radius_slot, 0)
    mission.call_method("ReloadFlameSettings")
    mission.call_method("RefreshFlameLights")
    light.call_method("ReceiveTick", (0.016,))
    scaled_radius = component.get_editor_property("attenuation_radius")
    assert abs(scaled_radius - 2100.0) < 0.001
    assert abs(light.get_editor_property("TargetIntensity") - 96.0) < 0.001

    for row in range(5):
        for column in range(6):
            patch = spawn(flame_class, origin + unreal.Vector(450 + column * 50, row * 50, 0))
            add_particles(patch, True)
            trail.append(patch)
    leading_patch = spawn(flame_class, origin + unreal.Vector(1100, 200, 0))
    add_particles(leading_patch, True)
    trail.append(leading_patch)
    mission.call_method("RefreshFlameLights")
    sweep_lights = game.get_all_actors_of_class(world, light_class)
    assert len(sweep_lights) < len(trail), "Dense Sticky Flames each got a light"
    assert any(light.get_attach_parent_actor() == leading_patch for light in sweep_lights), "Leading patch waited for a slot"
    for patch in trail:
        near = False
        for nearby_light in sweep_lights:
            delta = patch.get_actor_location() - nearby_light.get_actor_location()
            if delta.x ** 2 + delta.y ** 2 + delta.z ** 2 <= 150.01 ** 2:
                near = True
                break
        assert near, "Sticky Flame did not receive a nearby light"

    for index in range(30):
        row, column = divmod(index, 6)
        patch = spawn(flame_class, origin + unreal.Vector(-500 - column * 220, -500 - row * 220, 0))
        add_particles(patch, True)
        isolated.append(patch)
    mission.call_method("RefreshFlameLights")
    all_lights = game.get_all_actors_of_class(world, light_class)
    lit_patches = {light.get_attach_parent_actor().get_path_name() for light in all_lights}
    assert all(patch.get_path_name() in lit_patches for patch in isolated), "An isolated patch was skipped"

    # Place the survivor on the side of the expired anchor away from the
    # rest of the trail, so the nearest remaining light is clearly too far.
    survivor = spawn(flame_class, origin + unreal.Vector(225, 0, 0))
    add_particles(survivor, True)
    trail.append(survivor)
    mission.call_method("RefreshFlameLights")
    assert all(light.get_attach_parent_actor() != survivor
               for light in game.get_all_actors_of_class(world, light_class))
    fade_levels = check_expiry_and_handoff(mission, close_particles, light, survivor)
    report = Path(__file__).resolve().parents[1] / ".toolchain" / "sticky-flame-lighting-runtime.json"
    report.write_text(json.dumps({
        "near_flame_attached_light": True,
        "light_offset_z": offset.z,
        "life_span": lifetime,
        "no_duplicate_light_on_refresh": True,
        "inactive_and_distant_sources_skipped": True,
        "disabled_setting_skipped_sources": True,
        "intensity_after_slider_reload": scaled_intensity,
        "radius_after_slider_reload": scaled_radius,
        "sweep_patches": len(trail) - 1,
        "sweep_lights": len(sweep_lights),
        "leading_patch_lit_on_first_scan": True,
        "isolated_patches_lit": len(isolated),
        "total_sticky_lights": len(all_lights),
        "expired_light_removed_and_survivor_relit": True,
        "sticky_intensity_and_radius_during_fade": fade_levels,
        "flicker_intensity_range": [minimum, maximum],
        "flicker_kept_radius_steady_and_could_be_disabled": True,
    }, indent=2))
finally:
    for name in (slot, intensity_slot, radius_slot, flicker_slot):
        if game.does_save_game_exist(name, 0):
            game.delete_game_in_slot(name, 0)
    spawned = game.get_all_actors_of_class(world, light_class) + game.get_all_actors_of_class(world, hub_class)
    for actor in spawned + trail + isolated + [close, inactive, distant, mission, camera, controller]:
        level.destroy_actor(actor)
