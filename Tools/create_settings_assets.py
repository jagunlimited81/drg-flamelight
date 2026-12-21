"""Create the assets used by the Flame Light settings page."""

import unreal


CONTENT_PATH = "/Game/FlameLight"


def create_asset(name, asset_class, factory):
    path = "{}/{}".format(CONTENT_PATH, name)
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        return

    asset = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        name, CONTENT_PATH, asset_class, factory
    )
    if not asset or not unreal.EditorAssetLibrary.save_loaded_asset(
        asset, only_if_is_dirty=False
    ):
        raise RuntimeError("Could not save " + path)


for name, parent in (
    ("BP_FlameLightSettingFlag", unreal.SaveGame),
    ("BP_FlameLightHubRegistration", unreal.Actor),
    ("InitSpacerig", unreal.Actor),
):
    factory = unreal.BlueprintFactory()
    factory.set_editor_property("parent_class", parent)
    create_asset(name, unreal.Blueprint, factory)

create_asset(
    "WBP_FlameLightSettings", unreal.WidgetBlueprint, unreal.WidgetBlueprintFactory()
)
unreal.log("FLAME_LIGHT_SETTINGS_ASSETS_READY")
