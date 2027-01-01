#!/usr/bin/env python3
"""Prepare a local video, photo or illustration for a deck's offline cover."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

START = "<!-- cover-media:start -->"
END = "<!-- cover-media:end -->"
VIDEO = {".mp4", ".mov", ".webm", ".m4v"}
TOGGLE = '<div class="slide-foot"><button type="button" id="cover-toggle" hidden>일시정지</button></div>'


def add_cover_slot(html):
    """Upgrade only a builder-generated text intro. Never guess at a custom cover."""
    intro = re.search(r'<section id="intro" data-slide data-seconds="[0-9]+" '
                      r'aria-labelledby="intro-title" data-topics="[^"]*" data-tagline="[^"]*">', html)
    if not intro or html.count('id="intro"') != 1 or 'id="cover-toggle"' in html:
        raise ValueError("Expected a generated text intro or a marked media block.")
    body, end, rest = html[intro.end():].partition("</section>")
    text, notes, speech = body.partition('<div data-notes hidden>')
    if not end or not notes or 'class="cover-art"' in body or '<section' in body:
        raise ValueError("Cannot add a cover to a customized intro automatically.")
    art = f'<div class="cover-art" aria-hidden="true">{START}{END}</div>'
    return html[:intro.end()] + "\n" + art + text + TOGGLE + "\n" + notes + speech + end + rest


def encoder():
    binary = os.environ.get("FFMPEG") or shutil.which("ffmpeg")
    if binary:
        return binary
    try:
        import imageio_ffmpeg
    except ImportError:
        return None
    return imageio_ffmpeg.get_ffmpeg_exe()


def render(source, work, binary):
    if source.suffix.lower() == ".svg":
        # Use a static, self-contained SVG authored for this deck.
        try:
            import resvg_py
        except ImportError:
            raise ValueError("SVG rendering needs resvg-py or an exported PNG. "
                             "Use --poster-only for browser motion without encoding.")
        png = work / "source.png"
        png.write_bytes(resvg_py.svg_to_bytes(svg_string=source.read_text(encoding="utf-8"), width=1920))
        source = png
    poster, film = work / "cover.jpg", work / "cover.mp4"
    base = [binary, "-hide_banner", "-loglevel", "error", "-nostdin",
            "-protocol_whitelist", "file,pipe", "-i", str(source.resolve()),
            "-map", "0:v:0", "-map_metadata", "-1", "-map_chapters", "-1"]
    fit = "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1"
    subprocess.run(base + ["-vf", fit, "-frames:v", "1", "-q:v", "2", str(poster)], check=True)
    # Sample above output resolution to avoid visible rounding jumps in a very slow move.
    camera = ("scale=3840:2160,format=yuv444p,"
              "zoompan=z='1+0.032*(1-cos(2*PI*on/240))':"
              "x='(iw-iw/zoom)*0.72':y='(ih-ih/zoom)*0.5':d=240:s=1280x720:fps=30")
    filters = fit + "," + camera
    if source.suffix.lower() in VIDEO:
        # Loop short clips and preserve real movement. Drop audio, chapters and GPS metadata.
        pos = base.index("-i")
        base[pos:pos] = ["-stream_loop", "-1"]
        filters = "fps=30," + fit + ",scale=1280:720"
    subprocess.run(base + ["-vf", filters, "-frames:v", "240", "-an",
                            "-c:v", "libx264", "-crf", "19", "-preset", "fast",
                            "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(film)], check=True)
    return poster, film


def build(deck, source, *, poster_only=False):
    index = deck / "index.html"
    html = index.read_text(encoding="utf-8")
    if START not in html and END not in html:
        html = add_cover_slot(html)
    if html.count(START) != 1 or html.count(END) != 1 or html.index(START) > html.index(END):
        raise ValueError("Expected a single cover-media block in the starter.")
    suffix = source.suffix.lower()
    if suffix not in VIDEO | {".png", ".jpg", ".jpeg", ".webp", ".svg"} or not source.is_file():
        raise ValueError("Supply a local photo, standalone SVG or MP4/MOV/WebM/M4V video.")
    media = deck / "media"
    if index.is_symlink() or media.is_symlink():
        raise ValueError("Use a local deck with a regular index.html and media directory.")
    binary = None if poster_only else encoder()
    if suffix in VIDEO and not binary:
        raise ValueError("Video input requires FFmpeg. Use a still for --poster-only.")
    if media.resolve() == source.resolve().parent and source.stem.lower() == "cover":
        raise ValueError("Keep source media outside the generated media/cover.* paths.")
    with tempfile.TemporaryDirectory(dir=deck) as folder:
        work = Path(folder)
        if binary:
            poster, film = render(source, work, binary)
        else:
            poster = work / ("cover" + suffix)
            shutil.copyfile(source, poster)
            film = None
        block = [START, f'      <img data-cover-poster src="media/{poster.name}" alt="">']
        if film:
            block.append('      <video data-cover-video data-src="media/cover.mp4" muted playsinline loop preload="none" aria-hidden="true"></video>')
        block.append("      " + END)
        updated = html[:html.index(START)] + "\n".join(block) + html[html.index(END) + len(END):]
        staged = work / "index.html"
        staged.write_text(updated, encoding="utf-8")
        media.mkdir(exist_ok=True)
        for asset in [poster, film]:
            if asset:
                asset.replace(media / asset.name)
        staged.replace(index)
        # Remove just the previous generated assets, never arbitrary files in media/.
        previous = html[html.index(START):html.index(END)]
        for name in re.findall(r'"media/(cover\.(?:mp4|png|jpe?g|webp|svg))"', previous):
            if f'"media/{name}"' not in updated and (media / name).resolve() != source.resolve():
                (media / name).unlink(missing_ok=True)
    print("Cover ready: 8 s MP4 + poster" if film else "Cover ready: browser motion + poster (no MP4)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("deck", type=Path, help="Directory created by scaffold.py")
    parser.add_argument("media", type=Path, help="Local topic footage, generated image or photo")
    parser.add_argument("--poster-only", action="store_true", help="Use browser motion without FFmpeg")
    args = parser.parse_args()
    try:
        build(args.deck, args.media, poster_only=args.poster_only)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Cover build failed: {error}\n")
