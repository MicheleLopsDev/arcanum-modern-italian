# Publish a language pack for Arcanum Renaissance

A language pack lives in its own public GitHub repository. New launchers read the curated [v2 catalogue](../tools/launcher/language-packs-2.json); already shipped v1-only launchers keep reading [the original catalogue](../tools/launcher/language-packs.json). Each entry pins the repository, version, compatible installations and SHA-256 of a ZIP. Translators can ship corrections without rebuilding the game.

The [Spanish repository](https://github.com/adraenor/arcanum-renaissance-spanish-pack) shows a combined pack. The [German sample](../tools/language-packs/sample) translates three labels and contains no game data.

## 1. Create your repository

Install Git, GitHub CLI and Python 3.10 or later. Sign in with `gh auth login`. The examples below use Bash, a checkout named `arcanum-modern` and the example locale `de`. Substitute your GitHub login and locale. Set your Git author email to your GitHub noreply address if you want to keep it private.

From the Renaissance checkout, run

```sh
python3 tools/language-packs/pack.py --export ../english.tsv
mkdir ../arcanum-renaissance-german-pack
cp -R tools/language-packs/sample ../arcanum-renaissance-german-pack/pack
cp tools/language-packs/pack.py ../arcanum-renaissance-german-pack/build.py
cd ../arcanum-renaissance-german-pack
git init -b main
gh repo create YOUR-LOGIN/arcanum-renaissance-german-pack --public --source=. --remote=origin
printf 'dist/\n__pycache__/\n' > .gitignore
printf '* text=auto eol=lf\n*.mes -text\n*.dlg -text\n*.mp3 binary\npack/notices/* -text\n' > .gitattributes
```

Add a README describing the translation, compatible editions, credits, permissions and known gaps. Include the applicable licences. Only distribute files you have permission to publish. Keep commercial archives, original game files, personal data and saves out of the repository.

## 2. Describe the pack

Edit [pack/pack.json](../tools/language-packs/sample/pack.json). Keep the source manifest small. The build tool adds a `files` object with the SHA-256 of each payload file to the manifest inside the ZIP.

| Field | Meaning |
| --- | --- |
| `format` | Use the integer `1`. |
| `locale` | Lowercase language code such as `de` or `pt-br`, at most 15 characters. |
| `name`, `author`, `license` | Display name, translators and terms or paths to the notices. |
| `version` | Pack version, for example `1.0.0`. Use three numeric components. |
| `minimum`, `maximum` | Inclusive range of tested Renaissance versions. The launcher must support pack management. |
| `editions` | Compatible base language codes, `["en"]`, `["fr"]` or both. |
| `uap`, `hotfix` | Required Renaissance overlay versions, or empty strings for no requirement. |
| `modules` | `["Arcanum"]` for campaign files. Use `[]` without campaign resources. |
| `encoding` | Resource encoding, `windows-1252`, `windows-1251` or `utf-8`. Interface text always uses UTF-8. |

## 3. Translate the text

Use any combination of the following files. Remove the sample labels if you only translate game resources.

- **Interface** — `pack/interface.tsv` has one English key, a tab and one translation per line. The launcher and game share these translations. For example, the sample uses the key `Play` for the launcher button. Start with the entries you need from `../english.tsv`. Write UTF-8 without a BOM. Preserve case, spaces, punctuation and the order of placeholders such as `%s`, `%d`, `%%` and `@i43@`. A line beginning with `#` is a comment. Omit untranslated keys so they fall back to the installed language. The limit is 4,096 entries and 1 MiB.
- **Global resources** — `pack/global/mes/` and `pack/global/dlg/` override matching paths after the UAP and hotfix overlays. The tutorial uses `global/tutorial/pack/48874_guide.dlg` and `global/tutorial/pack/journal.mes`. Housing descriptions use `global/house/pack.mes`.
- **Campaign resources** — `pack/module/` mirrors campaign paths such as `module/dlg/48301_estate_agent.dlg`. These files take priority over the Arcanum campaign overlays. They are unmounted when leaving Arcanum, including on a failed mount. Missing files fall through to the underlying resources. A replacement MES or DLG file must contain all necessary entries because files are replaced as a whole.
- **Campaign voices** — the [French pack](https://github.com/adraenor/arcanum-renaissance-french-pack) uses `module/sound/speech/01324/v1_m.mp3` and similar paths. Set `minimum` to at least `2.6.1` and `modules` to `["Arcanum"]`. Use five-digit dialogue folders or `slide`, and filenames like `v1_m.mp3` or `v1_f.mp3`. The slide folder also accepts `10second.mp3` and `deathsound.mp3`.
- **Credits** — place original notices and source checksums in `pack/notices/` as TXT or RTF files.

Allow up to 4,096 resources at 8 MiB each, 64 MiB total for text and metadata, 256 MiB for speech and 320 MiB for the ZIP.

Write translated text in Unicode NFC (precomposed where possible). The builder checks interface values and the text fields of UTF-8 MES/DLG resources. If it reports a location, normalize only that field to NFC and rebuild. The builder does not rewrite files, normalize English keys or DLG controls, or apply this check to legacy-encoded campaign resources.

Keep resource paths lowercase. Preserve dialogue conditions, result scripts, coordinates, numeric IDs and field counts. The engine reads the original stat and spell identifiers from the installed game. Test your resource encoding independently of the UTF-8 catalogue. An explicit `ARCANUM_GAME_ENCODING` overrides the pack's resource encoding.

## 4. Build and test

```sh
python3 build.py
python3 -m zipfile -t dist/arcanum-de-1.0.0.zip
```

The build produces the ZIP and `dist/SHA256SUMS.txt`. Do not add a wrapper directory. To check a candidate with the launcher's own validation code, use Rust 1.85 or newer.

```sh
export RENAISSANCE_PACK_CANDIDATE="$PWD/dist/arcanum-de-1.0.0.zip"
(cd ../arcanum-modern/tools/launcher && cargo test --locked pack_candidate -- --nocapture)
```

Use a disposable game copy. Place the ZIP directly in `modern-ui/language-packs/`. In **Game language → Manage languages…**, use the arrows to find the ZIP, choose **Import**, then select the installed language. For a locale already listed in the catalogue the launcher verifies the published digest. Use the candidate test above for an unpublished update and an isolated checkout with the proposed catalogue entry for playtesting.

Check both fonts at several text sizes, including accents, punctuation, long names, wrapping, scrolling and the footer. Test the tutorial, inventory, dialogue, books, journal, housing and combat. Save and restart offline. Choose the base language marked **Original edition**, reload and check the underlying language. Test Arcanum → Vormantown → Arcanum if your pack contains campaign files.

In **Game language**, choose an **Installed** entry to switch offline or a **Download** entry
to install and activate the pack after verification. A cancelled or failed
selection keeps the previous language. If a previously saved pack is unavailable, the dropdown
shows the actual fallback language without changing the saved choice. **Manage languages…**
opens the existing ZIP import, update and removal tools. Use the pointer or keyboard (Tab to the control, arrows and Enter;
Escape closes the list). A controller configured by the platform to send those inputs uses
the same navigation; the launcher does not add native controller bindings.

The launcher remembers each installation's choice. For development, `ARCANUM_UI_LANGUAGE=de` explicitly selects the directory `modern-ui/language-packs/de/`. Unset it before testing the launcher's selection. The **Original edition** entry disables optional and legacy overlays without removing files. When a previous Spanish overlay is on disk and no managed Spanish pack is installed, **Spanish (existing installation)** activates the existing files offline; the managed **Español** download is separate.

## 5. Publish the exact ZIP you tested

```sh
git add .gitattributes .gitignore README.md build.py pack
git diff --cached --name-status
git commit -m "Publish German language pack 1.0.0"
git push -u origin main
git tag -a v1.0.0 -m "German language pack 1.0.0"
git push origin v1.0.0
gh release create v1.0.0 --verify-tag --title "German 1.0.0" --generate-notes \
  dist/arcanum-de-1.0.0.zip dist/SHA256SUMS.txt
```

Download the public asset and check it against the published SHA-256. Use the actual release ZIP. GitHub's automatic source archives have a different layout.

## 6. Open a pull request in Renaissance

Fork [adraenor/arcanum-modern](https://github.com/adraenor/arcanum-modern/fork). Return to your Renaissance checkout and start a branch from the current upstream revision. The following commands assume a clean working tree.

~~~sh
cd ../arcanum-modern
git fetch https://github.com/adraenor/arcanum-modern.git main
git switch -c add-german-pack FETCH_HEAD
~~~

For a new-launcher release, edit `tools/launcher/language-packs-2.json`. Increment its own `revision` by one and add an object to `packs`. The top-level format is `2`; the pack entry still has format `1`. Copy the fields from your source manifest and add these three fields.

```json
{
  "repo": "YOUR-LOGIN/arcanum-renaissance-german-pack",
  "asset": "arcanum-de-1.0.0.zip",
  "sha256": "REPLACE_WITH_THE_64_LOWERCASE_HEX_DIGITS_FROM_SHA256SUMS"
}
```

Keep one entry for each pair of locale and version in v2. Keep the v1 file at its original path and format with at most one entry per locale and its own revision counter. Update v1 only when a release is meant for those older launchers, and carry every resulting v1 entry into v2 byte-for-byte. The modern launcher uses only v2 (bundle, remote file and `catalogue-2.json` cache); it never updates the old `catalogue.json` cache. A release for a higher minimum build must not replace the legacy v1 entry.

The v2 launcher offers the highest version compatible with the installed engine, edition, UAP and hotfixes. If none qualifies, advanced management shows the highest version without a download action and explains that entry's incompatibility. If the engine is older than every entry's minimum, the reason uses the lowest minimum among releases matching the installed edition and patches. If none matches those, keep the highest release's normal reason. The unavailable row never permits a download.

Routing does not downgrade an installed pack. The two catalogue caches are separate, but the selected-language file and installed language directories are shared. If reverting to an older launcher/engine makes the installed pack incompatible, the old launcher keeps the selection and pack on disk, but loads the base language (or the existing Spanish legacy overlay if applicable). It does not automatically replace a newer installed pack. Remove that pack through advanced language management, then install and select the compatible release; back up any changes to the pack first.

From the Renaissance checkout run

```sh
python3 tests/test_language_pack_catalogues.py
(cd tools/launcher && cargo test --locked)
git add tools/launcher/language-packs-2.json
# Also stage language-packs.json if this release deliberately updates v1.
git diff --cached
git commit -m "List German 1.0.0 in the launcher"
git push https://github.com/YOUR-LOGIN/arcanum-modern.git HEAD:refs/heads/add-german-pack
gh pr create --repo adraenor/arcanum-modern --base main --draft \
  --head YOUR-LOGIN:add-german-pack --title "Add the German language pack" \
  --body "Release URL, SHA-256, credits, compatibility, tests and known gaps"
```

Replace the example PR body with your results and mark the PR ready when the checks pass. After the catalogue change reaches `main`, players can choose **Refresh** in **Languages**.

For updates, publish a new immutable tag and asset, then add its v2 entry and increment the v2 revision. Do not remove still-needed compatible releases. Replace the single v1 entry and increment the v1 revision only for a release meant for shipped v1 clients. The launcher updates the selected pack only when the chosen compatible release is newer than the installed one.

When a game release introduces new interface text, export the English keys from the candidate revision and test the translations against that build. Ship a launcher that reads v2 and the required engine/text fixes before listing a v2-only pack. Set that pack's minimum to the first released build that meets both requirements; do not make a new pack a prerequisite for the first v2-capable launcher.
