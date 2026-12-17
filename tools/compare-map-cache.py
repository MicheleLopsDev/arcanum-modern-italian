#!/usr/bin/env python3
"""Compare all decoded RGB pixels of two HD map caches. Requires Pillow."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from io import BytesIO
import json
import os
from pathlib import Path

from PIL import Image, ImageChops


def compare(pair):
    a, b = pair
    left, right = a.read_bytes(), b.read_bytes()
    with Image.open(BytesIO(left)) as ref, Image.open(BytesIO(right)) as new:
        if ref.size != new.size or ref.mode != 'RGB' or new.mode != 'RGB':
            raise ValueError(f'Incompatible images: {a} and {b}')
        # Always decode both images, including byte-identical PNGs.
        diff = ImageChops.difference(ref, new)
        red, green, blue = diff.split()
        maximum = ImageChops.lighter(red, ImageChops.lighter(green, blue))
        pixels = ref.width * ref.height
        return pixels, pixels - maximum.histogram()[0], maximum.getextrema()[1], left != right


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path)
    parser.add_argument('candidate', type=Path)
    parser.add_argument('--jobs', type=int, default=min(8, os.cpu_count() or 1))
    args = parser.parse_args()
    a, b = args.reference.resolve(), args.candidate.resolve()
    if a == b:
        parser.error('Choose two different cache directories')
    names = sorted(p.relative_to(a) for p in a.glob('*/*/*.png'))
    other = {p.relative_to(b) for p in b.glob('*/*/*.png')}
    if not names or set(names) != other:
        parser.error(f'Empty or mismatched tile sets: {len(names)} vs {len(other)} files')
    pixels = changed = largest = files_changed = png_changed = 0
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        results = pool.map(compare, ((a / n, b / n) for n in names), chunksize=16)
        for name, (size, count, peak, binary) in zip(names, results):
            pixels += size
            png_changed += binary
            largest = max(largest, peak)
            if count:
                files_changed += 1
                changed += count
                if files_changed <= 10:
                    print(f'{name}: {count} changed pixels, max channel difference {peak}')
    print(json.dumps(dict(pngs=len(names), pixels=pixels, changed_pixels=changed,
                          changed_images=files_changed, max_channel_difference=largest,
                          different_png_bytes=png_changed), indent=2))
    return int(changed > 0)


if __name__ == '__main__':
    raise SystemExit(main())
