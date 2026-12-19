#!/usr/bin/env python3
"""Audit structural HTML invariants, not visuals or factual correctness."""
import argparse
from collections import Counter
from html.parser import HTMLParser
import math
from pathlib import Path
from urllib.parse import unquote, urlsplit


class DeckParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.links, self.slides, self.stack = [], [], [], []
        self.errors = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get("id"):
            self.ids.append(attrs["id"])
        for key in ("src", "href", "poster", "data-src"):
            if attrs.get(key):
                self.links.append(attrs[key])
        if tag == "section" and "data-slide" in attrs:
            self.slides.append({"id": attrs.get("id"), "seconds": attrs.get("data-seconds"),
                                "heading": False, "notes": False})
            self.stack.append(self.slides[-1])
        elif tag == "section":
            self.stack.append(None)
        active = next((item for item in reversed(self.stack) if item is not None), None)
        if active is not None:
            if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
                active["heading"] = True
            if "data-notes" in attrs:
                active["notes"] = True

    def handle_endtag(self, tag):
        if tag == "section" and self.stack:
            self.stack.pop()


def audit(path):
    parser = DeckParser()
    parser.feed(path.read_text(encoding="utf-8"))
    errors = []
    for identifier, count in Counter(parser.ids).items():
        if count > 1:
            errors.append(f"Duplicate ID: {identifier}")
    if not parser.slides:
        errors.append("No section[data-slide] elements found")
    seconds = 0.0
    for index, slide in enumerate(parser.slides, 1):
        label = slide["id"] or f"slide {index}"
        if not slide["id"]:
            errors.append(f"{label}: missing ID")
        for key in ("heading", "notes"):
            if not slide[key]:
                errors.append(f"{label}: missing {key}")
        try:
            duration = float(slide["seconds"])
            if not math.isfinite(duration) or duration <= 0:
                raise ValueError
            seconds += duration
        except (ValueError, TypeError):
            errors.append(f"{label}: data-seconds must be a positive finite number")
    for link in parser.links:
        url = urlsplit(link)
        if url.scheme or url.netloc:
            continue
        if url.path.startswith("/"):
            errors.append(f"Root-relative reference requires a host mapping: {link}")
        elif url.path:
            if not (path.parent / unquote(url.path)).exists():
                errors.append(f"Missing local reference: {link}")
        elif url.fragment and unquote(url.fragment) not in parser.ids:
            errors.append(f"Missing fragment target: {link}")
    return {"slides": len(parser.slides), "planned_seconds": seconds, "errors": errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path)
    args = parser.parse_args()
    if not args.html.is_file():
        parser.exit(2, f"HTML file not found: {args.html}\n")
    result = audit(args.html.resolve())
    print(f"{result['slides']} slides; {result['planned_seconds']:g}s planned (not rehearsed)")
    for error in result["errors"]:
        print(f"ERROR: {error}")
    print("Scope: HTML structure and direct references only; CSS/JS assets and visuals need separate review.")
    raise SystemExit(1 if result["errors"] else 0)


if __name__ == "__main__":
    main()
