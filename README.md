# Flame Light for Deep Rock Galactic

Flame Light is a client-side Blueprint mod in development. It adds warm point lights to burning enemies and to lingering CRSPR Sticky Flame patches. The Lighting page in Mod Hub controls the two effects individually. Each switch starts enabled and persists across missions and restarts. Light intensity controls brightness from 25% to 600%. Light radius controls reach from 50% to 600%. Both default to 300%, display their current percentage, and save independently.

## Lighting

- Burning enemy lights attach to pawns with a live enemy health component whose temperature component reports `IsOnFire`. This includes the pathfinding pawn class used by Glyphids and can include burns inflicted by weapons other than the CRSPR.
- Sticky Flame lights attach to instances of the CRSPR's `BP_StickyFlame`. Patches within 1.5 meters of another Sticky Flame light share its illumination. Lights follow the game actor's lifetime, including upgrades that extend Sticky Flame duration.
- Both effects use movable, shadowless point lights. The mission actor checks for sources within 26 meters of the view every 125 ms. Each qualifying source can create a light. Lights expire after 280 ms without renewal. These are initial tuning values.

The installed Season 7 Steam package contains the Sticky Flame actor at `/Game/WeaponsNTools/FlameThrower/BP_StickyFlame.BP_StickyFlame_C` and the four enemy burn particle sizes. The generator uses references to the original game classes and creates its own light actors.

## Build and install

Enable [Mod Hub](https://mod.io/g/drg/m/mod-hub) in DRG. For a local installation, place `FlameLight.pak` in `FSD/Mods/FlameLight/FlameLight.pak` under the game installation and restart the game. Press **H** with the default Mod Hub keybind and open **Flame Light → Lighting**.

### Source checkout

The seven authoring Blueprints are in [Content/FlameLight](Content/FlameLight). The Python authoring and test tools are in [Tools](Tools). The Linux build scripts expect the [DRG Community Modkit](https://github.com/DRG-Modding/Community-Modkit) at `.toolchain/Community-Modkit-main`, the matching Win64 modkit editor at `.toolchain/drg-engine`, and Steam's Proton Experimental. Configure the modkit to read your local game installation and supply the Mod Hub authoring interfaces.

Import the tracked assets into a fresh modkit project before building.

```sh
mkdir -p .toolchain/Community-Modkit-main/Content/FlameLight
cp Content/FlameLight/*.uasset .toolchain/Community-Modkit-main/Content/FlameLight/
bash Tools/build_flame_light.sh
```

The build script cooks the seven mod assets, validates the PAK with UnrealPak, and prints its path. After editing Blueprints in the modkit, copy the changed `.uasset` files back into `Content/FlameLight` to commit them. Use Git for the authoring files and mod.io for distributing the cooked PAK.

In-game testing confirmed lighting on burning Glyphids, including Praetorians, and CRSPR Sticky Flame sweeps. The cooked tests cover both lights, the Mod Hub controls, and settings persistence.

Run `bash Tools/run_editor_python.sh Tools/test_sticky_flame_lighting.py` to verify dense sweeps, isolated patches, and the handoff when a shared light's source extinguishes.

Run `bash Tools/run_editor_python.sh Tools/test_burning_enemy_lighting.py` to verify enemy light attachment, range, expiry, and filtering with simulated health and temperature states.

## C++ editor generator

The optional Windows editor plugin contains the original generation workflow. Use the Blueprint tools and saved modkit project for the current intensity controls and shared Sticky Flame lights.

1. Set up the [DRG Community Modkit](https://github.com/DRG-Modding/Community-Modkit) with its matching Unreal Editor build. The current modkit reads assets from the installed game. On Linux, its setup requires building the matching engine tag from source after linking Epic Games and GitHub. [Epic account linking instructions](https://www.unrealengine.com/en-US/ue-on-github)
2. Copy `Plugins/FlameLightEditor` into the project's `Plugins` folder. Build/open the editor project and enable **Flame Light Blueprint Generator**. Building this C++ editor plugin against the Win64 modkit requires the Windows C++ build toolchain described in the modkit's prerequisites.
3. Run `FlameLight.Generate` in the editor's Output Log command box. It creates `InitCave`, `BP_BurningEnemyLight`, `BP_StickyFlameLight`, `BP_FlameLightSettingFlag`, and `WBP_FlameLightSettings` under `Content/FlameLight`. The console reports missing classes, pins, and compile errors. The command refuses to overwrite existing generated assets.

The C++ plugin runs in the editor. Its output uses stock Unreal nodes and references the game's FSD classes. [DRG Blueprint loading and packaging guide](https://drg-modding.github.io/docs/guides/blueprint-modding-guide.html)

## Mod Hub page

`InitSpacerig` and `InitCave` spawn the actor that implements `IHubMod`. It creates the Lighting page on first request and returns the same page on subsequent requests. The page implements `IHubPageWidget`. Each checkbox updates its own SaveGame slot and refreshes the current mission's lighting settings. Each slider saves to its own slot after a short pause in adjustments. The mission loads the saved values at startup, and the next scan applies brightness and radius changes to lights already present.

The local modkit contains three Mod Hub interfaces recovered from the [archived Season 4 modkit](https://drive.google.com/file/d/1fHSIPI14A9GJhrFsSjlh8e2t06AECYAO/view?usp=sharing). The runtime mod provides the interfaces when the game loads the PAK. [Mod Hub Blueprint authoring walkthrough](https://modgo.org/dib-rag-gaelreogtig-modeu-gaebal-part-2-peurojegteu-mic-hwangyeong-seoljeong/)

## Package and verify

Cook for WindowsNoEditor and pack the cooked `FSD/Content/FlameLight` files, including package sidecars. Use the mod project's cook/pack tooling, with a whitelist restricted to that folder. Keep the PAK/mod name and Blueprint folder name as `FlameLight`. Test using the game's mod integration with Mod Hub enabled. [DRG Blueprint packaging guide](https://drg-modding.github.io/docs/guides/blueprint-modding-guide.html)

- Shoot a dark floor and wall with the CRSPR. Check for terrain lighting along the trail, including the leading edge of a continuous sweep, and verify it disappears after the flames expire. Repeat with Sticky Fuel.
- Ignite a live Glyphid and follow it as it moves. Check that its surroundings light up and that the light clears when it dies, cools or undergoes temperature shock. Repeat with another ignition source.
- In Mod Hub, switch each effect off and on independently, then change maps and restart to check persistence.
- Repeat as a joining client with another Driller wielding the CRSPR. Check that remote sticky patches and ignited enemies light up locally.
