"""Exercise the new effects against the installed game's classes in the modkit."""

import ctypes as c
import json
from pathlib import Path
import sys

import unreal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import create_lighting_graph as g
import editor_blueprints as ed

game = unreal.GameplayStatics
level = unreal.EditorLevelLibrary
add_controller = ed.native(ed.engine, "?AddController@UWorld@@QEAAXPEAVAController@@@Z", None, ed.P, ed.P)
spawn_camera = ed.native(ed.engine, "?SpawnPlayerCameraManager@APlayerController@@UEAAXXZ", None, ed.P)
set_active = ed.native(ed.engine, "?SetActiveFlag@UActorComponent@@QEAAX_N@Z", None, ed.P, ed.B)
set_bool = ed.native(ed.objects, "?SetPropertyValue_InContainer@FBoolProperty@@QEBAXPEAX_NH@Z",
                     None, ed.P, ed.P, ed.B, ed.I)
set_float = ed.native(ed.objects, "?SetPropertyValue_InContainer@?$TProperty@MVFNumericProperty@@@@QEBAXPEAXAEBMH@Z",
                      None, ed.P, ed.P, ed.P, ed.I)


def ptr(obj):
    return ed.object_ptr(obj.get_path_name())


def spawn(class_path, position):
    actor = level.spawn_actor_from_class(unreal.load_class(None, class_path), position)
    assert actor, class_path
    return actor


def lights(name):
    return list(game.get_all_actors_of_class(world, unreal.load_class(None, g.light_class_path(name))))


def light_sources(name):
    return {light.get_attach_parent_actor() for light in lights(name)}


world = level.get_editor_world()
assert world and not game.get_player_controller(world, 0)
controller = level.spawn_actor_from_class(unreal.PlayerController, unreal.Vector())
add_controller(ptr(world), ptr(controller))
spawn_camera(ptr(controller))
camera = game.get_player_camera_manager(world, 0)
origin = camera.get_actor_location()
mission = spawn(g.light_class_path("InitCave"), origin)
weapon = spawn("/Game/WeaponsNTools/FlameThrower/WPN_FlameThrower.WPN_FlameThrower_C",
               origin + unreal.Vector(120, 0, 0))
wall = spawn(g.FLAME_WALL_CLASS, origin + unreal.Vector(750, 0, 0))
patch = spawn(g.INCENDIARY_CLASS, origin + unreal.Vector(450, 300, 0))
particles = patch.get_component_by_class(unreal.ParticleSystemComponent)
assert particles and particles.get_name() == "FlameParticles"
firing = ed.property_ptr(ed.object_ptr("/Script/FSD.AmmoDrivenWeapon"), "IsFiring")
flag = unreal.load_class(None, g.SAVE_FLAG)
stream_slot = g.SETTINGS[2][1]
incendiary_slot = g.SETTINGS[3][1]
crspr_member, crspr_slot, *_ = g.HUE_SETTINGS[0]
grenade_member, grenade_slot, *_ = g.HUE_SETTINGS[2]
tuning = [spec for spec in g.SCALE_SETTINGS if spec[0].startswith(("Stream", "Incendiary"))]
flicker_member, flicker_slot = g.FLICKER_SETTING
slots = (stream_slot, incendiary_slot, crspr_slot, grenade_slot, flicker_slot, *(item[1] for item in tuning))
assert not any(game.does_save_game_exist(slot, 0) for slot in slots)
stream_name = "BP_FlameStreamLight"
pulse_name = g.STREAM_PULSE
incendiary_name = "BP_IncendiaryLight"
blocker = None

try:
    set_bool(firing, ptr(weapon), True, 0)
    assert game.save_game_to_slot(game.create_save_game_object(flag), flicker_slot, 0)
    assert game.save_game_to_slot(game.create_save_game_object(flag), stream_slot, 0)
    mission.call_method("ReloadFlameSettings")
    mission.call_method("RefreshFlameStream")
    assert not lights(stream_name) and not lights(pulse_name), "Disabled stream produced light"
    assert game.delete_game_in_slot(stream_slot, 0)
    mission.call_method("ReloadFlameSettings")
    set_bool(firing, ptr(weapon), False, 0)
    set_active(ptr(particles), False)
    mission.call_method("RefreshFlameStream")
    mission.call_method("RefreshFlameLights")
    assert light_sources(stream_name) == {wall}, "Only the Hellfire projectile should emit light"
    assert not lights(pulse_name), "Idle flamethrower emitted a light pulse"
    assert not lights(incendiary_name), "Inactive grenade flame emitted light"
    set_bool(firing, ptr(weapon), True, 0)
    set_active(ptr(particles), True)
    assert game.save_game_to_slot(game.create_save_game_object(flag), incendiary_slot, 0)
    mission.call_method("ReloadFlameSettings")
    mission.call_method("RefreshFlameStream")
    mission.call_method("RefreshFlameLights")
    assert light_sources(stream_name) == {wall}, "Hellfire projectile did not emit light"
    def intensity(actor):
        return actor.get_editor_property("point_light_component").get_editor_property("intensity")

    first = sorted(lights(pulse_name), key=lambda actor: actor.get_actor_location().x)
    assert len(first) == 5, len(first)
    positions = [actor.get_actor_location() for actor in first]
    for index, actor in enumerate(first):
        assert actor.get_attach_parent_actor() is None
        assert abs(positions[index].x - positions[0].x - index * 200) < 1
        actor.call_method("ReceiveTick", (0.05,))
    assert intensity(first[0]) > 0 and all(intensity(actor) == 0 for actor in first[1:])

    weapon.set_actor_rotation(unreal.Rotator(yaw=90.0), False)
    mission.call_method("RefreshFlameStream")
    second = sorted(set(lights(pulse_name)) - set(first), key=lambda actor: actor.get_actor_location().y)
    assert len(second) == 5
    second_start = second[0].get_actor_location() - unreal.Vector(0, 100, 0)
    assert abs(second[-1].get_actor_location().y - second_start.y - 900) < 1
    set_bool(firing, ptr(weapon), False, 0)
    mission.call_method("RefreshFlameStream")
    assert set(lights(pulse_name)) == set(first + second)
    for actor, position in zip(first, positions):
        actor.call_method("ReceiveTick", (0.16,))
        assert actor.get_actor_location() == position and intensity(actor) > 0
        actor.call_method("ReceiveTick", (0.3,))
        assert intensity(actor) == 0

    blocker = level.spawn_actor_from_class(unreal.StaticMeshActor, second_start + unreal.Vector(0, 500, 0))
    mesh = blocker.get_component_by_class(unreal.StaticMeshComponent)
    mesh.set_static_mesh(unreal.load_asset("/Engine/BasicShapes/Cube"))
    mesh.set_collision_profile_name("BlockAll")
    set_bool(firing, ptr(weapon), True, 0)
    mission.call_method("RefreshFlameStream")
    clipped = set(lights(pulse_name)) - set(first + second)
    assert len(clipped) == 2
    assert all(0 < actor.get_actor_location().y - second_start.y < 450 for actor in clipped)
    level.destroy_actor(blocker)
    blocker = None
    assert not lights(incendiary_name), "Incendiary lighting ignored its toggle"
    assert game.delete_game_in_slot(incendiary_slot, 0)
    mission.call_method("ReloadFlameSettings")
    mission.call_method("RefreshFlameLights")
    assert light_sources(incendiary_name) == {patch}

    # Step through every phase of the emission interval with a fixed aim.
    # At each depth all contributing lights coincide, so their sum controls
    # brightness everywhere, independently of the configured falloff radius.
    known = set(first + second) | clipped
    errors = {}
    for fps in (30, 60, 90, 120, 144):
        active = []
        worst_error = 0.0
        next_sample = 0
        for frame in range(fps):
            if frame * g.STREAM_SAMPLES_PER_SECOND >= next_sample * fps:
                mission.call_method("RefreshFlameStream")
                fresh = set(lights(pulse_name)) - known
                assert len(fresh) == 5
                active.extend(fresh)
                known.update(fresh)
                next_sample += 1
            totals = [0.0] * 5
            for actor in active:
                actor.call_method("ReceiveTick", (1.0 / fps,))
                depth = actor.get_actor_location().y - second_start.y
                totals[round((depth - 100) / 200)] += intensity(actor)
            if frame >= fps // 2:
                expected = 2 * second[0].get_editor_property("TargetIntensity")
                worst_error = max(worst_error, *(abs(value / expected - 1) for value in totals))
        errors[fps] = worst_error
        # At 144 FPS the timer alternates between nine and ten frames.
        assert worst_error < (0.05 if fps == 144 else 0.001), errors
        known.difference_update(active)
        for actor in active:
            level.destroy_actor(actor)

    light = lights(incendiary_name)[0]
    point = light.get_editor_property("point_light_component")
    brightness = light.get_editor_property("TargetIntensity")
    assert not light.get_editor_property("replicates")
    assert brightness > 0.0 and point.get_editor_property("intensity") == 0.0
    light.call_method("ReceiveTick", (0.06,))
    halfway = point.get_editor_property("intensity")
    target_radius = light.get_editor_property("TargetRadius")
    initial_radius = point.get_editor_property("attenuation_radius")
    assert 0.0 < initial_radius < target_radius * 0.20, (initial_radius, target_radius)
    assert 0.0 < halfway < brightness, (halfway, brightness)
    light.call_method("ReceiveTick", (0.06,))
    assert abs(point.get_editor_property("intensity") - brightness) < 0.01
    assert light.is_actor_tick_enabled(), "Fade tick is disabled by default"

    light.call_method("ReceiveTick", (1.38,))
    intermediate_radius = point.get_editor_property("attenuation_radius")
    assert initial_radius < intermediate_radius < target_radius, intermediate_radius
    light.call_method("ReceiveTick", (1.5,))
    assert abs(point.get_editor_property("attenuation_radius") - target_radius) < 0.01

    for member, slot, hue in ((crspr_member, crspr_slot, 220.0), (grenade_member, grenade_slot, 120.0)):
        settings = game.create_save_game_object(flag)
        set_float(ed.property_ptr(ptr(flag), member), ptr(settings), c.byref(c.c_float(hue)), 0)
        assert game.save_game_to_slot(settings, slot, 0)
    for (member, slot, *_), value in zip(tuning, (2.0, 4.0, 4.0, 2.0)):
        settings = game.create_save_game_object(flag)
        set_float(ed.property_ptr(ptr(flag), member), ptr(settings), c.byref(c.c_float(value)), 0)
        assert game.save_game_to_slot(settings, slot, 0)
    mission.call_method("ReloadFlameSettings")
    mission.call_method("RefreshFlameLights")
    mission.call_method("RefreshFlameStream")
    assert light_sources(stream_name) == {wall} and lights(incendiary_name) == [light]
    batch = set(lights(pulse_name)) - known
    new = next(iter(batch))
    target = new.get_editor_property("TargetIntensity")
    assert abs(target - 2 * float(g.LIGHTS[pulse_name][0])) < 0.001
    assert new.get_editor_property("point_light_component").get_editor_property("attenuation_radius") == 480.0
    assert light.get_editor_property("TargetIntensity") == 64.0
    light.call_method("ReceiveTick", (0.016,))
    assert point.get_editor_property("attenuation_radius") == 800.0
    for actor in lights(stream_name) + [new]:
        color = actor.get_editor_property("point_light_component").get_light_color()
        assert color.b > color.r and color.b > color.g, "CRSPR hue did not reach the light"
    color = point.get_light_color()
    assert color.g > color.r and color.g > color.b, "Incendiary hue did not reach the light"

    set_active(ptr(particles), False)
    light.set_life_span(0.06)
    mission.call_method("RefreshFlameLights")
    light.call_method("ReceiveTick", (0.016,))
    fade_out = point.get_editor_property("intensity")
    assert 0.0 < fade_out < brightness, (fade_out, brightness)
    assert game.delete_game_in_slot(flicker_slot, 0)
    set_active(ptr(particles), True)
    mission.call_method("ReloadFlameSettings")
    mission.call_method("RefreshFlameLights")
    assert light.get_editor_property(flicker_member)
    light.call_method("ReceiveTick", (0.1,))
    nominal = light.get_editor_property("TargetIntensity")
    assert 0.959 * nominal <= point.get_editor_property("intensity") <= 1.041 * nominal
    report = Path(__file__).resolve().parents[1] / ".toolchain" / "stream-and-incendiary-runtime.json"
    report.write_text(json.dumps({
        "firing_weapon_and_hellfire_projectile": True,
        "idle_weapon_skipped": True,
        "active_grenade_flame": True,
        "inactive_and_disabled_grenade_flame_skipped": True,
        "halfway_through_fade_in": halfway,
        "full_brightness": brightness,
        "halfway_through_fade_out": fade_out,
        "distinct_hues_applied_to_existing_lights": True,
        "stream_and_incendiary_scales_applied_independently": True,
        "steady_stream_max_relative_error_by_fps": errors,
        "quick_turn_kept_existing_pulses_on_their_path": True,
        "trigger_release_let_pulses_finish": True,
        "wall_clipped_stream": True,
        "initial_radius_cm": initial_radius,
        "intermediate_radius_cm": intermediate_radius,
        "full_radius_cm": target_radius,
    }, indent=2))
finally:
    if blocker:
        level.destroy_actor(blocker)
    for slot in slots:
        if game.does_save_game_exist(slot, 0):
            game.delete_game_in_slot(slot, 0)
    for actor in lights(stream_name) + lights(pulse_name) + lights(incendiary_name) + [patch, wall, weapon, mission, camera, controller]:
        level.destroy_actor(actor)
