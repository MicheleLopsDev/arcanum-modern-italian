"""Build a reference-only plan from the English overlay and five V3 archives.

Usage: python tools/uap/make-spanish-plan.py GAME EXTRACTED_V3
The V3 DAT and PATCH files must be in one directory. No source text is stored.
"""
import collections
import gzip
import hashlib
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from map_archive import Archive

data = Path(__file__).parent / "data"
game, v3 = map(Path, sys.argv[1:])
overlay = game / "modern-ui/uap-en/active"
extra = json.loads((data / "spanish.json").read_bytes())


def resources(paths):
    result = {}
    for path in paths:
        archive = Archive(path)
        for name in archive.entries:
            if re.fullmatch(r"dlg/[^/]+\.dlg|mes/[^/]+\.mes", name):
                result[name] = archive
    return result


def records(files, name):
    if name not in files:
        return {}
    cols = 7 if name.endswith(".dlg") else 2
    pattern = rb"(?m)^\s*" + rb"\s*".join([rb"\{([^}]*)\}"] * cols)
    result = {}
    seen = set()
    for row in re.finditer(pattern, files[name].read(name)):
        if not row[1].strip().isdigit():
            continue
        key = int(row[1])
        if key in seen:
            result[key, 1] = result[key, 2] = None
            continue
        seen.add(key)
        columns = [1, 2] if cols == 7 and row[4].strip() in (b"", b"0") else [1]
        for col in columns:
            pair = key, col
            result[pair] = row[col + 1].strip() if pair not in result else None
    return result


def formats(text):
    return re.findall(rb"%(?:[-+0-9.]*[sdicufxX]|%)", text)


spanish = resources([v3 / f"Arcanum{i}.dat" for i in (5, 6, 7)]
                    + [v3 / f"Arcanum.PATCH{i}" for i in (1, 5)])
vanilla = resources([game / f"arcanum{i}.dat" for i in range(1, 5)]
                    + [game / "modules/Arcanum.dat", game / "modules/Arcanum.PATCH0"])
base = vanilla | resources([overlay / p for p in (
    "global/arcanum5.dat", "global/arcanumxraces.dat",
    "modules/arcanum.patch1", "modules/arcanum.patch9")])
target = base | resources([overlay / "hotfix/Arcanum8.dat", overlay / "hotfix/Arcanum.PATCH8"])
references = {}
for path in ("plan.json.gz", "hotfix-plan.json.gz"):
    for file in json.loads(gzip.decompress((data / path).read_bytes()))["files"]:
        references[file["path"]] = {(a["id"], a["column"]): a for a in file["actions"]}

# Race Mod inserted new replies within these conversations. Matching the
# numeric IDs alone can select an unrelated answer (including a different
# player race). Keep all jumps, conditions and effects from the current DLG.
qintarra = {10: 2, 12: 2, 13: 10, 14: 2, 15: 10, 16: 2, 19: 10,
            21: 19, 23: 22, 27: 28, 29: 31, 31: 34, 33: 37, 35: 40,
            41: 37, 45: 46, 47: 44}
qintarra.update({i: 20 for i in range(22, 47, 2)})
teach = {129: 126, 218: 215}
race_lines = {
    126: "El periódico decía que el asesino era un elfo oscuro, pero poco más...",
    128: "El periódico decía que el asesino era un orco, pero poco más...",
}

files = []
for name in sorted(spanish.keys() - {"mes/language.mes", "mes/urls.mes"}):
    source = records(spanish, name)
    original = records(vanilla, name)
    hotfix = target[name].path.parent.name == "hotfix"
    prior = records(base, name) if hotfix else original
    matches = collections.defaultdict(dict)
    for pair, text in prior.items():
        if text and source.get(pair):
            matches[text, pair[1]][source[pair]] = pair
    dialog = name.endswith(".dlg")
    actions = []
    for pair, text in records(target, name).items():
        key, col = pair
        if not text or dialog and re.match(b"^[A-Z]:", text):
            continue
        ref = pair
        if not source.get(pair) or hotfix and text != prior.get(pair):
            choices = matches[text, col]
            if len(choices) == 1:
                ref = next(iter(choices.values()))
            else:
                ref = None
                action = references.get(name, {}).get(pair, {})
                if action.get("source") == name:
                    candidate = action["source_id"], action["source_column"]
                    if original.get(candidate) == text:
                        ref = candidate
        override = None
        if name == "dlg/01082qintarra_guards.dlg":
            if key in qintarra:
                ref = qintarra[key], col
            if key == 37:
                override = ("¡¿Cómo?! [El guardia parece atónito.] ¿Un elfo oscuro? "
                            "Normalmente no se permite la entrada a los de tu especie, "
                            "pero parece que te esperábamos. Puedes pasar...")
        if name == "dlg/01061edward_teach.dlg":
            if key in teach:
                ref = teach[key], col
            override = race_lines.get(key if key < 200 else key - 89) if key in (126, 128, 215, 217) else None
        value = source.get(ref)
        action = dict(id=key, column=col)
        if override:
            action["text"] = override
        elif name == "dlg/01046magnus_shale_fist.dlg" and pair in ((448, 1), (449, 1)):
            action["text"] = ("¿Qué puedes contarme sobre el Clan de la Rueda, Magnus?"
                              if key == 448 else "¿Sabes cómo llegar a Qintarra?")
        elif (not value or formats(value) != formats(text) or b"{" in value or
              dialog and re.match(b"^[A-Z]:", value) or name == "mes/gamearea.mes" and b"/" not in value):
            action["text"] = extra[hashlib.sha256(text).hexdigest()]
        else:
            action.update(source=name, source_id=ref[0], source_column=ref[1])
        actions.append(action)
    archive = target[name]
    module = archive.path.name.lower() == "arcanum.dat" or ".patch" in archive.path.name.lower()
    files.append(dict(path=name, scope="module" if module else "global",
                      columns=7 if dialog else 2, actions=actions,
                      sha256=hashlib.sha256(archive.read(name)).hexdigest()))

assert len(files) == 802 and sum(len(f["actions"]) for f in files) == 93683
raw = json.dumps(dict(version=1, files=files), separators=(",", ":")).encode()
(data / "spanish-plan.json.gz").write_bytes(gzip.compress(raw, mtime=0))
