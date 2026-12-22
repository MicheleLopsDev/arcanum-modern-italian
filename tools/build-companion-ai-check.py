#!/usr/bin/env python3
"""Build the real companion-ai regression harness against an existing Ninja build."""
from pathlib import Path
import argparse
import os
import shlex
import shutil
import subprocess

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--expert", action="store_true", help="build the Expert AI and menu fixture")
parser.add_argument("--run-expert", type=Path, metavar="ISOLATED_GAME",
                    help="build and run all Expert scenarios on a marked disposable game copy")
args = parser.parse_args()
harness = "check-button-text" if args.expert or args.run_expert else "check-companion-ai"
root = Path(__file__).resolve().parents[1]
build = Path(os.environ.get('ARCANUM_BUILD_DIR', root / 'build')).resolve()
ninja = shutil.which('ninja') or '/tmp/arcanum-ce-sdk/usr/bin/ninja'
commands = subprocess.check_output([ninja, '-C', str(build), '-t', 'commands', 'arcanum-ce'], text=True).splitlines()
compile_command = shlex.split(next(x for x in commands if ' -c ' in x and '/src/ui/modern_ui.c' in x))
for flag in ['-o', '-MF', '-MT']:
    if flag in compile_command:
        compile_command[compile_command.index(flag) + 1] = str(build / (harness + ('.d' if flag == '-MF' else '.o')))
compile_command[compile_command.index('-c') + 1] = str(root / 'tools' / (harness + '.c'))
subprocess.run(compile_command, cwd=build, check=True)
link = shlex.split(next(x for x in commands if ' -o arcanum-ce ' in x).split('&&')[1].strip())
link = [x for x in link if not any(x.endswith('/src/' + f + '.c.o') for f in ['main', 'ui/modern_ui'])]
link.insert(1, str(build / (harness + '.o')))
link[link.index('-o') + 1] = str(build / harness)
subprocess.run(link, cwd=build, check=True)

if args.run_expert:
    game = args.run_expert.resolve()
    if game == (root / "game").resolve() or not (game / ".map-export-sandbox").is_file():
        parser.error("Use a disposable game copy with the .map-export-sandbox marker")
    captures = build / "expert"
    captures.mkdir(exist_ok=True)
    for mode in ("menu", "melee", "ally", "spell", "behind", "hidden", "gun", "resume", "heal",
                 "quest", "fire", "trap", "ward", "grenade", "splash", "wall",
                 "medic-tech", "medic-neutral", "medic-risk", "medic-bandage", "medic-salve",
                 "medic-classic", "medic-classic-salve", "medic-idle", "medic-idle-salve",
                 "medic-risk-salve", "medic-idle-quest", "medic-idle-bandage",
                 "medic-real-tech", "medic-real-neutral", "medic-real-salve",
                 "medic-classic-risk", "medic-real-risk", "medic-idle-risk",
                 "rt-melee", "rt-duel", "rt-search-ally", "rt-search-enemy", "rt-handoff", "rt-spell", "rt-behind", "rt-hidden",
                 "rt-gun", "rt-takeover", "rt-vanish", "rt-detect", "rt-heal", "rt-quest", "rt-fire", "rt-trap",
                 "rt-ward", "rt-grenade", "rt-splash", "rt-intercept", "rt-wall"):
        env = {k: v for k, v in os.environ.items() if not k.startswith("ARCANUM_CHECK_")}
        env["ARCANUM_CHECK_GAMEPAD_HEADLESS"] = "1"
        if mode == "menu":
            env["ARCANUM_CHECK_EXPERT"] = "1"
        else:
            env["ARCANUM_CHECK_EXPERT_COMBAT"] = mode
        if mode in ("resume", "gun"):
            env["ARCANUM_TACTICAL_TRACE"] = "1"
        log = captures / (mode + ".log")
        with log.open("wb") as stream:
            subprocess.run([str(build / harness), str(game), str(captures), "--party-fixture"],
                           stdout=stream, stderr=subprocess.STDOUT, check=True, env=env, timeout=40)
        if mode == "resume":
            decisions = [line.split(b" planning_ms=")[0] for line in log.read_bytes().splitlines()
                         if line.startswith(b"Tactical Expert:")]
            if len(decisions) != 2 or decisions[0] != decisions[1]:
                raise RuntimeError(f"Expected identical decisions at both zoom levels, see {log}")
        print(f"PASS {mode}", flush=True)
