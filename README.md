# Arcanum Renaissance

**English** · [Français](docs/README.fr.md) · [Español](docs/README.es.md) · [Русский](docs/README.ru.md) · [Українська](docs/README.uk.md)

This English README is the full reference. The other guides cover installation,
controls and settings specific to each language.

An unofficial interface and gameplay mod for **Arcanum: Of Steamworks and
Magick Obscura**, based on
[Arcanum Community Edition](https://github.com/alexbatalov/arcanum-ce).

## Windows Quick start

Download the [installer](https://github.com/adraenor/arcanum-modern/releases/latest/download/ArcanumModern-windows-x64-setup.exe), select your Arcanum folder, and launch the game from the "Arcanum Renaissance" desktop shortcut. Check the Installation guide for more details and operating systems. Windows SmartScreen may warn that Arcanum Renaissance is from an unknown publisher because its executables are not yet digitally signed

## Features

- Turn-based combat with direct companion control, switching between allies
  with consecutive turns, action previews, a scrollable combat log, and floating HP feedback above actors
- Redesigned HUD, character sheet, inventory, trading, dialogue, journal, maps,
  spell and skill panels, save/load menus, and display options.
- Custom portraits imported during character creation or from your
  hero’s in-game character sheet, with cropping, zoom, and automatic conversion
- Custom backgrounds in character creation
- Interactive voiced tutorial on a dedicated island
- Zoom the world, pan with the keyboard, or use Follow Camera to move your character with WASD.
  Remap your keys and play in windowed, desktop fullscreen, or exclusive fullscreen mode.
- Native gamepad support for movement, combat and menu navigation, with radial shortcuts and vibration feedback.
- Inventory search, categories, equipment comparison, item details, stack
  transfers, and two banks of ten personal quick slots per controlled character.
- Integrated **AID descriptions in English, French and Spanish** for the Arcanum
  campaign: item effects, strength requirements, quest and crafting tags,
  offerings, and gifts.
- Independent companion positioning, regrouping, and control outside combat.
- Find where your companions are awaiting your return in the journal.
- Improved ground traps avoidance for player and companions.
- Select automatic level-up schemes for your character and companions.
  Choose None for a companion to assign their available points yourself.
- Equal combat XP for the hero and living companions at the end of each fight,
  with adjustable XP gain and an optional level cap.
- Three rotating autosaves before and after combat and before eligible area
  transitions
- Journal search, quest filters, favorites, quest tracking, and personal map notes.
- Zoomable local maps with exploration fog, localized labels, and route planning without a waypoint limit.
- Longer-distance pathfinding for zoomed-out movement and local-map routes with fewer automatic waypoints.
- Books, letters, newspapers, inscriptions, telegrams and floating dialogue
  using the installed game's text, plus playback of its original cinematics.
- Optional unlimited companions; disabled by default. Recruitment conditions apply.
- Various bug fixes not covered by UAP.


Game text follows the installed game's language. Additional interface text has
English, French and Spanish support.

### Player housing

Edwin Harrow, in the office inside Tarant Town Hall, sells a furnished woodland house for 10,000
coins. The house is on the main map and supports storage in existing saves.
See [player housing](docs/housing.md) for the catalogue and content authoring.

### WorldED

WorldED is the English-language editor for sectors, buildings, objects, scripts
and dialogues. See [the editor guide](docs/worlded.md),
[Windows and Linux build instructions](docs/worlded-build.md), and
[the house authoring workflow](docs/housing.md#creating-a-house).
[Script Editor Renaissance](docs/script-editor.md) provides standalone script and
dialogue editing on Windows and Linux, with the same structured language and
native instruction editor used by WorldED.

## Installation

You need your own **Arcanum 1.0.7.4** installation. Downloads contain the mod;
original game files are required separately. Close the game before installing
or updating, and use a writable game folder.

Download the package for your platform from
[Releases](https://github.com/adraenor/arcanum-modern/releases/latest).

| Platform | Install and launch |
| --- | --- |
| Windows x64 | Run [the setup](https://github.com/adraenor/arcanum-modern/releases/latest/download/ArcanumModern-windows-x64-setup.exe) and select your Arcanum folder. Launch from the desktop or Start menu shortcut. For the ZIP, extract into the game folder and run **Play Arcanum Renaissance.bat**. |
| macOS Apple Silicon | Requires macOS 11 or later. Extract the arm64 ZIP into the game folder and open **Arcanum Modern.app**. |
| macOS Intel (experimental) | The build targets macOS 13 or later. Extract `ArcanumModern-macos-x86_64-experimental.zip` into a separate copy of the game folder and open **Arcanum Modern.app**. |
| Linux x64 | Extract the ZIP into the game folder and run **Play Arcanum Renaissance.sh**, or enter `./"Play Arcanum Renaissance.sh"` in a terminal there. |

Installation preserves the original executable, saved games and personal settings.
Back up your saves before changing engines or installing game patches.

### Optional language packs

Open **Languages** in the launcher to browse installed and available packs.
**Refresh** checks the maintained catalogue. **Install** or **Update** downloads
the selected release. **Select** activates an installed pack for this game folder.
To import a ZIP offline, place it in `modern-ui/language-packs/`, use the arrows
to find the ZIP and choose **Import**, then select its language. Installed packs
work offline. **Automatic** follows the installed edition, including a previous
Spanish installation. **Disabled** returns to the underlying game. To uninstall
a pack, select it and press **Remove** twice. The original game and saves stay
in place. See the [translator guide](https://github.com/adraenor/arcanum-modern/blob/main/docs/language-packs.md).

### Russian, Ukrainian and other community translations

Install the translation separately. The launcher and Renaissance-specific menus
support English, French and Spanish. If the launcher offers a patch that your
translation does not support, choose **Continue without installing**.

Close the game. Open or create `modern-ui/settings.ini` in the game folder.
Keep a single `GameEncoding` line with no section header. Use plain text
without a byte order mark. For Russian and Ukrainian translations distributed
in Windows-1251, add the following line.

```ini
GameEncoding=windows-1251
```

If the translation's MES and DLG files use UTF-8, use `GameEncoding=utf-8`
instead. For Central European Windows-1250 files use `GameEncoding=windows-1250`.
Restart the game and check a dialogue and character name in the modern UI.
English, French and Spanish installations use Windows-1252 by default. The environment
variable `ARCANUM_GAME_ENCODING` overrides the file for the current launch.
Use the same encoding when reopening saves with non-ASCII names.

### Updates

If a launcher from version 2.3.2 or earlier stays offline, close the game and
follow the [one-time launcher repair instructions](https://github.com/adraenor/arcanum-modern/releases/tag/v2.3.3).
You can keep your existing game installation, saves and settings.

The Windows setup and all three platform ZIPs include the Renaissance launcher.
Desktop shortcuts, the macOS application and the Play scripts open it. It downloads
and installs newer stable releases before starting the game. Release notes are
displayed in a scrollable panel in their published language.

Choose **Play without updating** to use the installed version, or turn off
**Launch the game automatically** to keep reading. The launcher supports English, French and Spanish. An unavailable connection does not prevent playing. Updates preserve
saves, settings, custom portraits and backgrounds; failed installations are rolled
back. Opening the game executable directly also opens the launcher. The game
itself does not check for updates.

### Crash reports on Windows

Unhandled engine crashes create local reports in `ArcanumModern/CrashReports`
inside the game folder. If that location is not writable, reports go to
`%LOCALAPPDATA%/ArcanumRenaissance/CrashReports`. Keep the `.txt`, `.dmp` and
available `.manifest.json` files together when reporting a crash, and include
what you were doing. The minidump records thread stacks, registers and loaded
modules; it may contain fragments of process data. Nothing is uploaded
automatically. Forced termination, power loss and crashes before engine startup
may leave no report.


### Local maps

On first launch, Renaissance prepares detailed local maps from your game files.
Allow about **8 GB** for Arcanum and Vormantown, plus temporary working space.
Choose **Play now** to use the original maps; preparation resumes next launch.
Choose **Skip and don’t ask again** to disable automatic preparation.
Use **Options > Graphics > HD maps > Start generation** to resume manually.
Completed maps are reused.

If preparation fails, check `modern-ui/.map-work/generation.log` in the game
folder. **Play now** remains available.

### Unofficial Arcanum Patch (UAP)

- **French:** recognized original installations receive an optional launcher
  prompt to install **UAP 2.0.2 Base + Race Mod with hotfixes 1.2.0**. It downloads the patch,
  prepares French text and backs up saves before activation. Existing campaigns
  may be incompatible. See [installation and restoration](docs/uap-fr.md).
- **English:** eligible original installations receive the same optional offer
  for **UAP 2.0.2 Base + Race Mod with hotfixes 1.2.0**, using the original English text. An existing
  UAP installation is detected and kept. Manual installation remains available
  for additional components. See [installation and restoration](docs/uap.md).
- **Spanish** requires the English Renaissance UAP 2.0.2 with Hotfixes 1.2.0.
  Open **Languages**, use the arrows to find **Español**, then choose **Install**.
  The launcher verifies the [Spanish release](https://github.com/adraenor/arcanum-renaissance-spanish-pack/releases)
  and selects it for the next launch. Voices keep their original language.
  See [instalación en español](docs/uap-es.md).
- Recognized existing UAP 2.0.2 installations receive a separate optional offer
  for [Dergash’s UAP hotfixes](https://github.com/Dergash/arcanum-uap-hotfixes),
  with original English text or a French adaptation. Conflicting game data is
  kept unchanged; saves are backed up before activation.

## Controls

Change bindings in **Options → Key bindings**. AZERTY and QWERTY presets are
available. Original letter shortcuts are retained except A, S and W, which
share the movement keys: their actions use Shift + A, H and G respectively.
Existing custom bindings are preserved.

| Action | Default |
| --- | --- |
| Inventory / journal / character sheet | I / L / C |
| Map | G |
| Spells / skills / schematics | M / K / T |
| Rest | H |
| Stealth / pickpocket | Shift + H / P |
| Ready / unready weapons | R |
| Last active shortcut | Shift + A |
| Called shot: head / arms / legs (hold while attacking) | QWERTY key positions `,` / `.` / `/` (`;` / `:` / `!` on AZERTY) |
| Switch between real-time and turn-based combat | Space |
| End turn | E |
| Move character (follow camera) or pan (free camera) | WASD positions, ZQSD on AZERTY. Arrow keys also pan in free mode. |
| Zoom game view, travel map, local map or continent map | Mouse wheel over the world or map |
| Use quick slot | 1–0 |
| Close panel | Escape or Space |
| Open pause menu | Escape |

- **Quick slots:** hover an item, spell or skill and press **1–0**, or drag it
  onto the bar. Assignments are saved separately for each controlled character.
  Switching weapons keeps both shortcuts in place. A gold border marks equipped
  gear. Potions and scrolls show the remaining count for that character. An
  empty shortcut stays dimmed at zero and becomes available again when you
  acquire a matching item. Assign another action to replace it.
- **Inventory:** Shift-click transfers a whole stack. Middle-click runs the same
  arrangement as the sort button. Rebind **Sort inventory** to a keyboard key,
  middle click or Mouse 4/5 in **Options → Key bindings**; Backspace clears it.
  **Transfer all** moves bag contents to or from a companion or container,
  leaving equipped or immovable items.
- **Companions:** outside combat, click a portrait to select and detach a
  companion. Use the portrait's **`=` / `/`** control to toggle grouping.
  Click the portrait again, **Player**, or right-click the world to return to
  your main character. Right-click a familiar’s portrait to have it wait, follow again,
  or dismiss it permanently. Dismissal frees the slot for a new familiar.
- **Combat** starts in turn-based mode by default. Press **Space** or click
  **Real Time** to control your character while companions fight on their own.
  Press **Space** again or click **Turn Based** to stop the action and rebuild
  the turn order. The selected mode carries over to the next fight and is saved
  with your game.
- In **turn-based combat**, select an available ally in the initiative bar to act. Allies
  with consecutive turns can switch while they have action points. **End turn**
  finishes the selected character; enemies act after the group finishes.
  Left-click doors, containers and scenery to interact with them, including during combat.
  Hold **Alt** while clicking to attack them.
  Use **Auto allies / Manual allies** beside the combat log to let companions act automatically
  or take manual control again. Your character remains under manual control.
  Changes wait for the current companion action to finish and preserve remaining
  action points. The choice carries over to subsequent combats and is preserved
  in saves, including saves made outside combat.
- **Second hotbar:** hold **Shift** to display the second bank; release it to return
  to the first. **Shift + 1–0** activates its slots. Hold Shift when assigning
  items, spells or skills by number or drag-and-drop. Both banks are saved.
- **Maps and journal:** drag the map to pan. On travel and continent maps, the
  mouse wheel zooms in and out continuously, down to the full map. Travel
  destinations and route points follow the zoomed view.
  The map footer shows your current position and the coordinates under the
  cursor. Open **Note → By click** to place a personal note, or **Note → By coordinates**
  to enter its west and south coordinates on the displayed map.
  Set a route and use the travel
  button to follow it; the cancel control clears it. In the journal, the star
  marks favorites and the pin tracks a quest.
  The **Companions** chapter lists companions' last known locations and whether
  they are following, waiting, or have left. Existing saves can recover waiting
  companions when their link to your character is still recorded. See the
  [companion journal guide](docs/companion-journal.md) for its limits.

### Controllers and Steam Deck

SDL-compatible gamepads work directly with the native interface. Connect one
before or during play. **Options → Key bindings → Gamepad** lists the controls
and provides vibration, stick dead zone and pointer speed settings. Button prompts
follow the connected controller's face-button labels.

| Control | Action |
| --- | --- |
| Left stick | Move outside turn-based combat; navigate controls in panels |
| D-pad | Navigate panels; in play: up journal, left character, right map, down inventory |
| Right stick | Point in the world or on maps; choose a slot while the radial menu is open |
| South face button (A / Cross) | Activate the focused control; interact with an object ahead or at the pointer |
| East face button (B / Circle) | Cancel or go back |
| West face button (X / Square) | Open inventory |
| North face button (Y / Triangle) | Ready weapons; use or transfer the focused inventory item |
| Hold LB / L1 | Show the ten quick slots; choose with either stick and release to activate |
| LT / L2 while holding LB / L1 | Show the second (Alt) quick-slot bar; release LT to return to the first |
| Hold RB / R1 | Open the menu wheel; choose with either stick and release to open |
| Right stick click | Cycle visible targets |
| LB / RB in panels | Previous / next page where supported |
| Left stick click | End the current combat turn |
| Start / Options; Back / View | Pause menu; journal |

Tilt the left stick slightly to walk or fully to run. Use the right stick to activate the cursor (for combat targets and action-point previews); moving the left stick returns to direct character control.
Press A to interact with objects or NPCs in front of you. Point at a companion’s portrait with the right stick and press Y to open their orders. Hold RB to open the quick-access wheel (Character, Journal, Map, Inventory, Skills, Spells, Schematics, Rest, Fate Points).

Choose **Keyboard / mouse** or **Gamepad** when starting or replaying the
island tutorial. The lessons keep your selection even if you use a trackpad.
In the gamepad tutorial, **Back / View** skips an optional lesson. Press
**D-pad up** to open the journal. Search and map notes accept text from
the on-screen keyboard. On Steam Deck, press **Steam + X** to open it.

On Steam Deck, use a Steam Input **Gamepad** layout so the game receives controller
events. Keyboard/mouse layouts continue to use the keyboard controls instead.
The trackpad, mouse and keyboard remain available; use the on-screen keyboard
for names and search text. Controller settings are stored in `modern-ui/gamepad.ini`.

## Preferences and saves

Paths are relative to the game folder.

In **Options → Graphics**, set **Camera** to **Follow Camera** to keep your character centered as you move with the keyboard. Select **Free** to pan manually. During turn-based combat, the tactical camera follows the active turn.

In **Options → Graphics**, **Text size** adjusts the HUD, dialogues, descriptions
and journal. **Button text** scales button labels independently. Both settings
range from 75% to 150% and default to 100%. The journal’s **A− / A+** controls
change only the reading size. Long labels wrap or show their full text on hover.
F9’s original interface keeps its native fonts.

In **Options → Game**, choose the progression rules for single-player games.
Changes from the main menu set defaults for new games. Changes during play
are stored with your next save. Older saves start uncapped at 100% XP gain.

- **Level cap** defaults to **50**. Choose **100** or **Uncapped** to keep
  leveling. Characters at or above the cap keep their levels and points but
  earn no further XP until the cap is raised above their level.
- **XP gain** can be **25%, 50%, 75% or 100%** (default). The game applies
  the rate to combat and quest rewards after difficulty and background
  modifiers. Fractional points carry over to the next reward.

| Path | Contents |
| --- | --- |
| `modern-ui/settings.ini` | Interface and gameplay preferences |
| `modern-ui/graphics.ini` | Display mode and resolution |
| `modern-ui/keys.ini` | Keyboard and inventory sorting bindings |
| `modern-ui/notebook-*.txt` | Favorites, tracked quests and map notes per character |
| `arcanum.cfg` | Engine and game settings |
| `modern-ui/save-directory.txt` | Selected save directory |
| `modules/<module>/Save/` | Default save directory for each campaign |

In **Options > Game > Save directory**, choose where Renaissance stores manual
saves and autosaves. You can move existing saves or leave them in their current
folder. Each campaign has its own subfolder. Choose **Default location** to
return to the game's save folders. If filenames conflict, the move stops and
the original saves stay available.

Autosaves run when the game permits saving; dialogue, menus and some transitions
can defer or skip them. Notebook files are independent of saves: loading an
older save does not restore older notes. Keep both when moving an installation.

In **Options → Game**, **Companion auto-pickup** controls whether companions
spontaneously collect items and search junk piles. It is enabled by default;
turning it off preserves explicit pickup orders. This option applies in single
player and is saved between sessions.

## Compatibility

- This mod is compatible with original save files. It shouldn't break them if you switch back to the classic game either (except for discrepancies between UAP and non-UAP installs).
- The game uses its original sprites and terrain artwork.
- Do not apply the original High Resolution Patch to the Renaissance executable.
- AID descriptions cover the Arcanum campaign and UAP. Item rebalance mods may
  make their reference statistics inaccurate. Other campaigns use their installed
  descriptions. Quest tags remain after quest completion.
- Intel macOS, mobile platforms, multiplayer and engine patches beyond the
  documented UAP options are not validated.
- F9 switches between the modern and original interfaces outside tactical combat.

## Video

[Watch the presentation video](https://www.youtube.com/watch?v=O50LVRPCGFI). 

## Screenshots

| Tactical combat | Inventory |
| --- | --- |
| [![Companion control and turn order](docs/screenshots/tactical-combat.jpg)](docs/screenshots/tactical-combat.jpg) | [![Inventory search and equipment details](docs/screenshots/inventory.jpg)](docs/screenshots/inventory.jpg) |

| Woodland House — exterior | Woodland House — interior |
| --- | --- |
| [![Woodland House on the main map](docs/screenshots/house-exterior.webp)](docs/screenshots/house-exterior.webp) | [![Furnished Woodland House with storage](docs/screenshots/house-interior.webp)](docs/screenshots/house-interior.webp) |

## Build and contribute

See the [development guide](docs/development.md#build-from-source) for build
requirements, platform commands, packaging and tests, and the
[repository guide](docs/repository.md) for the source layout. On Linux, `./build.sh`
compiles and installs the executable into `game/`. Supply your own game files
to run it.

## Credits and licenses

Arcanum was created by **Troika Games**. Renaissance is unofficial and includes
no original game data in its standard packages.

- **Arcanum Community Edition**, by **Alex Batalov and contributors**.
  Renaissance includes and modifies its engine source, based on
  [revision `a7ff41b300ef712f0e7d088183a3d08957110cdd`](https://github.com/alexbatalov/arcanum-ce/commit/a7ff41b300ef712f0e7d088183a3d08957110cdd).
  See the included [Sustainable Use License](source/LICENSE.md) and
  [engine provenance](source/README.md).
- **Arcanum Improved Descriptions (AID)**, by **SCARaw and contributors**, with
  French and Spanish translations for Renaissance.
  [original mod](https://www.nexusmods.com/arcanumofsteamworksandmagickobscura/mods/13),
  [source](https://github.com/SCARaw/Arcanum-Item-Description-Project),
  [MIT license](resources/aid/LICENSE.txt).
- **Spanish translation** by Clan DLAN, with the V3 adaptation by L@Zar0.
  Renaissance contributors adapted the translation for UAP and Dergash Hotfixes
  and translated the new interface and campaign content. The [Spanish pack
  repository](https://github.com/adraenor/arcanum-renaissance-spanish-pack)
  includes the original notices and source checksums.
- **Noto fonts**: [SIL Open Font License](game/modern-ui/FONT-LICENSE.txt).
- **FFmpeg**: LGPL 2.1 or later. Runtime packages include license notices;
  matching dependency sources and build scripts are distributed as separate
  release assets. See [dependency source packages](docs/development.md).

Packages include license notices for SDL, SDL_mixer, zlib, fpattern, stb and
other bundled dependencies.

## Special thanks

Thanks to [OliverCooperMirror](https://github.com/OliverCooperMirror),
[Seldon24](https://www.reddit.com/user/Seldon24),
[LazarusHimself](https://www.reddit.com/user/LazarusHimself) and [SCARaw](https://www.reddit.com/user/SCARaw/) for helping find bugs
and suggesting new features.

## Contribute a translation

[Create a language pack repository, publish your ZIP and open a pull request to add it to the launcher](https://github.com/adraenor/arcanum-modern/blob/main/docs/language-packs.md).
