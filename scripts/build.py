#!/usr/bin/env python3
"""Build the static site in dist/ from data/lessons.json.

No dependencies beyond the Python standard library. Lesson pages, the home
page, and the coming-soon frames are all decided here, so the browser does
not need JavaScript to show a lesson.
"""

from __future__ import annotations

import html
import json
import re
import shutil
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"
SITE = "https://swe2mle.com"
SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
YOUTUBE_HOSTS = {
    "youtube.com",
    "m.youtube.com",
    "music.youtube.com",
    "youtube-nocookie.com",
}
REQUIRED = (
    "CNAME",
    "css/site.css",
    "assets/fonts/SpaceGrotesk.ttf",
    "assets/fonts/JetBrainsMono.ttf",
    "assets/stars.svg",
    "assets/og.png",
    "assets/favicon.svg",
    "assets/favicon.ico",
    "assets/apple-touch-icon.png",
)

ARROW = (
    '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">'
    '<path d="M5 12h14M13 6l6 6-6 6" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)

# Inputs blue, the parameter amber, the output green, loss pink.
# Same roles as PALETTE.primary / secondary / positive / accent.
LENS = """
<svg class="emblem" viewBox="0 0 160 160" fill="none" aria-hidden="true">
  <g stroke="#8A87A6" stroke-width="1.6" stroke-linecap="round">
    <path d="M36 46C58 46 70 80 88 80"/>
    <path d="M36 80H88"/>
    <path d="M36 114C58 114 70 80 88 80"/>
    <path d="M88 80H128"/>
  </g>
  <path d="M128 66C114 38 96 40 84 62" stroke="#FF5C8A" stroke-width="1.6" stroke-linecap="round"/>
  <circle cx="36" cy="46" r="6" fill="#5B9DFF"/>
  <circle cx="36" cy="80" r="6" fill="#5B9DFF"/>
  <circle cx="36" cy="114" r="6" fill="#5B9DFF"/>
  <circle cx="88" cy="80" r="8" fill="#FFB547"/>
  <circle cx="128" cy="80" r="7" fill="#3DDC97"/>
</svg>
""".strip()


class VideoError(Exception):
    pass


@dataclass
class Embed:
    kind: str
    src: str | None = None
    youtube_id: str | None = None
    start: int | None = None
    warning: str | None = None


def e(value: object) -> str:
    return html.escape(str(value), quote=True)


def anchor_id(series: dict) -> str:
    if series["id"] == "side":
        return "side-track"
    return f"series-{series['id']}"


def series_name(series: dict) -> str:
    if series["id"] == "side":
        return "Side track"
    return f"Series {series['id']}"


def youtube_target(url: str) -> tuple[str | None, int | None]:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().removeprefix("www.")
    query = parse_qs(parsed.query)
    raw = None
    if host == "youtu.be":
        raw = parsed.path.strip("/").split("/")[0]
    elif host in YOUTUBE_HOSTS:
        if parsed.path == "/watch":
            raw = (query.get("v") or [None])[0]
        else:
            for prefix in ("/embed/", "/shorts/", "/live/", "/v/"):
                if parsed.path.startswith(prefix):
                    raw = parsed.path[len(prefix):].split("/")[0]
                    break
    if not raw or not re.fullmatch(r"[A-Za-z0-9_-]{11}", raw):
        return None, None
    start = None
    for key in ("start", "t"):
        value = (query.get(key) or [None])[0]
        if value and str(value).isdigit():
            start = int(value)
            break
    return raw, start


def _local_path(value: str, root: Path, slug: str, label: str) -> Path:
    if value.startswith(("//", "/")) or "\\" in value or "://" in value:
        raise VideoError(f"{slug}: {label} must be a relative path inside the repo, not {value!r}")
    path = Path(value)
    if path.is_absolute() or ".." in path.parts:
        raise VideoError(f"{slug}: {label} must stay inside the repo ({value})")
    file = (root / path).resolve()
    if not file.is_relative_to(root.resolve()):
        raise VideoError(f"{slug}: {label} must stay inside the repo ({value})")
    return path


def resolve_video(video: object, root: Path, slug: str) -> Embed:
    if video is None or (isinstance(video, str) and not video.strip()):
        return Embed("soon")
    if not isinstance(video, str):
        raise VideoError(f"{slug}: video must be a string or null")
    video = video.strip()
    if video.startswith(("http://", "https://")):
        parsed = urlparse(video)
        host = (parsed.hostname or "").lower().removeprefix("www.")
        if host == "youtu.be" or host in YOUTUBE_HOSTS:
            youtube_id, start = youtube_target(video)
            if not youtube_id:
                raise VideoError(
                    f"{slug}: {video} is a YouTube link without a video id. "
                    "Use a watch, shorts, embed, or youtu.be URL."
                )
            return Embed("youtube", youtube_id=youtube_id, start=start)
        return Embed("external", src=video)
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", video):
        raise VideoError(f"{slug}: unsupported video URL {video}")
    path = _local_path(video, root, slug, "video")
    file = root / path
    if not file.is_file():
        return Embed(
            "soon",
            warning=f"{slug}: {video} is not in the repo yet, so the page says coming soon.",
        )
    src = "/" + "/".join(quote(part) for part in path.parts)
    return Embed("file", src=src)


def validate(data: dict) -> list[str]:
    errors: list[str] = []
    course = data.get("course") if isinstance(data.get("course"), dict) else {}
    for key in ("title", "tagline", "pitch", "headline", "author", "viewingOrder"):
        if not isinstance(course.get(key), str) or not course[key].strip():
            errors.append(f"course.{key} is required")
    series = data.get("series")
    lessons = data.get("lessons")
    if not isinstance(series, list) or not series:
        errors.append("series must be a non-empty list")
        series = []
    if not isinstance(lessons, list) or not lessons:
        errors.append("lessons must be a non-empty list")
        lessons = []
    ids: list[str] = []
    for index, item in enumerate(series):
        if not isinstance(item, dict):
            errors.append(f"series[{index}] must be an object")
            continue
        for key in ("id", "title", "blurb", "short"):
            if not isinstance(item.get(key), str) or not item[key].strip():
                errors.append(f"series[{index}] missing {key}")
        sid = str(item.get("id"))
        if sid in ids:
            errors.append(f"duplicate series id {sid}")
        ids.append(sid)
    known = set(ids)
    seen: set[str] = set()
    for index, lesson in enumerate(lessons):
        if not isinstance(lesson, dict):
            errors.append(f"lessons[{index}] must be an object")
            continue
        slug = lesson.get("slug")
        where = f"lessons[{index}] ({slug})"
        if not isinstance(slug, str) or not SLUG.fullmatch(slug):
            errors.append(f"{where}: slug must be lowercase words separated by hyphens")
        elif slug in seen:
            errors.append(f"{where}: duplicate slug")
        else:
            seen.add(slug)
        if lesson.get("series") not in known:
            errors.append(f"{where}: unknown series {lesson.get('series')!r}")
        episode = lesson.get("episode")
        if not isinstance(episode, int) or isinstance(episode, bool) or episode < 1:
            errors.append(f"{where}: episode must be a positive integer")
        for key in ("title", "description"):
            if not isinstance(lesson.get(key), str) or not lesson[key].strip():
                errors.append(f"{where}: {key} is required")
        if "video" not in lesson:
            errors.append(f"{where}: set video to a path, a URL, or null")
        elif lesson["video"] is not None and not isinstance(lesson["video"], str):
            errors.append(f"{where}: video must be a string or null")
        for optional in ("poster", "captions", "part"):
            value = lesson.get(optional)
            if value is not None and not isinstance(value, str):
                errors.append(f"{where}: {optional} must be a string")
    return errors


def ordered(data: dict) -> list[tuple[dict, dict]]:
    grouped = {series["id"]: [] for series in data["series"]}
    for lesson in data["lessons"]:
        grouped[lesson["series"]].append(lesson)
    flat = []
    for series in data["series"]:
        for lesson in grouped[series["id"]]:
            flat.append((series, lesson))
    return flat


def pill(href: str, label: str) -> str:
    return (
        f'<a class="pill" href="{e(href)}"><span class="label">{e(label)}</span>'
        f'<span class="knob" aria-hidden="true">{ARROW}</span></a>'
    )


def header() -> str:
    return """<header class="site-header">
  <div class="wrap">
    <a class="wordmark" href="/" aria-label="swe2mle, home">swe<span class="two">2</span><span class="mle">mle</span></a>
    <nav aria-label="Course">
      <a href="/#curriculum">Curriculum</a>
    </nav>
  </div>
</header>"""


def footer(author: str) -> str:
    return f"""<footer class="site-footer">
  <div class="wrap">
    <a class="wordmark" href="/" aria-label="swe2mle, home">swe<span class="two">2</span><span class="mle">mle</span></a>
    <p>{e(author)}</p>
  </div>
</footer>"""


def document(
    *,
    title: str,
    description: str,
    path: str,
    body: str,
    author: str,
    og_title: str | None = None,
    extra_head: str = "",
) -> str:
    canonical = SITE + path
    social_title = og_title or title
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
<meta name="author" content="{e(author)}">
<meta name="theme-color" content="#090A18">
<meta name="color-scheme" content="dark">
<link rel="canonical" href="{e(canonical)}">
<meta property="og:site_name" content="swe2mle">
<meta property="og:type" content="website">
<meta property="og:title" content="{e(social_title)}">
<meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{e(canonical)}">
<meta property="og:image" content="{SITE}/assets/og.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="swe2mle. Find the function. Software engineer to machine learning engineer.">
<meta name="twitter:card" content="summary_large_image">
<meta name="twitter:title" content="{e(social_title)}">
<meta name="twitter:description" content="{e(description)}">
<meta name="twitter:image" content="{SITE}/assets/og.png">
<link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">
<link rel="icon" href="/favicon.ico" sizes="any">
<link rel="apple-touch-icon" href="/assets/apple-touch-icon.png">
<link rel="preload" href="/assets/fonts/SpaceGrotesk.ttf" as="font" type="font/ttf" crossorigin>
<link rel="stylesheet" href="/css/site.css">
{extra_head}
</head>
<body>
<a class="skip" href="#content">Skip to content</a>
{header()}
<main id="content">
{body}
</main>
{footer(author)}
</body>
</html>
"""


def status_html(embed: Embed) -> str:
    if embed.kind == "soon":
        return '<span class="status status-soon">Coming soon</span>'
    return '<span class="status status-ready">Watch</span>'


def lesson_groups(lessons: list[dict]) -> list[tuple[str | None, list[dict]]]:
    groups: list[tuple[str | None, list[dict]]] = []
    for lesson in lessons:
        part = lesson.get("part") or None
        if not groups or groups[-1][0] != part:
            groups.append((part, []))
        groups[-1][1].append(lesson)
    return groups


def series_section(series: dict, lessons: list[dict], embeds: dict[str, Embed]) -> str:
    label = series_name(series)
    note = f'\n    <p class="series-note">{e(series["note"])}</p>' if series.get("note") else ""
    blocks = []
    for part, group in lesson_groups(lessons):
        if part:
            blocks.append(f'    <h4 class="part">{e(part)}</h4>')
        items = []
        for lesson in group:
            href = f"/lessons/{lesson['slug']}/"
            items.append(
                "      <li>\n"
                f'        <a href="{e(href)}">\n'
                f'          <span class="ep">{lesson["episode"]:02d}</span>\n'
                f'          <span class="lesson-title">{e(lesson["title"])}</span>\n'
                f"          {status_html(embeds[lesson['slug']])}\n"
                "        </a>\n"
                "      </li>"
            )
        blocks.append('    <ul class="lessons">\n' + "\n".join(items) + "\n    </ul>")
    body = "\n".join(blocks)
    return f"""<article class="series" id="{e(anchor_id(series))}">
  <header class="series-head">
    <p class="kicker">{e(label)}</p>
    <h3>{e(series["title"])}</h3>
    <p class="blurb">{e(series["blurb"])}</p>{note}
  </header>
{body}
</article>"""


def home_page(data: dict, embeds: dict[str, Embed]) -> str:
    course = data["course"]
    flat = ordered(data)
    grouped = {series["id"]: [] for series in data["series"]}
    for series, lesson in flat:
        grouped[series["id"]].append(lesson)
    numbered = [series for series in data["series"] if series["id"] != "side"]
    stats = f"{len(numbered)} series · {len(data['lessons'])} lessons"
    if any(series["id"] == "side" for series in data["series"]):
        stats += " · a side track"
    chips = []
    for series in data["series"]:
        href = f"/#{anchor_id(series)}"
        if series["id"] == "side":
            inner = e(series["short"])
        else:
            inner = f'<span>{e(series["id"])}</span>{e(series["short"])}'
        chips.append(f'<a href="{e(href)}">{inner}</a>')
    sections = "\n".join(series_section(series, grouped[series["id"]], embeds) for series in data["series"])
    first = flat[0][1]
    description = f'{course["tagline"].rstrip(".")}. {course["pitch"]}'
    payload = {
        "@context": "https://schema.org",
        "@type": "Course",
        "name": course["title"],
        "description": description,
        "url": SITE + "/",
        "inLanguage": "en",
        "provider": {"@type": "Person", "name": course["author"]},
    }
    linked = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    body = f"""<section class="hero wrap">
  <div class="hero-copy">
    <p class="kicker">{e(course["author"])}</p>
    <h1>{e(course["headline"])}</h1>
    <p class="lede">{e(course["tagline"])} {e(course["pitch"])}</p>
    <p class="stats">{e(stats)}</p>
    {pill(f"/lessons/{first['slug']}/", "Start with episode 1")}
  </div>
  <div class="lens" aria-hidden="true">
    {LENS}
  </div>
</section>
<section id="curriculum" class="wrap curriculum">
  <h2 class="section-label">Curriculum</h2>
  <div class="order">
    <p class="kicker">Viewing order</p>
    <p>{e(course["viewingOrder"])}</p>
  </div>
  <nav class="toc" aria-label="Series">
    {"".join(chips)}
  </nav>
  {sections}
</section>"""
    return document(
        title=f'{course["title"]} · {course["headline"]}',
        description=description,
        path="/",
        body=body,
        author=course["author"],
        og_title=course["title"],
        extra_head=f'<script type="application/ld+json">{linked}</script>',
    )


def kicker_html(series: dict, lesson: dict) -> str:
    href = f"/#{anchor_id(series)}"
    bits = [f'<a href="{e(href)}">{e(series_name(series))}</a>']
    if lesson.get("part"):
        bits.append(e(lesson["part"]))
    if series["id"] != "side":
        bits.append(f'Episode {lesson["episode"]}')
    return " · ".join(bits)


def player_html(lesson: dict, embed: Embed, poster: str | None, captions: str | None) -> str:
    title = e(lesson["title"])
    if embed.kind == "youtube":
        params = ["rel=0"]
        if embed.start:
            params.append(f"start={embed.start}")
        src = f"https://www.youtube-nocookie.com/embed/{embed.youtube_id}?{'&'.join(params)}"
        return (
            f'<div class="player"><iframe src="{e(src)}" title="{title}" '
            'allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" '
            'allowfullscreen loading="lazy"></iframe></div>'
        )
    if embed.kind in {"file", "external"}:
        poster_attr = f' poster="{e(poster)}"' if poster else ""
        track = ""
        if captions:
            track = (
                f'<track kind="captions" src="{e(captions)}" srclang="en" label="English" default>'
            )
        return (
            f'<div class="player"><video controls playsinline preload="metadata" '
            f'src="{e(embed.src)}"{poster_attr} aria-label="{title}">{track}</video></div>'
        )
    return (
        '<div class="player"><div class="soon">'
        '<p class="wordmark" aria-hidden="true">swe<span class="two">2</span><span class="mle">mle</span></p>'
        '<p class="soon-title">Coming soon</p>'
        '<p class="soon-note">This lesson is on the map. The video is not up yet.</p>'
        "</div></div>"
    )


def endcard(flat: list[tuple[dict, dict]], index: int) -> str:
    parts = ['<nav class="endcard" aria-label="More lessons">']
    if index + 1 < len(flat):
        nxt = flat[index + 1][1]
        parts.append('<h2 class="kicker">Up next</h2>')
        parts.append(pill(f"/lessons/{nxt['slug']}/", nxt["title"]))
    else:
        parts.append('<h2 class="kicker">End of the map</h2>')
        parts.append(pill("/#curriculum", "Back to the curriculum"))
    if index > 0:
        prev = flat[index - 1][1]
        parts.append(
            f'<p class="prev-row"><a class="prev" href="/lessons/{prev["slug"]}/">Previous · {e(prev["title"])}</a></p>'
        )
    parts.append("</nav>")
    return "\n".join(parts)


def copy_optional(value: object, root: Path, dist: Path, slug: str, label: str) -> tuple[str | None, str | None]:
    if value is None or value == "":
        return None, None
    if not isinstance(value, str):
        raise VideoError(f"{slug}: {label} must be a string")
    value = value.strip()
    if value.startswith(("http://", "https://")):
        return value, None
    path = _local_path(value, root, slug, label)
    file = root / path
    if not file.is_file():
        return None, f"{slug}: {label} {value} was not found, so it was left off the page."
    dest = dist / path
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        shutil.copy2(file, dest)
    src = "/" + "/".join(quote(part) for part in path.parts)
    return src, None


def lesson_page(
    data: dict,
    flat: list[tuple[dict, dict]],
    index: int,
    embed: Embed,
    poster: str | None,
    captions: str | None,
) -> str:
    course = data["course"]
    series, lesson = flat[index]
    extra = []
    if index > 0:
        extra.append(f'<link rel="prev" href="{SITE}/lessons/{flat[index - 1][1]["slug"]}/">')
    if index + 1 < len(flat):
        extra.append(f'<link rel="next" href="{SITE}/lessons/{flat[index + 1][1]["slug"]}/">')
    body = f"""<article class="wrap lesson">
  <p class="kicker">{kicker_html(series, lesson)}</p>
  <h1>{e(lesson["title"])}</h1>
  <p class="summary">{e(lesson["description"])}</p>
  {player_html(lesson, embed, poster, captions)}
  {endcard(flat, index)}
</article>"""
    return document(
        title=f'{lesson["title"]} · {course["title"]}',
        description=lesson["description"],
        path=f'/lessons/{lesson["slug"]}/',
        body=body,
        author=course["author"],
        og_title=lesson["title"],
        extra_head="\n".join(extra),
    )


def not_found_page(author: str) -> str:
    body = f"""<article class="wrap lesson">
  <p class="kicker">404</p>
  <h1>That page is not on the map.</h1>
  <p class="summary">The curriculum is the whole site.</p>
  {pill("/#curriculum", "Back to the curriculum")}
</article>"""
    return document(
        title="Not found · swe2mle",
        description="That page is not on the swe2mle course map.",
        path="/404.html",
        body=body,
        author=author,
        og_title="swe2mle",
    )


def sitemap(paths: list[str]) -> str:
    urls = "\n".join(f"  <url><loc>{html.escape(SITE + path)}</loc></url>" for path in paths)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{urls}\n"
        "</urlset>\n"
    )


def build(data: dict, root: Path, dist: Path) -> list[str]:
    warnings: list[str] = []
    embeds: dict[str, Embed] = {}
    for lesson in data["lessons"]:
        embed = resolve_video(lesson.get("video"), root, lesson["slug"])
        embeds[lesson["slug"]] = embed
        if embed.warning:
            warnings.append(embed.warning)

    if dist.exists():
        shutil.rmtree(dist)
    dist.mkdir(parents=True)

    css = root / "css"
    if css.is_dir():
        shutil.copytree(css, dist / "css")
    assets = root / "assets"
    if assets.is_dir():
        shutil.copytree(assets, dist / "assets")
    cname = root / "CNAME"
    if cname.is_file():
        shutil.copy2(cname, dist / "CNAME")
    ico = root / "assets" / "favicon.ico"
    if ico.is_file():
        shutil.copy2(ico, dist / "favicon.ico")
    (dist / ".nojekyll").write_text("", encoding="utf-8")
    (dist / "robots.txt").write_text(
        "User-agent: *\nAllow: /\n\nSitemap: https://swe2mle.com/sitemap.xml\n",
        encoding="utf-8",
    )

    flat = ordered(data)
    posters: dict[str, str | None] = {}
    captions: dict[str, str | None] = {}
    for series, lesson in flat:
        embed = embeds[lesson["slug"]]
        if embed.kind == "file":
            source_rel = str(lesson["video"]).strip()
            source = root / source_rel
            dest = dist / source_rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            if not dest.exists():
                shutil.copy2(source, dest)
        poster, warning = copy_optional(lesson.get("poster"), root, dist, lesson["slug"], "poster")
        if warning:
            warnings.append(warning)
        caption, warning = copy_optional(lesson.get("captions"), root, dist, lesson["slug"], "captions")
        if warning:
            warnings.append(warning)
        posters[lesson["slug"]] = poster
        captions[lesson["slug"]] = caption

    (dist / "index.html").write_text(home_page(data, embeds), encoding="utf-8")
    paths = ["/"]
    for index, (series, lesson) in enumerate(flat):
        page = dist / "lessons" / lesson["slug"] / "index.html"
        page.parent.mkdir(parents=True, exist_ok=True)
        page.write_text(
            lesson_page(data, flat, index, embeds[lesson["slug"]], posters[lesson["slug"]], captions[lesson["slug"]]),
            encoding="utf-8",
        )
        paths.append(f"/lessons/{lesson['slug']}/")
    (dist / "404.html").write_text(not_found_page(data["course"]["author"]), encoding="utf-8")
    (dist / "sitemap.xml").write_text(sitemap(paths), encoding="utf-8")

    home = (dist / "index.html").read_text(encoding="utf-8")
    for lesson in data["lessons"]:
        if e(lesson["title"]) not in home:
            raise VideoError(f"home page is missing {lesson['title']}")
        if not (dist / "lessons" / lesson["slug"] / "index.html").is_file():
            raise VideoError(f"missing page for {lesson['slug']}")
    return warnings


def load(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"{path}: {exc}") from exc


class BuildTests(unittest.TestCase):
    def test_youtube_urls(self):
        cases = [
            "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "https://youtu.be/dQw4w9WgXcQ",
            "https://www.youtube.com/shorts/dQw4w9WgXcQ",
            "https://www.youtube.com/embed/dQw4w9WgXcQ",
        ]
        for url in cases:
            embed = resolve_video(url, Path("."), "slug")
            self.assertEqual(embed.kind, "youtube", url)
            self.assertEqual(embed.youtube_id, "dQw4w9WgXcQ")
        timed = resolve_video("https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=12", Path("."), "slug")
        self.assertEqual(timed.start, 12)

    def test_external_file_url(self):
        embed = resolve_video("https://cdn.example.com/a.mp4?sig=1&x=2", Path("."), "slug")
        self.assertEqual(embed.kind, "external")
        self.assertIn("&", embed.src or "")

    def test_missing_and_present_local_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            missing = resolve_video("videos/nope.mp4", root, "slug")
            self.assertEqual(missing.kind, "soon")
            self.assertIsNotNone(missing.warning)
            file = root / "videos" / "a.mp4"
            file.parent.mkdir()
            file.write_bytes(b"mp4")
            present = resolve_video("videos/a.mp4", root, "slug")
            self.assertEqual(present.kind, "file")
            self.assertEqual(present.src, "/videos/a.mp4")

    def test_rejects_escape_and_bad_youtube(self):
        with self.assertRaises(VideoError):
            resolve_video("../secret.mp4", Path("/tmp"), "slug")
        with self.assertRaises(VideoError):
            resolve_video("https://youtube.com/playlist?list=PL123", Path("."), "slug")
        with self.assertRaises(VideoError):
            resolve_video("javascript:alert(1)", Path("."), "slug")

    def test_site_renders_players(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "css").mkdir()
            (root / "css" / "site.css").write_text("body{}", encoding="utf-8")
            (root / "CNAME").write_text("swe2mle.com\n", encoding="utf-8")
            video = root / "videos" / "ready.mp4"
            video.parent.mkdir()
            video.write_bytes(b"mp4")
            data = {
                "course": {
                    "title": "swe2mle",
                    "tagline": "Animated machine learning tutorials for software engineers.",
                    "pitch": "Take a working software engineer all the way to a working ML engineer.",
                    "headline": "Software engineer to machine learning engineer",
                    "author": "Mitch Spano",
                    "viewingOrder": "Series 1 first.",
                },
                "series": [
                    {"id": "1", "short": "Foundations", "title": "Foundations", "blurb": "A question?"},
                    {
                        "id": "2",
                        "short": "Optimization",
                        "title": "Optimization",
                        "blurb": "Another?",
                        "note": "Needs Series 1.",
                    },
                ],
                "lessons": [
                    {
                        "slug": "s1e01-what-is-machine-learning",
                        "series": "1",
                        "episode": 1,
                        "title": "What is machine learning?",
                        "description": "Inputs & outputs.",
                        "video": None,
                    },
                    {
                        "slug": "s2e01-optimization",
                        "series": "2",
                        "episode": 1,
                        "part": "Constraints & duality",
                        "title": "Watch this",
                        "description": "A film.",
                        "video": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
                    },
                    {
                        "slug": "s2e02-local",
                        "series": "2",
                        "episode": 2,
                        "title": "Local file",
                        "description": "On disk.",
                        "video": "videos/ready.mp4",
                    },
                ],
            }
            warnings = build(data, root, root / "dist")
            self.assertEqual(warnings, [])
            home = (root / "dist" / "index.html").read_text(encoding="utf-8")
            self.assertIn("Constraints &amp; duality", home)
            self.assertNotIn("Constraints & duality", home)
            soon = (root / "dist" / "lessons" / "s1e01-what-is-machine-learning" / "index.html").read_text(encoding="utf-8")
            self.assertIn("Inputs &amp; outputs.", soon)
            self.assertNotIn("Inputs & outputs.", soon)
            self.assertIn("Coming soon", soon)
            self.assertNotIn("<iframe", soon)
            self.assertIn("Up next", soon)
            watch = (root / "dist" / "lessons" / "s2e01-optimization" / "index.html").read_text(encoding="utf-8")
            self.assertIn("https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ?rel=0", watch)
            self.assertIn("Watch this", watch)
            local = (root / "dist" / "lessons" / "s2e02-local" / "index.html").read_text(encoding="utf-8")
            self.assertIn('src="/videos/ready.mp4"', local)
            self.assertTrue((root / "dist" / "videos" / "ready.mp4").is_file())
            self.assertEqual((root / "dist" / "CNAME").read_text(encoding="utf-8").strip(), "swe2mle.com")
            self.assertIn("End of the map", local)
            self.assertIn(">Watch<", home)
            self.assertIn("Coming soon", home)


def run_tests() -> bool:
    result = unittest.TextTestRunner(verbosity=1).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(BuildTests)
    )
    return result.wasSuccessful()


def main() -> int:
    if not run_tests():
        return 1
    data_path = ROOT / "data" / "lessons.json"
    if not data_path.is_file():
        print(f"missing {data_path}", file=sys.stderr)
        return 1
    data = load(data_path)
    errors = validate(data)
    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        return 1
    missing = [rel for rel in REQUIRED if not (ROOT / rel).is_file()]
    if missing:
        print("missing files: " + ", ".join(missing), file=sys.stderr)
        return 1
    cname = (ROOT / "CNAME").read_text(encoding="utf-8").strip()
    if cname != "swe2mle.com":
        print(f"CNAME must contain swe2mle.com, found {cname!r}", file=sys.stderr)
        return 1
    try:
        warnings = build(data, ROOT, DIST)
    except VideoError as exc:
        print(exc, file=sys.stderr)
        return 1
    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)
    ready = sum(1 for lesson in data["lessons"] if lesson.get("video"))
    print(f"Built {len(data['lessons'])} lessons ({ready} with a video set) into dist/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
