# -*- coding: utf-8 -*-
"""补抓看板悬停卡要用的封面与简介。

AniList GraphQL 一次可查多部（id_in），按 25 部一批取，节省请求。
输出 data/anime_media.json：{ "154587": {"c": 封面地址, "d": 简介} }

简介为 AniList 原文（英文），只取前 320 字，避免页面体积膨胀。
"""
import json
import time
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "data" / "anime_2023_2026.csv"
OUT = ROOT / "data" / "anime_media.json"

API = "https://graphql.anilist.co"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
QUERY = """
query ($ids: [Int]) {
  Page(page: 1, perPage: 50) {
    media(id_in: $ids, type: ANIME) {
      id
      coverImage { large extraLarge }
      description(asHtml: false)
    }
  }
}
"""
DESC_MAX = 320
CHUNK = 25


def fetch(ids):
    body = json.dumps({"query": QUERY, "variables": {"ids": ids}}).encode()
    req = urllib.request.Request(
        API, data=body,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": UA,
            "Origin": "https://anilist.co",
            "Referer": "https://anilist.co/",
        },
    )
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)["data"]["Page"]["media"]


def clean(text):
    """去掉剧透标记与多余空白，截断到固定长度（按句子边界收口）。"""
    if not text:
        return ""
    t = text.replace("~!", "").replace("!~", "")
    t = " ".join(t.split())
    if len(t) <= DESC_MAX:
        return t
    cut = t[:DESC_MAX]
    for sep in ("。", ". ", "! ", "? "):
        i = cut.rfind(sep)
        if i > DESC_MAX * 0.6:
            return cut[:i + len(sep)].strip()
    return cut.rstrip() + "…"


def main():
    df = pd.read_csv(CSV, encoding="utf-8-sig")
    ids = [int(x) for x in df["AniListID"].dropna().tolist()]
    print(f"待抓取 {len(ids)} 部")

    media = {}
    if OUT.exists():
        media = json.loads(OUT.read_text(encoding="utf-8"))
        print(f"已有缓存 {len(media)} 条，只补缺")

    todo = [i for i in ids if str(i) not in media]
    for n in range(0, len(todo), CHUNK):
        part = todo[n:n + CHUNK]
        for attempt in range(3):
            try:
                rows = fetch(part)
                break
            except Exception as e:
                print(f"  批次 {n // CHUNK + 1} 第 {attempt + 1} 次失败：{type(e).__name__} {e}")
                time.sleep(3 * (attempt + 1))
        else:
            print(f"  批次 {n // CHUNK + 1} 放弃")
            continue

        for m in rows:
            ci = m.get("coverImage") or {}
            media[str(m["id"])] = {
                "c": ci.get("extraLarge") or ci.get("large") or "",
                "d": clean(m.get("description")),
            }
        print(f"  批次 {n // CHUNK + 1}/{(len(todo) - 1) // CHUNK + 1}：+{len(rows)}，累计 {len(media)}")
        time.sleep(1.5)

    OUT.write_text(json.dumps(media, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    have_c = sum(1 for v in media.values() if v["c"])
    have_d = sum(1 for v in media.values() if v["d"])
    print(f"完成：{len(media)} 条，封面 {have_c}，简介 {have_d}，文件 {OUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
