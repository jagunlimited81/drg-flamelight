"""Create the starting assets for the Blueprint-only Flame Light build."""

import unreal


CONTENT_PATH = "/Game/FlameLight"
LIGHT_COLOR = unreal.Color(r=255, g=117, b=45, a=255)
ASSETS = unreal.EditorAssetLibrary
ASSET_TOOLS = unreal.AssetToolsHelpers.get_asset_tools()


def create_blueprint(name, parent, light_settings=None):
    path = "{}/{}".format(CONTENT_PATH, name)
    if ASSETS.does_asset_exist(path):
        unreal.log("Flame Light: using existing asset {}".format(path))
        return

    factory = unreal.BlueprintFactory()
    factory.set_editor_property("parent_class", parent)
    blueprint = ASSET_TOOLS.create_asset(name, CONTENT_PATH, unreal.Blueprint, factory)
    if not blueprint:
        raise RuntimeError("Could not create {}".format(path))

    generated_class = ASSETS.load_blueprint_class(path)
    if not generated_class:
        raise RuntimeError("Could not load the Blueprint class for {}".format(path))

    defaults = unreal.get_default_object(generated_class)
    defaults.set_editor_property("replicates", False)
    if light_settings:
        intensity, radius = light_settings
        light = defaults.get_editor_property("point_light_component")
        light.set_editor_property("mobility", unreal.ComponentMobility.MOVABLE)
        light.set_editor_property("cast_shadows", False)
        light.set_editor_property("use_inverse_squared_falloff", False)
        light.set_editor_property("light_color", LIGHT_COLOR)
        light.set_editor_property("intensity", intensity)
        light.set_editor_property("attenuation_radius", radius)

    if not ASSETS.save_loaded_asset(blueprint, only_if_is_dirty=False):
        raise RuntimeError("Could not save {}".format(path))
    unreal.log("Flame Light: saved {}".format(path))


create_blueprint("BP_BurningEnemyLight", unreal.PointLight, (7.0, 450.0))
create_blueprint("BP_StickyFlameLight", unreal.PointLight, (5.0, 350.0))
create_blueprint("InitCave", unreal.Actor)
unreal.log("FLAME_LIGHT_BLUEPRINT_ASSETS_READY")
