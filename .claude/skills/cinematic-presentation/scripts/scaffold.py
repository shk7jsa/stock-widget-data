#!/usr/bin/env python3
"""Create an editable Next.js presentation with a portable HTML copy."""
import argparse
from pathlib import Path
import shutil


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    destination = args.destination.expanduser().absolute()
    if destination.exists() or destination.is_symlink():
        parser.exit(2, f"Destination already exists: {destination}\n")
    source = Path(__file__).resolve().parents[1] / "assets" / "starter"
    shutil.copytree(source, destination)
    shutil.copytree(source.parent / "next-app", destination, dirs_exist_ok=True)
    print(f"Created {destination}\nNext.js: run npm install and npm run dev in the new folder.\nPortable preview: open index.html.")


if __name__ == "__main__":
    main()
