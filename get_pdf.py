"""Render the resume to PDF with headless Chromium (Playwright).

Produces two files named after the profile name in data/resume.toml:

  <Name>-Resume.pdf      visual two-column layout (the site's print stylesheet)
  <Name>-Resume-ATS.pdf  plain single-column layout from /ats/

By default the script serves a local Hugo build (``public/``) on a free port, so
the PDFs always match the commit being built. ``--base-url`` (or the
``RESUME_URL`` environment variable) renders a running site instead, e.g.
``hugo server`` or production.

Each PDF is checked after rendering: the page loaded with HTTP 200, it fits the
page limit, and its text layer contains the name, the email and (almost) every
word on the page, which catches ligature or letter-spacing damage.

Usage:
  hugo --minify && python get_pdf.py                  # build, then render public/
  python get_pdf.py --base-url http://localhost:1313  # against hugo server
  python get_pdf.py --channel chrome                  # use installed Google Chrome
"""

from __future__ import annotations

import argparse
import functools
import http.server
import io
import os
import re
import subprocess
import sys
import threading
import tomllib
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import Browser, Request, Route, sync_playwright
from pypdf import PdfReader, PdfWriter

ROOT = Path(__file__).resolve().parent
WORD = re.compile(r"[A-Za-z]{4,}")


# --------------------------------------------------------------------------- config


def load_profile() -> dict:
    with open(ROOT / "data" / "resume.toml", "rb") as f:
        resume = tomllib.load(f)
    name = resume["profile"]["name"].strip()
    email = next(
        (c["url"].removeprefix("mailto:") for c in resume["contact"]["list"] if c["url"].startswith("mailto:")),
        "",
    )
    skills = [s["title"] for s in resume.get("skills", {}).get("list", [])]
    return {
        "name": name,
        "email": email,
        "tagline": resume["profile"].get("tagline", ""),
        "keywords": ", ".join(skills),
        "basename": re.sub(r"\s+", "-", name) + "-Resume",
    }


def build_date() -> datetime:
    """Fixed PDF dates: SOURCE_DATE_EPOCH, else the last commit, else now."""
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    if not epoch:
        try:
            epoch = subprocess.run(
                ["git", "log", "-1", "--format=%ct"], cwd=ROOT, capture_output=True, text=True, check=True
            ).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            epoch = ""
    return datetime.fromtimestamp(int(epoch), timezone.utc) if epoch else datetime.now(timezone.utc)


# --------------------------------------------------------------------------- serving


@contextmanager
def serve_directory(directory: Path):
    """Serve a built site on 127.0.0.1 with a free port for the duration of the block."""
    if not (directory / "index.html").is_file():
        sys.exit(f"error: {directory}/index.html not found - run `hugo --minify` first")

    class QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):  # keep CI logs readable
            pass

    handler = functools.partial(QuietHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/"
    finally:
        server.shutdown()


def normalise_url(url: str) -> str:
    host = urlparse(url if "://" in url else f"https://{url}").hostname or ""
    if "://" not in url:
        url = f"https://{url}"
    if url.startswith("http://") and host not in ("localhost", "127.0.0.1"):
        url = "https://" + url.removeprefix("http://")
    return url.rstrip("/") + "/"


# --------------------------------------------------------------------------- rendering


def render(browser: Browser, url: str, out: Path, profile: dict, title: str, max_pages: int, when: datetime) -> None:
    origin = urlparse(url).netloc
    page = browser.new_page()

    # Only load the site itself: no analytics, no third-party scripts.
    def only_same_origin(route: Route, request: Request) -> None:
        if urlparse(request.url).netloc == origin or request.url.startswith("data:"):
            route.continue_()
        else:
            route.abort()

    page.route("**/*", only_same_origin)
    page.emulate_media(media="print", color_scheme="light")

    response = page.goto(url, wait_until="load", timeout=60_000)
    if response is None or not response.ok:
        status = response.status if response else "no response"
        sys.exit(f"error: {url} returned {status}")
    page.evaluate("document.fonts.ready")
    heading = page.locator("h1").first.inner_text(timeout=10_000)
    if profile["name"].lower() not in heading.lower():
        sys.exit(f"error: {url} h1 is {heading!r}, expected the profile name")

    page_words = set(WORD.findall(page.locator("body").inner_text()))

    pdf_bytes = page.pdf(
        prefer_css_page_size=True,  # size and margins come from @page in the CSS
        print_background=True,
        tagged=True,  # structure tree: reading order for screen readers and parsers
        outline=True,  # bookmarks from headings
    )
    page.close()

    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(pdf_bytes)))
    stamp = when.strftime("D:%Y%m%d%H%M%S+00'00'")
    writer.add_metadata(
        {
            "/Title": title,
            "/Author": profile["name"],
            "/Subject": profile["tagline"],
            "/Keywords": profile["keywords"],
            "/Creator": "auto-resume (Hugo + Playwright)",
            "/CreationDate": stamp,
            "/ModDate": stamp,
        }
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        writer.write(f)

    verify(out, profile, page_words, max_pages)


def verify(path: Path, profile: dict, page_words: set[str], max_pages: int) -> None:
    reader = PdfReader(path)
    pages = len(reader.pages)
    text = "\n".join(p.extract_text() or "" for p in reader.pages)
    pdf_words = set(WORD.findall(text))

    problems = []
    if pages > max_pages:
        problems.append(f"{pages} pages (limit {max_pages})")
    for needle in (profile["name"], profile["email"]):
        if needle and needle.lower() not in text.lower():
            problems.append(f"text layer is missing {needle!r}")
    missing = sorted(page_words - pdf_words)
    coverage = 1 - len(missing) / max(len(page_words), 1)
    if coverage < 0.98:
        problems.append(f"only {coverage:.0%} of page words found in the PDF text, e.g. {missing[:8]}")

    print(f"{path.name}: {pages} page(s), {path.stat().st_size // 1024} KB, text coverage {coverage:.1%}")
    if problems:
        sys.exit(f"error: {path.name}: " + "; ".join(problems))


# --------------------------------------------------------------------------- main


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--base-url", default=os.environ.get("RESUME_URL"), help="render a running site instead of --site-dir")
    parser.add_argument("--site-dir", type=Path, default=ROOT / "public", help="built site to serve (default: public/)")
    parser.add_argument("--out", type=Path, default=ROOT / "static" / "pdf", help="output directory (default: static/pdf/)")
    parser.add_argument("--channel", default=os.environ.get("PLAYWRIGHT_CHANNEL"), help="browser channel, e.g. 'chrome'")
    parser.add_argument("--max-pages", type=int, default=3, help="page limit for the visual PDF")
    parser.add_argument("--max-pages-ats", type=int, default=4, help="page limit for the ATS PDF")
    args = parser.parse_args()

    profile = load_profile()
    when = build_date()
    visual = args.out / f"{profile['basename']}.pdf"
    ats = args.out / f"{profile['basename']}-ATS.pdf"

    @contextmanager
    def site():
        if args.base_url:
            yield normalise_url(args.base_url)
        else:
            with serve_directory(args.site_dir) as url:
                yield url

    with site() as base, sync_playwright() as p:
        print(f"Rendering from {base}")
        browser = p.chromium.launch(channel=args.channel) if args.channel else p.chromium.launch()
        try:
            render(browser, base, visual, profile, f"{profile['name']} – Resume", args.max_pages, when)
            render(browser, f"{base}ats/", ats, profile, f"{profile['name']} – Resume (ATS)", args.max_pages_ats, when)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
