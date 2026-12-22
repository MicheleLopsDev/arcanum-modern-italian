"""Resolve the website's direct download links against one published update index."""
import json
from pathlib import Path
import re
import sys


def resolve(html, index):
    tag = index["tag"]
    if index["format"] != 1 or not re.fullmatch(r"v\d+\.\d+\.\d+", tag):
        raise ValueError("Invalid release index")
    packages = {}
    for package in index["packages"]:
        name, target = package["archive"], package["target"]
        if target in packages or not re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*\.zip", name):
            raise ValueError(f"Invalid download for {target}")
        packages[target] = name

    def link(match):
        target = match[1]
        return f'data-runtime="{target}" href="https://github.com/adraenor/arcanum-modern/releases/download/{tag}/{packages[target]}"'

    return re.sub(r'data-runtime="([\w-]+)" href="[^"]*"', link, html)


if __name__ == "__main__":
    page = Path(sys.argv[1])
    page.write_text(resolve(page.read_text(), json.loads(Path(sys.argv[2]).read_text())))
