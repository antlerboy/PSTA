#!/usr/bin/env python3
"""Fail the release build when public-site quality or migration checks regress."""
from __future__ import annotations

import re
import json
import sys
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree
from practice_audit import approved_sources, cleared_external_legacy_links


ROOT = Path(sys.argv[1] if len(sys.argv) > 1 else "deploy").resolve()
DOMAIN = "https://www.publicservicetransformation.org"


class PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.lang = ""
        self.title_parts: list[str] = []
        self.in_title = False
        self.description = ""
        self.robots = ""
        self.canonical = ""
        self.h1_count = 0
        self.main_count = 0
        self.ids: set[str] = set()
        self.duplicate_ids: set[str] = set()
        self.links: list[tuple[str, str, str]] = []
        self.assets: list[str] = []
        self.images_without_alt = 0
        self.site_nav = False
        self.nav_toggle = False

    @staticmethod
    def attrs_dict(attrs: list[tuple[str, str | None]]) -> dict[str, str]:
        return {key.lower(): value or "" for key, value in attrs}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        values = self.attrs_dict(attrs)
        if tag == "html":
            self.lang = values.get("lang", "")
        if tag == "title":
            self.in_title = True
        if tag == "meta":
            name = values.get("name", "").lower()
            if name == "description":
                self.description = values.get("content", "")
            elif name == "robots":
                self.robots = values.get("content", "")
        if tag == "link":
            rel = set(values.get("rel", "").lower().split())
            if "canonical" in rel:
                self.canonical = values.get("href", "")
            if rel.intersection({"stylesheet", "icon"}) and values.get("href"):
                self.assets.append(values["href"])
        if tag == "h1":
            self.h1_count += 1
        if tag == "main":
            self.main_count += 1
        element_id = values.get("id")
        if element_id:
            if element_id in self.ids:
                self.duplicate_ids.add(element_id)
            self.ids.add(element_id)
        classes = set(values.get("class", "").split())
        if "site-nav" in classes:
            self.site_nav = True
        if "nav-toggle" in classes:
            self.nav_toggle = True
        if tag == "a":
            self.links.append((values.get("href", ""), values.get("target", ""), values.get("rel", "")))
        if tag == "img":
            if "alt" not in values:
                self.images_without_alt += 1
            if values.get("src"):
                self.assets.append(values["src"])
        if tag == "script" and values.get("src"):
            self.assets.append(values["src"])

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self.in_title = False

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)

    @property
    def title(self) -> str:
        return "".join(self.title_parts).strip()


def route_for(page: Path) -> str:
    rel = page.relative_to(ROOT).as_posix()
    return "/" if rel == "index.html" else "/" + rel.removesuffix("index.html")


def internal_target(raw: str, current_page: Path) -> tuple[Path, str] | None:
    if not raw or raw.startswith(("mailto:", "tel:", "javascript:", "data:")):
        return None
    parsed = urlsplit(raw)
    if parsed.scheme in {"http", "https"}:
        if f"{parsed.scheme}://{parsed.netloc}" != DOMAIN:
            return None
        path = parsed.path
    elif parsed.scheme or parsed.netloc:
        return None
    else:
        path = parsed.path
    fragment = unquote(parsed.fragment)
    if not path:
        return current_page, fragment
    path = unquote(path)
    if path.startswith("/"):
        relative = path.lstrip("/")
    else:
        relative = (current_page.parent.relative_to(ROOT) / path).as_posix()
    candidate = (ROOT / relative).resolve()
    if ROOT != candidate and ROOT not in candidate.parents:
        return None
    if path.endswith("/") or candidate.is_dir():
        candidate = candidate / "index.html"
    elif not candidate.suffix:
        candidate = candidate / "index.html"
    return candidate, fragment


def parse_page(path: Path) -> PageParser:
    parser = PageParser()
    parser.feed(path.read_text(encoding="utf-8", errors="ignore"))
    return parser


def main() -> None:
    if not ROOT.exists():
        raise SystemExit(f"Build root does not exist: {ROOT}")
    failures: list[str] = []
    html_paths = sorted(ROOT.rglob("*.html"))
    parsed: dict[Path, PageParser] = {path: parse_page(path) for path in html_paths}
    approved_library_sources = approved_sources(ROOT)

    if len(list(ROOT.rglob("index.html"))) < 55:
        failures.append("fewer than 55 routed pages were produced")

    banned_copy = re.compile(
        r"before public launch|pre-launch|included in this test build|migration plan|until that work is complete|approved documents required before launch",
        re.I,
    )
    for path, page in parsed.items():
        rel = path.relative_to(ROOT).as_posix()
        markup = path.read_text(encoding="utf-8", errors="ignore")
        non_indexable = "noindex" in page.robots.lower()
        if re.search(r'(?:href|src)="/PSTA/', markup):
            failures.append(f"{rel}: old /PSTA/ asset or route prefix remains")
        if "https://github.com/antlerboy/issues/2" in markup:
            failures.append(f"{rel}: feedback URL was damaged by the domain switch")
        if banned_copy.search(markup):
            failures.append(f"{rel}: pre-release or migration-note copy remains public")
        if "wp-content/" in markup:
            if not rel.startswith('community/practice/') or not cleared_external_legacy_links(page.assets, page.links, approved_library_sources):
                failures.append(f"{rel}: depends on a legacy WordPress asset or uncleared legacy source")
        if not page.lang:
            failures.append(f"{rel}: html language is missing")
        if not page.title:
            failures.append(f"{rel}: title is missing")
        if page.duplicate_ids:
            failures.append(f"{rel}: duplicate IDs: {', '.join(sorted(page.duplicate_ids))}")
        if page.images_without_alt:
            failures.append(f"{rel}: {page.images_without_alt} image(s) lack alt attributes")
        for href, target, rel_value in page.links:
            if target.lower() == "_blank":
                rel_values = set(rel_value.lower().split())
                if not {"noopener", "noreferrer"}.issubset(rel_values):
                    failures.append(f"{rel}: target=_blank link lacks noopener and noreferrer: {href}")
            target_info = internal_target(href, path)
            if target_info is None:
                continue
            target_path, fragment = target_info
            if not target_path.exists():
                failures.append(f"{rel}: broken internal link: {href}")
                continue
            if fragment and target_path.suffix.lower() == ".html":
                target_page = parsed.get(target_path) or parse_page(target_path)
                if fragment not in target_page.ids:
                    failures.append(f"{rel}: missing fragment target in {href}")
        for source in page.assets:
            target_info = internal_target(source, path)
            if target_info and not target_info[0].exists():
                failures.append(f"{rel}: missing asset: {source}")

        if non_indexable:
            continue
        if page.robots.lower().replace(" ", "") != "index,follow":
            failures.append(f"{rel}: public page is not explicitly index, follow")
        if not page.description:
            failures.append(f"{rel}: meta description is missing")
        if page.h1_count != 1:
            failures.append(f"{rel}: expected one H1, found {page.h1_count}")
        if page.main_count != 1:
            failures.append(f"{rel}: expected one main element, found {page.main_count}")
        if not page.canonical.startswith(DOMAIN):
            failures.append(f"{rel}: production canonical is missing")
        if page.site_nav and not page.nav_toggle:
            failures.append(f"{rel}: responsive navigation toggle is missing")

    required = [
        "index.html",
        "programmes/national-commissioning-academy/index.html",
        "programmes/commissioning-simulation/index.html",
        "programmes/commissioning-ten-step-introduction/index.html",
        "commissioning-academy/testimonials/index.html",
        "policies/index.html",
        "accessibility/index.html",
        "assets/img/psta-logo-official.svg",
        "assets/img/psta-logo-web.jpg",
        "news/feed.xml",
        "CNAME",
    ]
    for rel in required:
        target = ROOT / rel
        if not target.exists() or (target.is_file() and target.stat().st_size == 0):
            failures.append(f"required release file is missing or empty: {rel}")

    cname = ROOT / "CNAME"
    if cname.exists() and cname.read_text(encoding="ascii", errors="ignore").strip() != "www.publicservicetransformation.org":
        failures.append("CNAME does not contain the production host")
    robots = (ROOT / "robots.txt").read_text(encoding="utf-8", errors="ignore") if (ROOT / "robots.txt").exists() else ""
    if "Allow: /" not in robots or "Disallow: /" in robots or f"Sitemap: {DOMAIN}/sitemap.xml" not in robots:
        failures.append("robots.txt does not allow crawling and advertise the sitemap")

    sitemap = ROOT / "sitemap.xml"
    if not sitemap.exists():
        failures.append("sitemap.xml is missing")
    else:
        try:
            tree = ElementTree.parse(sitemap)
            locations = [node.text or "" for node in tree.findall("{http://www.sitemaps.org/schemas/sitemap/0.9}url/{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
            if len(locations) < 30:
                failures.append(f"sitemap has only {len(locations)} public URLs")
            if any(not url.startswith(DOMAIN) for url in locations):
                failures.append("sitemap contains a non-production URL")
        except ElementTree.ParseError as exc:
            failures.append(f"sitemap.xml is invalid XML: {exc}")

    home = (ROOT / "index.html").read_text(encoding="utf-8", errors="ignore")
    positioning = 'Capability building for people trying to achieve better outcomes in complex systems – commissioning, leading, and systems change for citizens and communities.'
    if f'<p class="academy-standfirst">{positioning}</p>' not in home:
        failures.append('the owner-approved capability-building positioning is missing from the homepage')
    if 'Training for people who commission, run, and change public services.' in home:
        failures.append('the superseded training-only positioning has returned')
    if 'href="/in-house/">Bespoke</a>' not in home:
        failures.append('the bespoke programme navigation label has regressed')
    for route in ('index.html', 'in-house/index.html', 'programmes/index.html'):
        page_copy = (ROOT / route).read_text(encoding='utf-8')
        if re.search(r'>[^<]*\bin-house\b', page_copy, re.I):
            failures.append(f'{route}: use bespoke for the public programme wording')
    formal_name = "The Public Service Transformation Academy"
    for tag in ("h1", "title"):
        match = re.search(fr"<{tag}\b[^>]*>(.*?)</{tag}>", home, re.S)
        if not match or match[1].strip() != formal_name:
            failures.append(f"Home {tag} must use the full Academy name, including The")
    visitor_styles = (ROOT / "assets/css/visitor-edition.css").read_text(encoding="utf-8")
    if re.search(r"(?<![-\w])serif\b|Georgia|Times New Roman", visitor_styles, re.I):
        failures.append("Use the Academy sans-serif typeface in the public prospectus")
    if re.search(r"#[0-9a-f]{3,8}\b", visitor_styles, re.I):
        failures.append("Use the Academy colour variables in the public prospectus")
    nca = (ROOT / "programmes/national-commissioning-academy/index.html").read_text(encoding="utf-8", errors="ignore")
    evidence = (ROOT / "commissioning-academy/testimonials/index.html").read_text(encoding="utf-8", errors="ignore")
    for text, label in [
        ("Applications are open for January 2027", "home-page application message"),
        ("Read participants’ accounts", "home-page proof link"),
        ("more than 2,500", "graduate evidence"),
    ]:
        if text not in home:
            failures.append(f"missing {label}")
    for text, label in [
        ("£2,490", "current National Commissioning Academy price"),
        ("Apply or ask a question", "National Commissioning Academy action"),
        ("January 2027", "current Academy start"),
        ("Exact dates and the full timetable are to be confirmed.", "Academy timetable awaiting confirmation"),
    ]:
        if text not in nca:
            failures.append(f"missing {label}")
    for name in ("Gareth Symonds", "Linda Uren", "Damian Roberts", "Tom Woodcock"):
        if name not in evidence:
            failures.append(f"participant evidence missing: {name}")

    all_text = "\n".join(path.read_text(encoding="utf-8", errors="ignore") for path in ROOT.rglob("*") if path.is_file() and path.suffix.lower() in {".html", ".css", ".js", ".xml", ".txt", ".json"})
    # Check rendered copy, metadata, feeds, and encoded enquiry subjects together.
    decoded_text = unquote(all_text)
    for stale in ('10 November', 'May 2027', 'November 2026 cohort', 'November 2026 to', 'Academy November 2026'):
        if stale in decoded_text:
            failures.append(f"superseded Academy recruitment date remains: {stale}")
    webinar = (ROOT / 'news/outcomes-commissioning-islington-webinar/index.html').read_text(encoding='utf-8')
    if 'Wednesday 4 November 2026, 13:30-14:30 GMT' not in webinar:
        failures.append('the Islington webinar public date or time has changed')
    if 'islington-webinar-invitation' in nca or 'PSTA_ISLINGTON_WEBINAR' in nca:
        failures.append('the removed Islington webinar panel has returned to the Academy page')
    if 'https://us06web.zoom.us/meeting/register/K8AM-rMiSHGRfmltxyYN_w' not in webinar:
        failures.append('the Islington webinar Zoom registration link is missing')
    contract = (ROOT / 'programmes/contract-management-development/index.html').read_text(encoding='utf-8')
    for required in ('Enquire about availability', 'Wednesday 11 November 2026', '£1,350 plus VAT', '£8,950 excluding VAT', 'tel:+447701049836', 'mailto:sarah.johnston@publicservicetransformation.org'):
        if required not in contract:
            failures.append('contract management update missing: ' + required)
    if 'Applications are open. The programme launches on' in contract:
        failures.append('the past contract management intake is still advertised as forthcoming')
    if "https://github.com/antlerboy/PSTA/issues/2" not in all_text:
        failures.append("website feedback URL is missing")
    if "PSTA accessible navigation state" not in all_text:
        failures.append("accessible mobile-navigation state handling is missing")
    if "http://eepurl.com" in all_text:
        failures.append("newsletter links still use insecure HTTP")
    # Check the visible selection, which may have replaced expired primary items.
    latest = json.loads((ROOT / 'assets/data/latest.json').read_text(encoding='utf-8'))['selected']
    grid = re.search(r'<div class="psta-latest-grid" data-latest-grid>(.*?)</div>', home, re.S)
    if not grid or len(re.findall(r'<article\b', grid.group(1))) != 3:
        failures.append('the latest panel must visibly contain exactly three items')
    visible = grid.group(1) if grid else ''
    for item in latest:
        if f'href="{escape(item["href"], quote=True)}"' not in visible:
            failures.append(f"selected latest item missing from homepage: {item['href']}")
    for stale in ('What moved from the former site', 'It does not collect personal information merely because you visit it', 'more than 1,500 senior decision-makers'):
        if stale in all_text:
            failures.append(f"superseded public copy remains: {stale}")
    # Check the source announcement too: rendered corrections do not fix editorial queues.
    announcement = Path(__file__).resolve().parents[1] / 'content/news/2026-08-10-national-commissioning-academy-september-2026.md'
    if any(date in announcement.read_text(encoding='utf-8') for date in ('February 2027', 'May 2027', '10 November')):
        failures.append('the Academy news source still has a superseded timetable')
    if "</dl><a" in (ROOT / "programmes/commissioning-simulation/index.html").read_text(encoding="utf-8", errors="ignore")[:2000]:
        failures.append("commissioning simulation still contains the truncated page fragment")

    if failures:
        unique = list(dict.fromkeys(failures))
        raise SystemExit("Public-site audit failed:\n- " + "\n- ".join(unique))
    public_count = sum("noindex" not in page.robots.lower() for page in parsed.values())
    print(f"Public-site audit passed: {len(html_paths)} HTML files, {public_count} indexable pages, all internal links valid")


if __name__ == "__main__":
    main()
