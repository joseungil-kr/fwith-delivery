#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sitemap_split.py — public/sitemap.xml 을 코어 + 200 URL 단위 하위 사이트맵 + 인덱스로 바꾼다.

배경: 1,300~1,600 URL 을 한 파일로 한꺼번에 넘기면 구글이 '발견됨 – 색인 생성 안 됨'
상태로 오래 세워 둔다. 코어(홈·섹션 허브·주요 대학병원·대형 장례식장)를 작은 파일로
먼저 넘기고 나머지는 잘게 쪼개 크롤이 단계적으로 붙게 한다.

사용: hugo 빌드 후 `python3 tools/sitemap_split.py public`
"""
import os
import re
import sys
import urllib.parse

CORE_MAX = 100   # 코어 파일 URL 상한
CHUNK = 200      # 하위 사이트맵당 URL 수

# 주요 대학병원·대형 병원 장례식장 (코어 우선 대상)
MAJOR = (
    "대학교병원", "대학병원", "의료원", "세브란스", "아산", "삼성서울", "서울대",
    "고려대", "경희", "한양대", "중앙대", "순천향", "인하대", "아주대", "이대",
    "건국대", "동국대", "연세대", "부산대", "경북대", "전남대", "전북대",
    "충남대", "충북대", "울산대", "강원대", "제주대", "국립중앙의료원",
    "보라매", "서울의료원", "상주제일",
)


def path_of(loc):
    return urllib.parse.unquote(urllib.parse.urlparse(loc).path)


def main(public_dir):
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

    base = "https://" + urllib.parse.urlparse(entries[0][0]).netloc

    def structural(p):
        """홈·섹션 허브·가이드·정책 페이지·서울 지역 허브."""
        if p == "/":
            return True
        if p in ("/funeral/", "/area/", "/guide/", "/page/"):
            return True
        if p.startswith("/guide/") or p.startswith("/page/"):
            return True
        if p.startswith("/area/") and p.count("/") == 3 and "/서울/" in p:
            return True
        return False

    def major_facility(p):
        return p.startswith("/funeral/") and p.rstrip("/") != "/funeral" and any(k in p for k in MAJOR)

    core, rest = [], []
    taken = set()
    # 1차: 구조 페이지를 먼저 코어에 넣는다.
    for loc, blk in entries:
        p = path_of(loc)
        if len(core) < CORE_MAX and structural(p):
            core.append(blk)
            taken.add(blk)
    # 2차: 남은 자리에 주요 대학병원·대형 장례식장을 채운다.
    for loc, blk in entries:
        p = path_of(loc)
        if len(core) >= CORE_MAX:
            break
        if blk not in taken and major_facility(p):
            core.append(blk)
            taken.add(blk)
    # 3차: 나머지
    for loc, blk in entries:
        if blk not in taken:
            rest.append(blk)

    lastmods = re.findall(r"<lastmod>(.*?)</lastmod>", xml)
    lastmod = max(lastmods)[:10] if lastmods else ""

    def urlset(items):
        return ('<?xml version="1.0" encoding="utf-8" standalone="yes"?>'
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                + "".join(items) + "</urlset>")

    written = ["sitemap-core.xml"]
    with open(os.path.join(public_dir, "sitemap-core.xml"), "w", encoding="utf-8") as fh:
        fh.write(urlset(core))

    for n, start in enumerate(range(0, len(rest), CHUNK), 1):
        name = "sitemap-%02d.xml" % n
        written.append(name)
        with open(os.path.join(public_dir, name), "w", encoding="utf-8") as fh:
            fh.write(urlset(rest[start:start + CHUNK]))

    parts = ['<?xml version="1.0" encoding="utf-8" standalone="yes"?>',
             '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for name in written:
        loc = "%s/%s" % (base, name)
        stamp = "<lastmod>%s</lastmod>" % lastmod if lastmod else ""
        parts.append("<sitemap><loc>%s</loc>%s</sitemap>" % (loc, stamp))
    parts.append("</sitemapindex>")
    with open(src, "w", encoding="utf-8") as fh:
        fh.write("".join(parts))

    total = len(core) + len(rest)
    print("sitemap_split: total %d -> core %d + %d parts x %d (%s)"
          % (total, len(core), len(written) - 1, CHUNK, ", ".join(written)))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "public")
