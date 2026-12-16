# Arcanum Renaissance

[Interface Design Reference · Illustrated PDF](../output/pdf/Arcanum-Renaissance-Interface-Design-Reference.pdf)

Think of an Arcanum menu as an object on a desk. Wood carries the lettering, metal holds the parts together, and light draws the eye to the next action. Review each design in the full scene, then check it at the smallest supported size.

## Materials and lighting

The lamp on the left casts a warm glow across the desk. On the right, the globe reflects blue light. Pick up the warmth along the frame’s edges and leave the reading surface in shadow.

### Walnut | Surface

Draw irregular, low-contrast grain. Darken the wood where it meets the metal. Check the grain under each line of text. A strong horizontal streak can look like an underline or obscure the bottom of a letter.

### Brass | Structure

Bevel the edges. Light each screw from the upper left and give it a short shadow underneath. Keep the brightest highlight on a narrow edge. A broad patch of polished gold competes with the lettering.

### Steel and glass | Accents

Set a dark steel groove between two brass strips. Place a domed gem on the central axis or at either end of a control. A small highlight and a dark rim give the glass depth.

## Color and contrast

The engine uses the following sRGB values. Wood and metal vary with the lighting. Choose text colors by the role of the label and the surface beneath it.

### Palette

| Hex | Color | Use |
| --- | --- | --- |
| #D2B269 | Antique gold | Headings and standard labels on dark surfaces. |
| #F5E0B8 | Ivory | The question in a confirmation dialog. |
| #EED19A | Sand | Text on an idle wooden button. |
| #A3916F | Muted bronze | Secondary information and quiet visual cues. |
| #2F2319 | Ink | Body text on Log Book pages. |
| #F03728 | Vermilion | Active controls in selected menus. |
| #B4281D | Deep red | Active outlines in classic menus. |
| #681812 | Mahogany | Selection overlay with an alpha of 170 out of 255. |

### Contrast check

View the screen in grayscale. The shape, background brightness, or pointer should still identify the selection. If the lettering disappears, try darkening the surface beneath it first.

## HUD layout

Leave the center of the screen open for the game world. The top bar holds the menus. Party portraits sit along the left edge, and the bottom bar groups the controls used during play.

### Logical units

Divide the screen height in pixels by 900 and use at least 0.5 as the scale factor. Divide both pixel dimensions by that factor. At 1600 × 900, one unit equals one pixel. At 800 × 600, the canvas measures 1200 × 900 units.

### Anchors

The top bar is 930 units wide. Center the bottom bar 10 units above the lower edge. Its width is capped at 980 units, with at least 8 units of clearance on each side.

### Live content

The artwork provides the sockets. The engine draws the liquid levels, portraits, numbers, and actions. Changing the text size must leave all ten quick slots aligned with their click targets.

## Typography and reading

The game uses Noto Serif Regular from Book.ttf for interface text. The figures below are the logical font sizes the engine requests at 100% scale.

### Type hierarchy

| Size | Role | Use |
| --- | --- | --- |
| 42 | Menu title | Fit the title between the ornaments. |
| 30 | Panel heading | Identify the screen in one short line. |
| 24 | Question or selection | Call attention to the decision at hand. |
| 20 | Body text and controls | Log Book entries, help text, and button labels. |

### Independent scales

Reading text and button labels scale independently from 75% to 150% in 25-point steps. At 100%, Log Book lines are 27 units apart. Recalculate how many lines fit whenever the scale changes.

### Localization

Use the installed game’s MES strings where available. Convert text for display at the rendering boundary. Wrap at word breaks, then at whole characters if needed. Provide a way to read a list entry in full when its label is shortened.

## Confirmation dialogs

The title, question, and two actions form a vertical reading order. The rosette marks the center. The fine brass rules stop short of the title, and the screws sit in the corners.

### Frame

The panel measures 736 × 360 units including the shadow. Its source region is 1472 × 720 pixels. Align the crest, ornaments, and question on the same axis. Inset the message by 86 units on each side.

### Message

At 100%, the question uses a size of 24 and a line spacing of 32 units. If the text exceeds 48 units in height, split the extra height between the straight sections of the rails. Keep the medallions round.

### Actions

Each button measures 256 × 64 units. Leave 24 units between them. Place the affirmative action on the left and Cancel on the right. The entire rectangle, including both ends, accepts input.

## Control states

Players need to distinguish the control they are pointing at, the one they are pressing, and an alert from the game. With a controller, show the new focus as soon as it moves.

### Idle

Each confirmation button has a walnut face, two slotted screws, and sand-colored text. When the mouse is outside the dialog, both choices carry equal visual weight.

### Hover and focus

The face turns red, rubies replace the screws, and the lettering brightens. Controller focus uses the same treatment. Keep the beveled edge clear of any extra rectangular outline.

### Press and release

Darken the face and lower the label by 2 units while the mouse button is down. Keep the hit area fixed. Releasing outside it cancels the click. Disabled controls stay visually inactive.

### Game alerts

The Character Editor icon mirrors the top bar’s alert for unspent points. It returns to gold when the game clears the alert. The highlighted sector and pointer independently show the direction selected on the wheel.

## Icon directory

Start with a silhouette that reads at small sizes, then add bevels and recesses. Keep the visual cues from the top and bottom bars. The menu wheel starts at twelve o’clock and runs clockwise.

### Nine directions

| Menu | Recognition cues |
| --- | --- |
| Character Editor | A lightning bolt through a gear. Keep the zigzag distinct. |
| Log Book | An open book at an angle. Extend the ribbon past the pages. |
| Maps | An unfurled scroll for the local map and a blue globe for the world. |
| Inventory | An upright pack with a flap, top handle, and front buckle. |
| Skills | A horizontal key. Keep the bow open and the teeth pointing down. |
| Spells | Two opposing blue curls. Preserve the open space between them. |
| Schematics | A copper gear with a clear, circular opening in the center. |
| Sleep | An hourglass with two crossbars and a narrow waist. |
| Fate Points | A radiant eye. Separate the pupil from the outer contour. |

## Controller wheels

The menu and quick slot wheels share a dial. Keep each choice in the same direction every time the wheel opens so players can select it from memory.

### Geometry

The dial measures 768 units across. The nine menu sectors each span 40°. The ten quick slots each span 36°. Place their centers 244 units from the hub. Align the pointer with the middle of the selected sector.

### Reading order

The Character Editor sits at the top. The hub repeats the selected name and tells the player how to confirm. If space is tight, shorten the outer label and use the hub for the longer name.

### Interaction

Hold RB or R1 for menus, or LB or L1 for quick slots. Move the stick to select a sector and release the shoulder button to confirm. Hold LT for the alternate bar. Test cancellation and the stick’s return to center.

## Panels and lists

On a dense screen, the heading tells players where they are. Columns separate tasks. Keep the bottom row of actions stable as the contents change.

### Inventory

Place equipment around the character, items in the grid, and properties in the reading pane. When the filter changes, keep the headings and quick slots in place.

### Map

Give the map the largest uninterrupted area. Group view and zoom controls at the top and route actions at the bottom. Check markers against stone, grass, and dark interiors.

### Pagination

Keep arrows and the page counter together. Dim the unavailable direction on the first and last pages. Each settings row takes one controller navigation step, even when it contains two arrows.

## Asset production

Separate the artwork from the information that changes during play. Paint sockets, bevels, and shadows into the background. Let the engine draw names, numbers, messages, and game states.

### Files

| File | Pixels | Contents |
| --- | --- | --- |
| confirmation.png | 1472 × 864 | Frame at the top and two button faces below. |
| gamepad-wheel.png | 1536 × 2048 | Dial, sectors, dividers, and raised icons. |
| top-bar.png | 1370 × 92 | Sockets for menu buttons and the clock. |
| bottom-bar.png | 2171 × 436 | The assembled bar is 2080 pixels wide. |
| hud-atlas.png | 1536 × 1024 | Panel and control components. |
| play-panel.png | 1536 × 1024 | Frame for in-game windows. |

### Slicing and rotation

For a resizable frame, fix the corners and stretch the straight edges. For a wheel, rotate the sector around the hub. At fractional scales, check every seam against a light background.

### Integration

Place artwork in game/modern-ui/. Check loading, fallback rendering, and texture cleanup. Include the asset in the package manifest and the launcher’s list of allowed paths.

## Design review checklist

Inspect the full screen, then examine details at their intended size. Record the resolution, language, text scales, and input device for each test.

### Scale and text

- [ ] Review the frame at 800 × 600, 1280 × 800, and 2560 × 1440.
- [ ] Test both text settings at 75%, 100%, and 150%, then mix the sizes.
- [ ] Check accents, long names, a multiline question, and the last button.

### Input

- [ ] Hover, hold, and release on the target. Repeat and release outside it.
- [ ] Navigate both ways with a controller and back out without triggering an action.
- [ ] Compare an active alert with its cleared state. Check both in grayscale.

### Full screen

- [ ] Check corners, wood seams, numbers, and text near the frame edges.
- [ ] Visit the first and last pages. Inspect the counter and footer actions.
- [ ] Test confirmations on an isolated copy. Leave the player’s saves untouched.
