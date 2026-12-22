# Renaissance launcher

The launcher is included in the Windows setup and in the Windows x64, Linux x64
and macOS ZIPs. Shortcuts, the macOS application and the Play scripts open
it. Starting the engine directly redirects to the launcher. A launch marker
allows the engine to continue after an update, an explicit skip or an offline
check; it is a routing convention, not authentication.

The window supports English, French and Spanish. Release notes come from the release provider and retain their original language. By default, the launcher waits
for **Play** so you can read the notes. Check **Launch the game automatically**
to start the game after the countdown. The launcher remembers your choice for
this installation. Each metadata check has a six-second timeout. The game has no separate update notification.

The News tab shows the five latest stable releases, grouped by version.
Drag a window edge or corner to enlarge the launcher at its original 45:31
aspect ratio. The panel fits more text across and shows more lines without
enlarging the font.
Scroll with the wheel, arrow keys, Page Up, Page Down or the scrollbar.
The launcher formats Markdown headings, lists, emphasis, strikethrough and code.
Links show their destination as text. No external images or HTML are loaded.
The notes remain available offline after loading once. Use the link below the notes to open the release history.

## UAP and Hotfix preparation

Before starting the game, the launcher checks for an optional UAP 2.0.2 Base +
Race Mod installation or UAP Hotfixes 1.2.0. Offers require an explicit choice;
automatic game startup pauses while an offer is shown. Skipping a Renaissance
update does not skip this check. Closing an unanswered offer does not remember
a refusal. A failed preparation leaves manual game startup available.

The bundled UAP helper detects the game edition, preserves existing choices,
verifies downloads, backs up saves and activates completed overlays. With eligible English game files,
selecting ES also offers the [Spanish text pack](uap-es.md). The launcher
selects Spanish by default for all Spanish system language variants. Changing
the launcher language leaves existing game files intact. macOS automatic preparation requires
version 13 or later, as do the bundled extraction tools.

The initial check is logged in `modern-ui/uap-probe.log`; installation progress
and logs remain under `modern-ui/uap-en`, `modern-ui/uap-fr`, `modern-ui/uap-es` or
`modern-ui/uap-hotfix/en` and `fr`. Preparation is completed before the engine
starts and loads these overlays. HD map preparation remains in the game.

## Update boundaries

At startup, the launcher reads [the project configuration](https://cdn.arcanum-renaissance.org/launcher.json)
over HTTPS. Only newer stable releases from the configured source are eligible.
An unavailable or invalid configuration leaves the launcher offline. Cached news
and local preferences cannot redirect updates. The
launcher reads `renaissance-update.json` to find the ZIP for its operating system
and processor. It checks the index and ZIP against `SHA256SUMS.txt`, then
checks the archive size and the hash of `ArcanumModern/manifest.json` against
the index. The manifest identifies the target, version and exact files to
install, including the SHA-256 digest of each file.
Extraction rejects traversal, duplicate paths, links, oversized payloads and
paths outside the distributed mod resources. All downloads use HTTPS. Redirects stay on the same origin except for
GitHub downloads redirected to its approved asset hosts.

After a successful update, the launcher restarts automatically and resumes
game preparation without repeating the game update check. Turning off automatic
game startup keeps the new launcher open until you choose **Play**.

After checking or updating the game, the launcher checks the catalogue for a
newer compatible version of your selected language pack. It verifies and
installs the update before starting the game. If the download or verification
fails, the installed files remain available. **Play without updating** skips
the automatic check. Disabled packs and local translations outside the
catalogue are left alone.

Game archives, saves, preferences, generated maps, UAP installation state and
custom portraits/backgrounds are outside the update paths. Existing files that
were never owned by the installed manifest are left in place. If one occupies
a required path, the launcher accepts it only when its checksum matches the
incoming file. A mismatch stops the update before installation. An obsolete
distributed file is removed only if it still matches its previous package hash.

A journal and complete file backups support rollback and recovery after an
interrupted installation. Executables remain present until their replacements
are ready. Windows runs a private cached copy of the launcher so it can replace
the installed launcher. It also runs the SDL renderer from a temporary
directory so the updater can replace both executables while the window is open.
Unix replacements preserve executable permissions.
Installation is not cancellable during replacement; downloading can be skipped.
A recovery failure stops game startup instead of opening an inconsistent install.

The launcher stores its language and automatic-start preference in
`modern-ui/launcher.json`, cached release text in
`ArcanumModern/launcher-release.json` and `ArcanumModern/launcher-history.json`, and diagnostics in
`ArcanumModern/launcher.log`. This log records update restarts and retains
one previous segment of up to 1 MiB. These files are local to the installation.
On all three platforms, renderer startup, stderr and exit timing are recorded in
`ArcanumModern/launcher-ui.log`, with one rotated `.previous.log` segment
(up to 1 MiB each). On Linux, a renderer crash triggers one software/X11 retry
unless `SDL_RENDER_DRIVER` was explicitly selected. Set
`RENAISSANCE_LAUNCHER_SOFTWARE=1` to use software rendering for the launcher
without changing the game renderer.

## Feedback

The Feedbacks tab sends a message of 10–2000 characters to the developer through
an HTTPS relay and Amazon SES. Enter an email address if you would like a reply.
Leave it blank to send only the message and launcher version. No save,
diagnostic log or installation identifier is attached. The launcher
pauses automatic game startup while this tab is open. An unsuccessful send keeps
both fields available for another attempt. Drafts are not saved when the launcher
closes. The Privacy button explains what is sent, and the GitHub button opens
the project repository.

The recipient address and AWS credentials are not distributed in the launcher.
The service configuration lives in `tools/community-service/`; its deployment
and operational limits are described in that directory. No player statistics
are collected by this feature.

## Building and verification

`tools/build-launcher.py --target windows|linux|macos --output PATH` uses Rust 1.85+
and the shared Cargo lockfile. All three desktop packages include the
`renaissance-launcher-ui` CMake target linked with SDL, the launcher background
and the Book font. All platforms package the renderer as
`ArcanumModern/launcher/renaissance-launcher-ui` for compatibility with older
updaters. Windows adds `.exe` to the temporary copy it runs. The Rust launcher handles updates,
preferences and game startup. The SDL child process only handles presentation
and input. Players need no separate SDL installation.

Run `cargo test --locked -p renaissance-launcher` at the repository root. Tests cover verified downloads, corrupt
archives, personal-file preservation, rollback, interrupted recovery and Unix
permissions. Windows tests also exercise real file locks, self-replacement and
game arguments. Set `RENAISSANCE_LAUNCHER_PACKAGE` to a ZIP to verify the complete
distributed payload. Set `RENAISSANCE_LAUNCHER_BINARY` to test a complete
update and restart with the compiled launcher. On Windows this also tests
the bootstrap. Set `RENAISSANCE_ENGINE_BINARY` for the Windows engine redirect
test. These tests use disposable fixtures.

`tests/test_launcher_ui.py PATH_TO_RENDERER` exercises the SDL interface in the supported
languages without a desktop. Release jobs run the launcher tests on their native
platforms, validate archive contents and permissions, and retain the installer
tests for shortcuts and uninstall behavior. macOS packaging signs the launcher,
renderer, engine and application bundle with ad-hoc signatures, then verifies
the bundle before creating the ZIP.

## Moving the update service

Upload [the public configuration](../tools/launcher/launcher.json) to the root of
the R2 bucket serving `cdn.arcanum-renaissance.org` as `launcher.json` (8 KiB maximum).
Keep this URL stable. Protect write access to the bucket and the release host.
The checksums detect damaged or inconsistent files. Anyone who can replace
the configuration or the entire release can distribute executable code.

For a GitHub move, change `repository` to the new HTTPS project URL. The launcher
derives the releases API, download URLs and default catalogue from that URL.
For any other Git host, also specify a public HTTPS directory in `updates`.
This mode uses plain file downloads and works independently of the forge API.

```json
{
  "format": 1,
  "repository": "https://git.example.org/team/project",
  "releases": "https://git.example.org/team/project/tags",
  "updates": "https://files.example.org/stable/",
  "index": "renaissance-update.json",
  "checksums": "SHA256SUMS.txt",
  "catalogue": "https://files.example.org/stable/language-packs-2.json"
}
```

- Publish the stable ZIPs, index and checksums together in that directory.
  The optional `index` and `checksums` fields default to the names above.
  The index can include Markdown in a top-level `notes` string. Compute
  checksums after finalizing the index. Each metadata file is limited to 64 KiB.
- In directory mode, `releases` defaults to the project page and `catalogue`
  to `language-packs-2.json` in the same directory. Separate translation packs
  still use the repositories listed in the catalogue.
- Verify the new downloads before replacing the R2 object. Check the public
  response after publication and purge any stale cached copy. Keep the old
  release available until existing users have received a CDN-aware launcher.

Run `cargo test --locked -p renaissance-launcher live_update_source -- --ignored --nocapture`
to check the public configuration, download the latest runtime for the current
platform and verify its manifest in a temporary directory without installing it.
