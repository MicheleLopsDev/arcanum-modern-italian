# Arcanum Renaissance

**English** · [Français](docs/README.fr.md) · [Español](docs/README.es.md) · [Русский](docs/README.ru.md) · [Українська](docs/README.uk.md)

This English README is the full reference. The other guides cover installation,
controls and settings specific to each language.

An unofficial interface and gameplay mod for **Arcanum: Of Steamworks and
Magick Obscura**, based on
[Arcanum Community Edition](https://github.com/alexbatalov/arcanum-ce).

[Discord](https://discord.gg/QNAjr6fHVf)

## Windows Quick start

Download the [installer](https://github.com/adraenor/arcanum-modern/releases/latest/download/ArcanumModern-windows-x64-setup.exe), select your Arcanum folder, and launch the game from the "Arcanum Renaissance" desktop shortcut. Check the Installation guide for more details and operating systems. Windows SmartScreen may warn that Arcanum Renaissance is from an unknown publisher because its executables are not yet digitally signed

## Features

- Switch between real-time and turn-based combat mid-fight. Control companions
  directly, preview actions, see HP changes above characters and review the combat log.
- Native gamepad support for movement, combat and menu navigation, with radial shortcuts and vibration feedback.
- New **Expert AI** for allies and enemies: plan sequences of moves, attacks and spells.
- Redesigned HUD, character sheet, inventory, trading, dialogue, journal, maps,
  spell and skill panels, save/load menus, and display options.
- Custom portraits imported during character creation or from your
  hero’s in-game character sheet, with cropping, zoom, and automatic conversion
- Custom backgrounds in character creation
- Interactive voiced tutorial on a dedicated island
- Zoom the world, pan with the keyboard, or use Follow Camera to move your character with WASD.
  Remap your keys and play in windowed, desktop fullscreen, or exclusive fullscreen mode.
- Inventory search, categories, equipment comparison, item details, stack
  transfers, and two banks of ten personal quick slots per controlled character.
- Integrated **AID descriptions in English, French and Spanish** for the Arcanum
  campaign: item effects, strength requirements, quest and crafting tags,
  offerings, and gifts.
- Independent companion positioning, regrouping, and control outside combat.
- Check the journal to see where your companions are waiting.
- Improved trap avoidance for your party.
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

Game text follows the installed edition or the [selected language pack](#optional-language-packs).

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

With the English edition, install **UAP 2.0.2** and **Hotfixes 1.2.0** from the launcher.
In **Game language**, choose a language such as [Français](docs/README.fr.md),
[Español](docs/README.es.md), [Русский](docs/README.ru.md) or [Українська](docs/README.uk.md).
An **Installed** entry switches immediately; **Download** installs and selects
the pack. If a language is missing, choose **Manage languages… → Refresh**.
The launcher sets the encoding automatically. Only the French pack includes campaign voices.

To import a ZIP offline, place it in `modern-ui/language-packs/`, open
**Manage languages…**, find the ZIP with the arrows and choose **Import**, then
select its language. Installed packs work offline. Select **English** or
**Français** marked **Original edition** to play without an overlay. If the
older Spanish overlay is on disk and no managed Spanish pack is installed,
**Spanish (existing installation)** switches back to it without a download.
To uninstall a pack, select it in **Manage languages…** and press **Remove**
twice. The original game and saves stay in place. See the [translator guide](https://github.com/adraenor/arcanum-modern/blob/main/docs/language-packs.md).

### Manually installed translations

These settings apply only to translations installed outside the launcher.
If a patch is incompatible with your translation, choose **Continue without installing**.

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

The Windows setup and all platform ZIPs include the Renaissance launcher.
Desktop shortcuts, the macOS application and the Play scripts open it. It downloads
and installs newer stable releases before starting the game. Release notes are
displayed in a scrollable panel in their published language. The **News** tab
preserves Markdown formatting. Drag a window edge or corner to enlarge the
launcher. The panel shows more lines at the same text size.

By default, the launcher waits for you to press **Play**. Check **Launch the game
automatically** to start after the countdown. The launcher remembers your choice.
Choose **Play without updating** to use the installed version. An unavailable connection does not prevent playing. Updates preserve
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

When HD maps are missing, Renaissance asks whether to generate them from your
game files. Allow about **8 GB** for Arcanum and Vormantown, plus temporary
working space. Choose **Play now** to use the original maps or **Skip and don’t
ask again** to hide the prompt.

Start or resume generation from **Options → Graphics → HD maps**. Completed
tiles are reused. If preparation fails, check `modern-ui/.map-work/generation.log`
in the game folder.

### Unofficial Arcanum Patch (UAP)

- **French:** recognized original installations receive an optional launcher
  prompt to install **UAP 2.0.2 Base + Race Mod with hotfixes 1.2.0**. It downloads the patch,
  prepares French text and backs up saves before activation. Existing campaigns
  may be incompatible. See [installation and restoration](docs/uap-fr.md).
- **English:** eligible original installations receive the same optional offer
  for **UAP 2.0.2 Base + Race Mod with hotfixes 1.2.0**, using the original English text. An existing
  UAP installation is detected and kept. Manual installation remains available
  for additional components. See [installation and restoration](docs/uap.md).
- On French-language systems, the launcher offers the [French pack](https://github.com/adraenor/arcanum-renaissance-french-pack)
  automatically for the English edition. The original French edition needs no pack.
- Recognized existing UAP 2.0.2 installations receive a separate optional offer
  for [Dergash’s UAP hotfixes](https://github.com/Dergash/arcanum-uap-hotfixes),
  with original English text or a French adaptation. Conflicting game data is
  kept unchanged; saves are backed up before activation.

## Controls

Choose an AZERTY or QWERTY preset or customize controls in **Options → Key bindings**.

| Action | Default |
| --- | --- |
| Inventory / journal / character sheet | I / L / C |
| Map | G |
| Spells / skills / schematics | M / K / T |
| Rest | H |
| Stealth / pickpocket | Shift + H / P |
| Ready / unready weapons | R |
| Last active shortcut | Shift + A |
| Aim for head / arms / legs | Hold `,` / `.` / `/` (`;` / `:` / `!` on AZERTY) while attacking |
| Switch between real-time and turn-based combat | Space |
| End turn | E |
| Move (follow camera) or pan (free camera) | WASD or ZQSD on AZERTY. Arrow keys also pan. |
| Hide or restore the HUD in either camera mode | U |
| Zoom the world or a map | Mouse wheel |
| Use a quick slot | 1–0 |
| Assign a quick slot | Hover over an item, spell or skill and press 1–0, or drag it to the bar |
| Second quick-slot bar | Hold Shift while using or assigning a slot |
| Sort inventory / transfer a stack | Middle-click / Shift-click |
| Interact with scenery / attack it | Left-click / Alt + left-click |
| Close panel | Escape or Space |
| Open pause menu | Escape |

**Inventory.** Switching weapons keeps their shortcuts in place. Potion and scroll
shortcuts reactivate when you restock. **Transfer all** moves bag contents to
or from a companion or container, leaving equipped and immovable items in place.
When trading, select **Sellable** to see which items the merchant accepts.
Items marked **!** cost more gold than the merchant has.

**Companions.** Click a portrait to control a companion during exploration
and real-time combat. A grouped companion leads the party, including your
hero, while selected. Outside combat, click `=` to detach or `/` to regroup
without changing selection. To return to your hero, click their portrait at
the top left or click the selected companion again. Outside combat, you can
also right-click the ground. Right-click a familiar’s portrait to give orders
or dismiss it permanently.

**Combat** starts in turn-based mode. Use the initiative bar to switch between
allies with consecutive turns and action points left. **End turn** affects only the
selected character. Choose **Auto allies** or **Manual allies** beside the combat
log. In real time, the other companions act on their own. Press **Space** to
switch modes. Returning to turn-based combat resumes the round with the same
initiative order and remaining action points. You control the selected companion
when their turn comes, even with **Auto allies** on. Your save remembers both settings.

**Expert AI** is optional in single-player combat. It plans action sequences in
turn-based mode and reassesses threats between actions in real time. The first launch
offers to enable it for both sides. Press Escape to decide next time. In the
gameplay options, change **Enemy AI** and **Ally AI** independently without
changing game difficulty. Automatic companions can switch weapons and spend
their own supplies, including rare consumables. Recognized quest items and
scripted items are excluded from automatic consumption. Use manual control
to save a particular item for later.

**Maps and journal.** Drag to pan. Use **Note** to mark a spot by clicking or
entering coordinates. In the journal, star a quest to mark it as a favorite
or pin it to track it. The [Companions chapter](docs/companion-journal.md)
shows each companion’s status and last known location.

### Controllers and Steam Deck

**Confirm / Back** defaults to **Auto**, which detects the controller layout.
To swap buttons or adjust vibration, stick dead zone and pointer speed, open
page 2 of **Options → Key bindings → Gamepad**. Prompts and the tutorial
follow your button layout.

During exploration, a gold outline marks the object you can interact with.
In combat, a red outline marks your selected target.

| Xbox / PlayStation | Action |
| --- | --- |
| Left stick | Tilt to walk, push fully to run, or navigate panels |
| D-pad | Navigate panels or open the journal (↑), character sheet (←), map (→) or inventory (↓) |
| Right stick | Point at objects, targets or map locations |
| A / Cross | Confirm or interact with the object ahead or under the pointer |
| B / Circle | Cancel or go back |
| X / Square | Open inventory or assign a quick slot in the inventory, spells or skills panel |
| Y / Triangle | Ready weapons, equip or remove gear, use or transfer an item, or open orders from a companion’s portrait |
| Hold LB / L1 | Open quick slots. Hold LT / L2 for the second bar. |
| Hold RB / R1 | Open the menu wheel |
| Left stick click (L3) | Switch party members during exploration, take all loot from a container or corpse, or end your turn in combat |
| Right stick click (R3) | Cycle visible targets |
| LT / RT (L2 / R2) | Zoom the world or map. In inventory, cycle item categories. |
| LB / RB (L1 / R1) in inventory | Switch party members outside combat. Scroll when looting or trading. |
| LT / L2 on the character sheet | Hold and press up to add a point or down to remove one. Release the direction between adjustments. |
| LB / RB (L1 / R1) in other panels | Cycle menu choices, tabs, journal chapters, character sheet sections or schematic disciplines. Turn pages in key bindings. |
| Start / Options | Pause menu |
| Back / View | Open the journal or skip an optional gamepad tutorial lesson |

When an NPC opens your inventory for identification or repair, highlight an item
to see the price. Press **Confirm** on the item to pay for the service.

Use either stick to select a wheel option, then release the shoulder button to confirm.
On Steam Deck, choose a **Gamepad** layout in Steam Input and press **Steam + X**
to open the on-screen keyboard.

## Preferences and saves

The game remembers **Compare equipment** in the inventory, **Show notes** on
the map and the journal’s **Favorites** filter across characters and restarts.
Your notes and favorite entries stay separate for each character. Opening a
tracked quest temporarily shows all quests until you reopen the journal.

In **Options → Graphics**, set **Camera mode** to **Follow Camera** to keep
your character centered or **Free** to pan manually. In turn-based combat,
the camera follows the active character.

Set **Replacement media** to **Originals only** to use the game's original
portraits, inventory icons and cinematics. **When available** uses installed
replacements by default.

**Text size** adjusts the HUD, dialogues, descriptions and journal.
**Button text** scales labels separately. Both range from 75% to 150%
(default 100%). The journal’s **A− / A+** controls adjust reading size only.
Long labels wrap or show their full text on hover. The original interface (F9)
keeps its native fonts.

In **Options → Game**, choose the progression rules for single-player games.
Changes from the main menu set defaults for new games. Changes during play
are stored with your next save. Older saves start uncapped at 100% XP gain.

- **Level cap** defaults to **50**. Choose **100** or **Uncapped** to keep
  leveling. Characters at or above the cap keep their levels and points but
  earn no further XP until the cap is raised above their level.
- **XP gain** can be **25%, 50%, 75% or 100%** (default). The game applies
  the rate to combat and quest rewards after difficulty and background
  modifiers. Fractional points carry over to the next reward.

| Path relative to the game folder | Contents |
| --- | --- |
| `modern-ui/settings.ini` | Interface and gameplay preferences |
| `modern-ui/graphics.ini` | Display mode and resolution |
| `modern-ui/media.ini` | Replacement media preference |
| `modern-ui/keys.ini` | Keyboard and inventory sorting bindings |
| `modern-ui/gamepad.ini` | Controller settings |
| `modern-ui/notebook-*.txt` | Favorites, tracked quests and map notes per character |
| `arcanum.cfg` | Engine and game settings |
| `modern-ui/save-directory.txt` | Selected save directory |
| `modules/<module>/Save/` | Default save directory for each campaign |

You can edit the suggested area name and timestamp when creating a save.
In **Options → Game → Save directory**, choose where Renaissance stores manual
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
- [Russian pack](https://github.com/ginkokun/arcanum-renaissance-russian-pack) by ginkokun,
  based on Grand Fix by Double G (Gentle_Giant) and eml78, with Thorn’s Mini Fix.
- [Ukrainian pack](https://github.com/ginkokun/arcanum-renaissance-ukrainian-pack) by ginkokun,
  based on [Arcanum UA](https://github.com/lu4nik/arcanum-ua) by Artem Sylchuk (lu4nik), CC BY-NC-SA 4.0.
- [Italian pack](https://github.com/MicheleLopsDev/arcanum-renaissance-italian-pack) by Tommaso (Sololuminoso),
  based on his [arcanum-traduzione](https://github.com/Sololuminoso/arcanum-traduzione) project.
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
