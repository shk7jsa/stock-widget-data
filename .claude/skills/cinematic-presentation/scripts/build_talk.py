#!/usr/bin/env python3
"""Render an agent-authored talk plan, offline media, notes and source ledger together."""
import argparse
from html import escape
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

from audit_deck import audit
from build_cover import build, START, END, TOGGLE

ASSETS = Path(__file__).resolve().parents[1] / "assets"
STARTER = ASSETS / "starter"


def required(obj, key):
    value = obj.get(key) if isinstance(obj, dict) else None
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Missing text for {key}")
    return value.strip()


def paragraph(text):
    return escape(text).replace("\n", "<br>")


def metrics(slide, points):
    if len(points) != 2:
        raise ValueError("The metrics layout needs exactly two values")
    columns = []
    for i, point in enumerate(points):
        label = paragraph(required(point, "label"))
        value = point.get("value")
        if type(value) is not int or not 0 <= value <= 2**53 - 1:
            raise ValueError("Use a nonnegative safe integer for an animated counter")
        unit = escape(required(point, "unit")) if "unit" in point else ""
        style = "number secondary" if i else "number"
        columns.append(f'<div><p class="{style}" aria-label="{value}{unit}" role="img">'
                       f'<b data-count aria-hidden="true">{value}</b><span>{unit}</span></p>'
                       f'<p>{label}</p></div>')
    result = '<div class="budget">' + ''.join(columns) + '</div>'
    if "qualification" in slide:
        result += f'<p class="qualification">{paragraph(required(slide, "qualification"))}</p>'
    return result


def body(slide):
    points = slide.get("points")
    if not isinstance(points, list) or not 1 <= len(points) <= 3:
        raise ValueError("Each body slide needs 1–3 points")
    if slide.get("layout") == "metrics":
        return metrics(slide, points)
    pairs = [(paragraph(required(p, "label")), paragraph(required(p, "text"))) for p in points]
    if len(pairs) == 1:
        label, text = pairs[0]
        return f'<p class="lede"><strong>{label}</strong><br>{text}</p>'
    if len(pairs) == 2:
        left, right = pairs
        return (f'<div class="comparison"><div><p class="label">{left[0]}</p>'
                f'<p class="stack">{left[1]}</p></div><div class="answer">'
                f'<p class="label">{right[0]}</p><p>{right[1]}</p></div></div>')
    if slide.get("layout") == "flow":
        steps = [f'<div><span>0{i}</span><h3>{a}</h3><p>{b}</p></div>'
                 for i, (a, b) in enumerate(pairs, 1)]
        return '<div class="pipeline">' + '<b aria-hidden="true">→</b>'.join(steps) + '</div>'
    return '<ol class="story-list">' + ''.join(
        f'<li><span>0{i}</span><strong>{a}</strong><p>{b}</p></li>'
        for i, (a, b) in enumerate(pairs, 1)) + '</ol>'


def render(plan, deck, has_media):
    title = required(plan, "title")
    takeaway = required(plan, "takeaway")
    terms = plan.get("topics")
    if not isinstance(terms, list) or not 3 <= len(terms) <= 6 or any(
            not isinstance(t, str) or not t.strip() or "|" in t for t in terms):
        raise ValueError("Use 3–6 short topic strings without pipes")
    slides = plan.get("slides")
    if not isinstance(slides, list) or len(slides) < 2:
        raise ValueError("Include the cover and at least one body slide")
    limit = plan.get("limit", 180)
    if type(limit) is not int or limit <= 0:
        raise ValueError("limit must be a positive number of seconds")
    template = (deck / "index.html").read_text(encoding="utf-8")
    head, tail = template.split('<header class="masthead">', 1)
    tail = tail.split('</main>', 1)[1]
    head = head[:head.index('<title>')] + '<title>' + escape(title) + '</title>' + head[head.index('</title>')+8:]
    if "description" in plan:
        description = escape(required(plan, "description"))
        head = head.replace('</title>', f'</title>\n  <meta name="claude:search" content="{description}">', 1)
    language = escape(required(plan, "language")) if "language" in plan else "ko"
    head = head.replace('<html lang="ko"', f'<html lang="{language}"', 1)
    sections = []
    content = [f'# {escape(title)}', escape(takeaway), escape(required(plan, "basis")),
               escape(required(plan, "visual"))]
    script = [f'# {escape(title)}']
    total = 0
    for i, slide in enumerate(slides):
        speech = required(slide, "speech")
        source = required(slide, "source")
        seconds = slide.get("seconds")
        if type(seconds) is not int or seconds < 1:
            raise ValueError(f"Invalid seconds on slide {i+1}")
        total += seconds
        ident = f"slide-{i+1}" if i else "intro"
        heading = required(slide, "heading") if i else title
        tag = "h2" if i else "h1"
        opening = '' if i else (f' data-topics="{escape("|".join(terms))}"'
                                f' data-tagline="{escape(takeaway)}"')
        section = [f'<section id="{ident}" data-slide data-seconds="{seconds}" '
                   f'aria-labelledby="{ident}-title"{opening}>']
        if not i and has_media:
            section.append(f'<div class="cover-art" aria-hidden="true">{START}{END}</div>')
        section.append(f'<p class="eyebrow">{i+1:02} / {escape(required(slide, "label"))}</p>')
        section.append(f'<{tag} id="{ident}-title" tabindex="-1">{paragraph(heading)}</{tag}>')
        if i:
            section.append(body(slide))
        else:
            section.append(f'<p class="lede">{paragraph(takeaway)}</p>')
            if has_media:
                section.append(TOGGLE)
        section.append(f'<div data-notes hidden>{escape(speech)}\n\n{escape(source)}</div></section>')
        sections.append('\n'.join(section))
        marker = f'## {ident} · {seconds}s · {escape(heading)}'
        content.extend([marker, escape(source)])
        script.extend([marker, escape(speech)])
    if total > limit:
        raise ValueError(f"Planned {total}s exceeds {limit}s")
    content.append(f'**{total}s / {limit}s**')
    mast = (f'<header class="masthead"><a href="#intro">{escape(title)}</a>'
            f'<span>{total}s</span></header><main id="deck">')
    page = head + mast + '\n'.join(sections) + '</main>' + tail.replace('1 / 6', f'1 / {len(slides)}')
    (deck / "index.html").write_text(page, encoding="utf-8")
    for name, lines in (("CONTENT", content), ("SCRIPT", script)):
        (deck / f"{name}.md").write_text("\n\n".join(lines) + "\n", encoding="utf-8")


def create(plan, destination, media, poster_only=False):
    if destination.exists() or destination.is_symlink():
        raise ValueError("Choose a new destination")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        deck = Path(temp) / "talk"
        shutil.copytree(STARTER, deck, ignore=shutil.ignore_patterns("media", "*.md"))
        render(plan, deck, media is not None)
        if media:
            build(deck, media, poster_only=poster_only)
        result = audit(deck / "index.html")
        if result["errors"]:
            raise ValueError(", ".join(result["errors"]))
        shutil.copytree(ASSETS / "next-app", deck, dirs_exist_ok=True)
        deck.rename(destination)
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    parser.add_argument("destination", type=Path)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--media", type=Path)
    choice.add_argument("--text-only", action="store_true")
    parser.add_argument("--poster-only", action="store_true")
    args = parser.parse_args()
    try:
        data = json.loads(args.plan.read_text(encoding="utf-8"))
        print(create(data, args.destination, args.media, args.poster_only))
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Build failed: {error}\n")
