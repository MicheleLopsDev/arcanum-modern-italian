"""Asset-free regression for movie A/V stalls in the upstream player.

Run: python3 tests/test_movie_audio_sync.py
Uses a C17 compiler and deterministic boundary doubles, not audio hardware.
"""

import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=(
        Path(__file__).resolve().parents[1] / "source/src/ui/modern_movie.c"
    ))
    args = parser.parse_args()
    cases = (
        # label, first audio frame, stall ms, audio first, stall frame, skip frame, length, resyncs
        ("steady", 0, 0, 1, 30, 0, 150, 0),
        ("short_pause", 0, 8, 1, 30, 0, 150, 0),
        ("underrun", 0, 2000, 1, 30, 0, 150, 1),
        ("late_audio", 15, 0, 1, 35, 0, 150, 0),
        ("late_audio_short_pause", 15, 8, 1, 35, 0, 150, 0),
        ("late_audio_underrun", 15, 2000, 1, 35, 0, 150, 1),
        ("stall_at_first_audio", 15, 2000, 1, 15, 0, 150, 1),
        ("stall_before_first_audio", 15, 2000, 1, 10, 0, 150, 1),
        ("no_audio", 150, 2000, 1, 30, 0, 150, 0),
        ("video_first", 0, 2000, 0, 30, 0, 150, 1),
        ("late_video_first", 15, 2000, 0, 35, 0, 150, 1),
        ("skip", 0, 0, 1, 30, 10, 150, 0),
        ("minute", 0, 0, 1, 30, 0, 1800, 0),
        ("minute_late_audio", 15, 0, 1, 30, 0, 1800, 0),
        ("intentional_gap", 0, 0, 1, 30, 0, 150, 0, 45, 12),
        ("stall_after_intentional_gap", 0, 2000, 1, 80, 0, 150, 1, 45, 12),
    )
    per_frame_ms = 1000 / 30
    with tempfile.TemporaryDirectory(prefix="arcanum-movie-sync-") as directory:
        root = Path(directory)
        probe = root / "probe"
        for name in ("ui/modern_movie.h", "ui/modern_ui.h", "ui/modern_gamepad.h",
                     "tig/tig.h", "libavcodec/avcodec.h", "libavformat/avformat.h",
                     "libavutil/samplefmt.h"):
            header = root / name
            header.parent.mkdir(parents=True, exist_ok=True)
            header.touch()
        cc = shlex.split(os.environ.get("CC", "cc"))
        flags = shlex.split(os.environ.get("CFLAGS", ""))
        harness = Path(__file__).with_name("movie_audio_sync_probe.c").resolve()
        source = json.dumps(args.source.resolve().as_posix())
        subprocess.run(
            [*cc, "-std=c17", "-O1", *flags, "-I", str(root),
             "-DMOVIE_PLAYER_SOURCE=" + source, str(harness), "-o", str(probe)],
            check=True, timeout=30,
        )
        failed = []
        for name, first, stall, order, stall_at, skip_at, count, resyncs, *gap in cases:
            result = json.loads(subprocess.check_output(
                [str(probe), *map(str, (first, stall, order, stall_at, skip_at, count, *gap))],
                timeout=5,
            ))
            errors = []
            if result["result"] != 0 or result["frames"] != (skip_at or count):
                errors.append("player result or frame count")
            if result["skip"] != bool(skip_at):
                errors.append("skip behavior")
            if result["resyncs"] != resyncs:
                errors.append("clock correction count")
            if result["before_ms"] > per_frame_ms + 0.01:
                errors.append("pre-stall skew")
            if stall and first < count:
                if not result["samples_after"] or result["max_skew_one_sec_after_ms"] > per_frame_ms:
                    errors.append("A/V skew one second after resume")
            if not skip_at and result["tail_loss_ms"] > 2.0:
                errors.append("remaining tail exceeds the synthetic clock's 2 ms step")
            if name == "intentional_gap" and abs(result["elapsed_ms"] - 5000) > 2.0:
                errors.append("picture clock changed despite only an intentional gap")
            if first == count and (result["admitted"] or result["played"] or result["discarded"]):
                errors.append("opened audio on a silent clip")
            print(json.dumps({"case": name, "failures": errors, **result}), flush=True)
            failed.extend(f"{name}: {error}" for error in errors)
        if failed:
            raise SystemExit("\n".join(failed))


if __name__ == "__main__":
    main()
