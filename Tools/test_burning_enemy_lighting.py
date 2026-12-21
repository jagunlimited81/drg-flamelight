"""Exercise the compiled burning-enemy scan with editor-only component fixtures."""

import ctypes
import json
from pathlib import Path
import sys

import unreal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import editor_blueprints as ed

level = unreal.EditorLevelLibrary
game = unreal.GameplayStatics
add_controller = ed.native(ed.engine, "?AddController@UWorld@@QEAAXPEAVAController@@@Z", None, ed.P, ed.P)
spawn_camera = ed.native(ed.engine, "?SpawnPlayerCameraManager@APlayerController@@UEAAXXZ", None, ed.P)
add_component = ed.native(ed.engine, "?AddOwnedComponent@AActor@@QEAAXPEAVUActorComponent@@@Z", None, ed.P, ed.P)
register_component = ed.native(ed.engine, "?RegisterComponent@UActorComponent@@QEAAXXZ", None, ed.P)
set_active = ed.native(ed.engine, "?SetActiveFlag@UActorComponent@@QEAAX_N@Z", None, ed.P, ed.B)
set_float = ed.native(ed.objects, "?SetPropertyValue_InContainer@?$TProperty@MVFNumericProperty@@@@QEBAXPEAXAEBMH@Z",
                      None, ed.P, ed.P, ed.P, ed.I)
set_native = ed.native(ed.objects, "?SetNativeFunc@UFunction@@QEAAXP6AXPEAVUObject@@AEAUFFrame@@QEAX@Z@Z",
                       None, ed.P, ed.P)
get_native = ed.native(ed.objects, "?GetNativeFunc@UFunction@@QEBAP6AXPEAVUObject@@AEAUFFrame@@QEAX@ZXZ",
                       ed.P, ed.P)
has_flags = ed.native(ed.objects, "?HasAnyFunctionFlags@UFunction@@QEBA_NW4EFunctionFlags@@@Z", ed.B, ed.P, ed.I)
timer_manager = ed.native(ed.engine, "?GetTimerManager@UWorld@@QEBAAEAVFTimerManager@@XZ", ed.P, ed.P)
tick_timers = ed.native(ed.engine, "?Tick@FTimerManager@@QEAAXM@Z", None, ed.P, ctypes.c_float)


def object_pointer(obj):
    return ed.object_ptr(obj.get_path_name())


def use_active_state_for_test_query(class_path, name):
    # The modkit supplies game signatures without the gameplay simulation.
    # In this commandlet, feed its two no-argument bool queries from the
    # built-in ActorComponent active flag rather than duplicating the scan.
    assert unreal.load_class(None, class_path)
    replacement = ctypes.cast(getattr(ed.engine, "?execIsActive@UActorComponent@@SAXPEAVUObject@@AEAUFFrame@@QEAX@Z"), ed.P)
    function = ed.object_ptr(class_path + ":" + name)
    # Suzie deliberately imports game functions as scripts. Validate this
    # editor build's flag field layout before making the fixture callable
    # through the stock ActorComponent native thunk.
    accessor = ctypes.cast(has_flags, ed.P).value
    assert ctypes.string_at(accessor, 6) == bytes.fromhex("8591c0000000")
    flags = ctypes.c_uint32.from_address(function + 0xC0)
    native_flag = 0x400
    assert not has_flags(function, native_flag)
    original_queries.append((function, get_native(function), flags, flags.value))
    flags.value |= native_flag
    set_native(function, replacement)



def component(pawn, cls, active, query):
    result = unreal.new_object(cls, outer=pawn)
    ptr = object_pointer(result)
    add_component(object_pointer(pawn), ptr)
    register_component(ptr)
    set_active(ptr, active)
    assert result.call_method(query) == active, query
    return result


def enemy(position, burning, alive):
    pawn = level.spawn_actor_from_class(unreal.Character, position)
    assert pawn
    enemies.append(pawn)
    temperature = component(pawn, enemy_temperature, burning, "IsOnFire")
    component(pawn, enemy_health, alive, "IsAlive")
    return pawn, temperature


def parents():
    return {light.get_attach_parent_actor().get_path_name()
            for light in game.get_all_actors_of_class(world, light_class)}


original_queries = []
use_active_state_for_test_query("/Script/FSD.TemperatureComponent", "IsOnFire")
use_active_state_for_test_query("/Script/FSD.HealthComponentBase", "IsAlive")
enemy_temperature = unreal.load_class(None, "/Script/FSD.EnemyTemperatureComponent")
enemy_health = unreal.load_class(None, "/Script/FSD.EnemyHealthComponent")
mission_class = unreal.load_class(None, "/Game/FlameLight/InitCave.InitCave_C")
light_class = unreal.load_class(None, "/Game/FlameLight/BP_BurningEnemyLight.BP_BurningEnemyLight_C")
flag_class = unreal.load_class(None, "/Game/FlameLight/BP_FlameLightSettingFlag.BP_FlameLightSettingFlag_C")
slot = "FlameLight_EnemyLightsOff"
radius_slot = "FlameLight_EnemyRadius"
assert not any(game.does_save_game_exist(name, 0) for name in (slot, radius_slot)), "Existing enemy light save slot"
world = level.get_editor_world()
assert world and not game.get_player_controller(world, 0)
controller = level.spawn_actor_from_class(unreal.PlayerController, unreal.Vector())
add_controller(object_pointer(world), object_pointer(controller))
spawn_camera(object_pointer(controller))
camera = game.get_player_camera_manager(world, 0)
origin = camera.get_actor_location()
mission = level.spawn_actor_from_class(mission_class, origin)
enemies = []

try:
    hot, temperature = enemy(origin + unreal.Vector(300, 0, 0), True, True)
    cold, _ = enemy(origin + unreal.Vector(460, 0, 0), False, True)
    dead, _ = enemy(origin + unreal.Vector(620, 0, 0), True, False)
    far, _ = enemy(origin + unreal.Vector(3200, 0, 0), True, True)
    assert game.save_game_to_slot(game.create_save_game_object(flag_class), slot, 0)
    mission.call_method("ReloadFlameSettings")
    mission.call_method("RefreshFlameLights")
    assert not parents(), "Enemy lights are disabled"
    assert game.delete_game_in_slot(slot, 0)
    mission.call_method("ReloadFlameSettings")
    mission.call_method("RefreshFlameLights")
    assert parents() == {hot.get_path_name()}, "Expected only the live, nearby burning pawn"

    lights = game.get_all_actors_of_class(world, light_class)
    assert len(lights) == 1
    light = lights[0]
    assert abs(light.get_actor_location().z - hot.get_actor_location().z - 32) < 0.1
    light_component = light.get_editor_property("point_light_component")
    assert abs(light.get_editor_property("TargetIntensity") - 60) < 0.01
    assert abs(light_component.get_editor_property("attenuation_radius") - 1350) < 0.01
    radius_settings = game.create_save_game_object(flag_class)
    radius = ed.property_ptr(object_pointer(flag_class), "EnemyRadiusScale")
    set_float(radius, object_pointer(radius_settings), ctypes.byref(ctypes.c_float(6.0)), 0)
    assert game.save_game_to_slot(radius_settings, radius_slot, 0)
    mission.call_method("ReloadFlameSettings")
    mission.call_method("RefreshFlameLights")
    assert game.get_all_actors_of_class(world, light_class) == lights, "Duplicate burning-enemy light"
    assert abs(light_component.get_editor_property("attenuation_radius") - 2700) < 0.01
    assert abs(light.get_editor_property("TargetIntensity") - 60) < 0.01

    more = [enemy(origin + unreal.Vector(-250 - 150 * (index % 5), -250 - 150 * (index // 5), 0), True, True)[0]
            for index in range(22)]
    mission.call_method("RefreshFlameLights")
    assert len(parents()) == 23
    assert all(pawn.get_path_name() in parents() for pawn in more)

    set_active(object_pointer(temperature), False)
    timers = timer_manager(object_pointer(world))
    frame = ctypes.c_uint64.in_dll(ed.core, "?GFrameCounter@@3_KA")
    original_frame = frame.value
    try:
        for delta in (0.0, 0.15, 0.15):
            frame.value += 1
            tick_timers(timers, delta)
            mission.call_method("RefreshFlameLights")
    finally:
        frame.value = original_frame
    assert hot.get_path_name() not in parents()
    assert len(parents()) == 22
    report = Path(__file__).resolve().parents[1] / ".toolchain" / "burning-enemy-lighting-runtime.json"
    report.write_text(json.dumps({
        "test_scope": "compiled mission Blueprint with simulated enemy health and temperature",
        "near_living_enemy_attached_light": True,
        "cold_dead_and_distant_enemies_skipped": True,
        "disabled_setting_skipped_sources": True,
        "no_duplicate_on_refresh": True,
        "simultaneous_lights": 23,
        "light_expired_after_extinguishing": True,
        "radius_updated_independently": True,
    }, indent=2))
finally:
    for name in (slot, radius_slot):
        if game.does_save_game_exist(name, 0):
            game.delete_game_in_slot(name, 0)
    for pawn in game.get_all_actors_of_class(world, light_class) + enemies + [mission, camera, controller]:
        level.destroy_actor(pawn)
    for function, thunk, flags, original in original_queries:
        set_native(function, thunk)
        flags.value = original
