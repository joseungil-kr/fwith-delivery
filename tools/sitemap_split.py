#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sitemap_split.py — 200 URL 시드 원칙에 맞춰 sitemap.xml 과 meta robots 를 정리한다.

배경: 1,300개가 넘는 URL 을 한꺼번에 index 로 열어 두면 구글이 '발견됨 – 색인 생성 안 됨'
상태로 오래 세워 둔다. data/core_urls.json 에 정한 핵심 <200 URL(허브·가이드·정책·시도 허브·
서울 시군구 허브·주요 대학병원/대형 장례식장)만 index 로 두고,
- 나머지 페이지의 <meta name="robots"> 는 noindex,follow 로 바꾸고
- sitemap.xml 에는 핵심 URL 만 남긴다.

사용: hugo 빌드 후 `python3 tools/sitemap_split.py public`
"""
import json
import os
import re
import sys
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CORE_FILE = os.path.join(ROOT, "data", "core_urls.json")

ROBOTS_RE = re.compile(r'<meta[^>]*name=["\']?robots["\']?[^>]*>', re.I)


def path_of(loc):
    return urllib.parse.unquote(urllib.parse.urlparse(loc).path)


def patch_robots(public_dir, core_paths):
    changed = 0
    for dirpath, _dirs, files in os.walk(public_dir):
        for name in files:
            if name != "index.html":
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, public_dir).replace(os.sep, "/")
            url_path = "/" + rel[: -len("index.html")]
            is_core = url_path in core_paths
            tag = ('<meta name="robots" content="%s">'
                   % ("index,follow,max-image-preview:large" if is_core else "noindex,follow"))
            with open(full, encoding="utf-8") as fh:
                html = fh.read()
            if ROBOTS_RE.search(html):
                new_html = ROBOTS_RE.sub(tag, html, count=1)
            elif '<link rel="canonical"' in html:
                new_html = html.replace('<link rel="canonical"', tag + '<link rel="canonical"', 1)
            else:
                new_html = html.replace("</head>", tag + "</head>", 1)
            if new_html != html:
                with open(full, "w", encoding="utf-8") as fh:
                    fh.write(new_html)
                changed += 1
    return changed


def main(public_dir):
    with open(CORE_FILE, encoding="utf-8") as fh:
        core = json.load(fh)
    core_paths = set(core["paths"])

    src = os.path.join(public_dir, "sitemap.xml")
    with open(src, encoding="utf-8") as fh:
        xml = fh.read()

    blocks = re.findall(r"<url>.*?</url>", xml, re.S)
    if not blocks:
        raise SystemExit("sitemap_split: no <url> element in %s" % src)

    entries = []
    for blk in blocks:
        m = re.search(r"<loc>(.*?)</loc>", blk)
        if m:
            entries.append((m.group(1), blk))

    kept = [blk for loc, blk in entries if path_of(loc) in core_paths]
    found = {path_of(loc) for loc, _ in entries}
    missing = sorted(core_paths - found)

    out = ('<?xml version="1.0" encoding="utf-8" standalone="yes"?>'
           '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
           + "".join(kept) + "</urlset>")
    with open(src, "w", encoding="utf-8") as fh:
        fh.write(out)

    changed = patch_robots(public_dir, core_paths)

    print("sitemap_split: total %d -> index %d, noindex %d (html patched %d)%s"
          % (len(entries), len(kept), len(entries) - len(kept), changed,
             ", missing core %d" % len(missing) if missing else ""))
    if missing:
        print("sitemap_split: core paths not in sitemap: %s" % ", ".join(missing[:10]))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "public")
