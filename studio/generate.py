"""Generate one GitHub-ready SVG from live data or a saved snapshot."""

import argparse
from pathlib import Path
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree

from .room import render
from .sources import collect, load_snapshot


MAX_BYTES = 120_000


def write_svg(output, svg):
    encoded = svg.encode("utf-8")
    if len(encoded) > MAX_BYTES:
        raise ValueError("SVG exceeds the 120 KB budget")
    ElementTree.fromstring(encoded)
    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, delete=False) as handle:
        temp = Path(handle.name)
    try:
        temp.write_bytes(encoded)
        temp.replace(output)
    finally:
        temp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("build/room.svg"))
    parser.add_argument("--snapshot", type=Path, help="Render offline using this JSON snapshot.")
    args = parser.parse_args()
    snapshot = load_snapshot(args.snapshot) if args.snapshot else collect()
    write_svg(args.output, render(snapshot))
    print(f"Rendered {args.output} ({args.output.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
