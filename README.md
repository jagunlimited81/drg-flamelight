# Burning, Fire and Flame Lights for Deep Rock Galactic

Burning, Fire and Flame Lights is a client-side Blueprint mod for Deep Rock Galactic. It lights burning enemies, the CRSPR's flame stream and Sticky Flames, and the fire left by the Gunner's incendiary grenade.

The **Lighting** page in Mod Hub has an independent switch for each effect. Each effect has its own intensity slider from 25% to 600% and radius slider from 50% to 600%. Sticky Flames default to 50% intensity and 200% radius. The other effects default to 300% for both. Existing shared intensity and radius values carry over as the starting values for each effect. Three color sliders preview and save hues for the CRSPR stream and Sticky Flames, burning enemies, and the incendiary grenade. Each starts orange. An existing shared hue supplies the initial value for each group. **Subtle fire flicker** gently varies brightness for Sticky Flames, incendiary fire, and burning enemies. It starts enabled. **Reset to defaults** restores all switches and sliders.

## Lighting

- Burning enemy lights follow live enemy pawns whose temperature component reports `IsOnFire`. Any weapon that sets the enemy on fire can trigger the effect.
- Sticky Flame patches within 1.5 meters of another Sticky Flame light share its illumination. Lights follow the patches’ active state, including upgrades that extend the burn. When a patch goes out, its light dims and shrinks in under a second.
- CRSPR illumination travels outward as the flame reaches successive points along its path. These points stay in place and crossfade during sustained fire, so a steady stream casts steady light. Turns leave the previous path to finish lighting up and fade away. The path stops at walls or the end of the stream. A light also follows the Hellfire flame-wall projectile in flight.
- The incendiary grenade starts with a small light when its lingering fire activates. Its radius grows to the configured reach over three seconds and the light follows the flame actor's lifetime.
- The mod uses movable, shadowless point lights within 26 meters of the view. The mission checks ground fires and burning enemies every 125 ms and samples the CRSPR path 15 times per second while firing. Enemy and ground lights fade in over 120 ms and fade out when their sources expire. CRSPR lights are spaced two meters apart and fade in and out over about 133 ms each way.

## Build and install

Enable [Mod Hub](https://mod.io/g/drg/m/mod-hub) in DRG. For a local installation, place `FlameLight.pak` in `FSD/Mods/FlameLight/FlameLight.pak` under the game installation and restart the game. Press **H** with the default Mod Hub keybind and open **Burning, Fire and Flame Lights → Lighting**.

### Source checkout

The ten authoring Blueprints are in [Content/FlameLight](Content/FlameLight). The Python authoring and test tools are in [Tools](Tools). The Linux build scripts expect the [DRG Community Modkit](https://github.com/DRG-Modding/Community-Modkit) at `.toolchain/Community-Modkit-main`, the matching Win64 modkit editor at `.toolchain/drg-engine`, and Steam's Proton Experimental. Configure the modkit to read your local game installation and supply the Mod Hub authoring interfaces.

Import the tracked assets into a fresh modkit project before building.

```sh
mkdir -p .toolchain/Community-Modkit-main/Content/FlameLight
cp Content/FlameLight/*.uasset .toolchain/Community-Modkit-main/Content/FlameLight/
bash Tools/build_flame_light.sh
```

The build script cooks the ten mod assets, validates the PAK with UnrealPak, and prints its path. After editing Blueprints in the modkit, copy the changed `.uasset` files back into `Content/FlameLight` to commit them. Use Git for the authoring files and mod.io for distributing the cooked PAK.

In-game testing of the original effects covered burning Glyphids, including Praetorians, and CRSPR Sticky Flame sweeps. The editor tests exercise the compiled lighting logic and Mod Hub settings with controlled actors.

Run `bash Tools/run_editor_python.sh Tools/test_sticky_flame_lighting.py` to verify dense sweeps, isolated patches, and the handoff when a shared light's source extinguishes.

Run `bash Tools/run_editor_python.sh Tools/test_burning_enemy_lighting.py` to verify enemy light attachment, range, expiry, and filtering with simulated health and temperature states.

Run `bash Tools/run_editor_python.sh Tools/test_stream_and_incendiary_lighting.py` to verify steady stream brightness, turns, wall clipping, Hellfire detection, grenade flames, fading, and application of the saved hue.

## C++ editor generator

The optional Windows editor plugin contains the original generation workflow. Use the Blueprint tools and saved modkit project for the current intensity controls and shared Sticky Flame lights.

1. Set up the [DRG Community Modkit](https://github.com/DRG-Modding/Community-Modkit) with its matching Unreal Editor build. The current modkit reads assets from the installed game. On Linux, its setup requires building the matching engine tag from source after linking Epic Games and GitHub. [Epic account linking instructions](https://www.unrealengine.com/en-US/ue-on-github)
2. Copy `Plugins/FlameLightEditor` into the project's `Plugins` folder. Build/open the editor project and enable **Flame Light Blueprint Generator**. Building this C++ editor plugin against the Win64 modkit requires the Windows C++ build toolchain described in the modkit's prerequisites.
3. Run `FlameLight.Generate` in the editor's Output Log command box. It creates `InitCave`, `BP_BurningEnemyLight`, `BP_StickyFlameLight`, `BP_FlameLightSettingFlag`, and `WBP_FlameLightSettings` under `Content/FlameLight`. The console reports missing classes, pins, and compile errors. The command refuses to overwrite existing generated assets.

The C++ plugin runs in the editor. Its output uses stock Unreal nodes and references the game's FSD classes. [DRG Blueprint loading and packaging guide](https://drg-modding.github.io/docs/guides/blueprint-modding-guide.html)

## Mod Hub page

`InitSpacerig` and `InitCave` spawn the actor that implements `IHubMod`. It creates the Lighting page on first request and returns the same page on subsequent requests. The page implements `IHubPageWidget`. Each checkbox updates its own SaveGame slot and refreshes the current mission's lighting settings. Each slider saves to its own slot after a short pause in adjustments. The mission loads the saved values at startup, and the next scan applies brightness, radius, and hue changes to existing lights.

The local modkit contains three Mod Hub interfaces recovered from the [archived Season 4 modkit](https://drive.google.com/file/d/1fHSIPI14A9GJhrFsSjlh8e2t06AECYAO/view?usp=sharing). The runtime mod provides the interfaces when the game loads the PAK. [Mod Hub Blueprint authoring walkthrough](https://modgo.org/dib-rag-gaelreogtig-modeu-gaebal-part-2-peurojegteu-mic-hwangyeong-seoljeong/)

## Package and verify

Cook for WindowsNoEditor and pack the cooked `FSD/Content/FlameLight` files, including package sidecars. Use the mod project's cook/pack tooling, with a whitelist restricted to that folder. Keep the PAK/mod name and Blueprint folder name as `FlameLight`. Test using the game's mod integration with Mod Hub enabled. [DRG Blueprint packaging guide](https://drg-modding.github.io/docs/guides/blueprint-modding-guide.html)

- Shoot a dark floor and wall with the CRSPR. Check for terrain lighting along the trail, including the leading edge of a continuous sweep, and verify it disappears after the flames expire. Repeat with Sticky Fuel.
- Ignite a live Glyphid and follow it as it moves. Check that its surroundings light up and that the light clears when it dies, cools or undergoes temperature shock. Repeat with another ignition source.
- With the flashlight off, fire into a dark cave and turn quickly while holding the trigger. Check that light continues down the old path as new flame travels in the new direction. Repeat into a nearby wall. Test a Hellfire shot separately.
- Throw a Gunner incendiary grenade and watch the fire illuminate the surrounding terrain until it burns out.
- In Mod Hub, change the hue and switch each effect off and on independently, then change maps and restart to check persistence.
- Repeat as a joining client with another Driller wielding the CRSPR. Check that remote sticky patches and ignited enemies light up locally.
