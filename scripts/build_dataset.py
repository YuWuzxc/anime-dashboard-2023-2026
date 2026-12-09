# -*- coding: utf-8 -*-
"""
build_dataset.py —— 合并 AniList + B 站，产出规范化数据集

流程
----
1. load()     读 data/anilist_raw.json，按「日本产 + 非成人」过滤；读 B 站缓存
2. main()     逐条组装 23 个字段：评分换算、题材英译中、公司列表、中文名回退
3. 匹配校验   B 站中文名与日文原名的季数不一致时丢弃该匹配，避免第二季错配到第一季
4. 输出       data/anime_2023_2026.csv（给人和图表用）+ .json（给看板内联用）

注意：CSV 用 utf-8-sig 编码，Excel 双击打开不乱码。
"""
import json, os, re
import pandas as pd
from opencc import OpenCC

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(BASE, "data")

CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
ROMAN = {"Ⅱ": 2, "Ⅲ": 3, "Ⅳ": 4, "Ⅴ": 5, "I": 1, "V": 5}


def _num(tok):
    if tok is None:
        return None
    if tok.isdigit():
        return int(tok)
    return CN_NUM.get(tok) or ROMAN.get(tok)


def season_num_jp(title):
    t = title or ""
    for pat in (r"第([0-9一二三四五六七八九十]+)[期季]", r"[Ss]eason\s*([0-9]+)",
                r"([0-9]+)(?:st|nd|rd|th)\s*[Ss]eason", r"Part\s*([0-9]+)",
                r"SEASON\s*([0-9]+)", r"([ⅡⅢⅣⅤ])\s*$"):
        m = re.search(pat, t)
        if m:
            return _num(m.group(1))
    return None


def season_num_cn(title):
    t = title or ""
    for pat in (r"第([0-9一二三四五六七八九十]+)[季期部篇]", r"[Ss]eason\s*([0-9]+)",
                r"S([0-9])\b", r"([ⅡⅢⅣⅤ])"):
        m = re.search(pat, t)
        if m:
            return _num(m.group(1))
    return None


DUB = re.compile(r"\s*(中配版|粤配版|台配版|港配版|国语版|日语版|普通话版|中文字幕|仅限台湾地区|TV版)\s*$")
CJK = re.compile(r"[\u4e00-\u9fff]")
KANA = re.compile(r"[\u3040-\u30ff]")
CC = OpenCC("t2s")


def cn_synonym(rec):
    """AniList 的别名里常带中文译名，用来补 B 站没收录的作品"""
    for s in rec.get("synonyms") or []:
        if CJK.search(s) and not KANA.search(s) and 2 <= len(s) <= 40:
            try:
                return CC.convert(s).strip()
            except Exception:
                return s.strip()
    return ""


def clean_cn(title):
    """去掉配音版本、字幕版等后缀，同一部作品统一命名"""
    t = (title or "").strip()
    for _ in range(3):
        t2 = DUB.sub("", t).strip()
        if t2 == t:
            break
        t = t2
    return t


def valid_match(jp_title, cn_title):
    jp, cn = season_num_jp(jp_title), season_num_cn(cn_title)
    if jp is None and cn is None:
        return True
    if jp is not None and cn is not None:
        return jp == cn
    # 一方有季数、另一方没有：视为错配（B 站常把跨季番合并/拆分命名）
    return False

SEASON_CN = {"WINTER": "冬季", "SPRING": "春季", "SUMMER": "夏季", "FALL": "秋季"}
SEASON_NO = {"WINTER": 1, "SPRING": 2, "SUMMER": 3, "FALL": 4}
GENRE_CN = {
    "Action": "动作", "Adventure": "冒险", "Comedy": "喜剧", "Drama": "剧情",
    "Ecchi": "擦边", "Fantasy": "奇幻", "Horror": "恐怖", "Mahou Shoujo": "魔法少女",
    "Mecha": "机甲", "Music": "音乐", "Mystery": "悬疑", "Psychological": "心理",
    "Romance": "恋爱", "Sci-Fi": "科幻", "Slice of Life": "日常", "Sports": "运动",
    "Supernatural": "超自然", "Thriller": "惊悚", "Gourmet": "美食", "Erotica": "擦边",
    "Hentai": "成人",
}
SOURCE_CN = {
    "ORIGINAL": "原创动画", "MANGA": "漫画改编", "LIGHT_NOVEL": "轻小说改编",
    "NOVEL": "小说改编", "VISUAL_NOVEL": "游戏改编", "VIDEO_GAME": "游戏改编",
    "GAME": "游戏改编", "WEB_MANGA": "网络漫画改编", "MUSIC": "音乐企划",
    "PICTURE_BOOK": "绘本改编", "DOUJINSHI": "同人改编", "OTHER": "其他", "TV": "其他",
}
STATUS_CN = {"FINISHED": "已完结", "RELEASING": "连载中", "NOT_YET_RELEASED": "未开播",
             "CANCELLED": "已取消", "HIATUS": "休载"}


def load():
    """读取原始数据：AniList 结果做范围过滤，B 站缓存按 AniList id 建索引。"""
    with open(os.path.join(D, "anilist_raw.json"), encoding="utf-8") as f:
        # 范围过滤：只要日本产、且非成人向的作品
        raw = [r for r in json.load(f)
               if r.get("countryOfOrigin") == "JP" and not r.get("isAdult")]
    bili = {}
    p = os.path.join(D, "bilibili_cache.jsonl")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    o = json.loads(line)
                    bili[o["id"]] = o
    return raw, bili


def main():
    raw, bili = load()
    rows = []
    dropped = 0
    for r in raw:
        sd = r.get("startDate") or {}
        b = bili.get(r["id"], {})
        native = (r["title"].get("native") or "").strip()
        # 季数校验：日文名与 B 站中文名的季数对不上，说明匹配错了，整条 B 站数据作废
        if b.get("cn") and not valid_match(native, b["cn"]):
            dropped += 1
            b = {}
        # B 站对未开播作品返回 0 分，不能当真实评分，统一置空
        if b.get("bili_score") in (0, 0.0):
            b = dict(b, bili_score=None, cn=b.get("cn", ""))
        studios = [n["name"] for n in (r.get("studios") or {}).get("nodes", [])]
        genres_en = r.get("genres") or []
        # 题材英译中：映射表覆盖不到的保留英文原文，不丢信息
        genres_cn = [GENRE_CN.get(g, g) for g in genres_en]
        year = r["seasonYear"]
        season = r["season"]
        rows.append({
            "id": r["id"],
            "idMal": r.get("idMal"),
            "AniListID": r["id"],
            "中文名": clean_cn(b.get("cn") or "") or cn_synonym(r),
            "日文名": (r["title"].get("native") or "").strip(),
            "罗马音": (r["title"].get("romaji") or "").strip(),
            "英文名": (r["title"].get("english") or "").strip(),
            "年份": year,
            "季度": SEASON_CN.get(season, season),
            "季度序号": SEASON_NO.get(season, 0),
            "季度标签": f"{year} {SEASON_CN.get(season, season)}",
            "开播日期": "-".join(str(x) for x in (sd.get("year"), sd.get("month"), sd.get("day")) if x) or "",
            "开播月份": sd.get("month"),
            "状态": STATUS_CN.get(r.get("status"), r.get("status") or ""),
            "话数": r.get("episodes") or b.get("episodes_bili"),
            "单集分钟": r.get("duration"),
            "全球评分": round(r["averageScore"] / 10, 2) if r.get("averageScore") else None,
            "评分人数_全球": None,
            "热度": r.get("popularity"),
            "收藏": r.get("favourites"),
            "B站评分": b.get("bili_score"),
            "B站评分人数": b.get("bili_users"),
            "题材": "/".join(genres_cn),
            "题材列表": genres_cn,
            "题材数": len(genres_cn),
            "B站标签": b.get("styles") or "",
            "原作类型": SOURCE_CN.get(r.get("source"), r.get("source") or "其他"),
            "制作公司": "、".join(studios),
            "主制作公司": studios[0] if studios else "",
            "公司数": len(studios),
            "B站制作公司": b.get("studio_cn") or "",
            "B站匹配度": b.get("match"),
        })
    df = pd.DataFrame(rows)
    # 同一条 B 站数据被多个 AniList 记录命中时，评分只保留给匹配度最高的一条
    for cn, grp in df[df["中文名"] != ""].groupby("中文名"):
        if len(grp) > 1:
            best = grp["B站匹配度"].idxmax()
            others = [i for i in grp.index if i != best]
            df.loc[others, ["B站评分", "B站评分人数"]] = [None, None]
    print("季数错配被丢弃:", dropped)
    # 按时间排序后重编行号，保证同一份数据每次跑出来的顺序一致
    df = df.sort_values(["年份", "季度序号", "开播日期"]).reset_index(drop=True)
    df.insert(0, "序号", range(1, len(df) + 1))

    # 只保留对外公开的 23 列：内部调试字段（英文名、匹配度等）不进入交付数据
    # 第 2 列放 AniListID：图表与看板据此跳到 anilist.co/anime/{id}，也方便回溯原始响应
    cols = ["序号", "AniListID", "中文名", "日文名", "罗马音", "年份", "季度", "季度标签", "开播日期",
            "开播月份", "状态", "话数", "单集分钟", "全球评分", "B站评分", "B站评分人数",
            "题材", "原作类型", "主制作公司", "制作公司", "公司数", "热度", "收藏", "B站标签"]
    out = df[cols]
    out.to_csv(os.path.join(D, "anime_2023_2026.csv"), index=False, encoding="utf-8-sig")

    # 给看板用的紧凑 JSON：字段名压到一个字母，减小内联体积
    slim = []
    for _, r in df.iterrows():
        cn = r["中文名"] if isinstance(r["中文名"], str) else ""
        jp = r["日文名"] if isinstance(r["日文名"], str) else ""
        slim.append({
            "n": cn or jp,
            "jp": jp,
            "y": int(r["年份"]),
            "s": r["季度"],
            "d": r["开播日期"] if isinstance(r["开播日期"], str) else "",
            "st": r["状态"] if isinstance(r["状态"], str) else "",
            "ep": None if pd.isna(r["话数"]) else int(r["话数"]),
            "sc": None if pd.isna(r["全球评分"]) else float(r["全球评分"]),
            "bs": None if pd.isna(r["B站评分"]) else float(r["B站评分"]),
            "bu": None if pd.isna(r["B站评分人数"]) else int(r["B站评分人数"]),
            "g": r["题材列表"] if isinstance(r["题材列表"], list) else [],
            "src": r["原作类型"] if isinstance(r["原作类型"], str) else "其他",
            "stu": r["主制作公司"] if isinstance(r["主制作公司"], str) else "",
            "pop": None if pd.isna(r["热度"]) else int(r["热度"]),
        })
    with open(os.path.join(D, "anime_2023_2026.json"), "w", encoding="utf-8") as f:
        json.dump(slim, f, ensure_ascii=False, separators=(",", ":"))

    print("rows:", len(df))
    print("有中文名:", (df["中文名"] != "").sum())
    print("有全球评分:", df["全球评分"].notna().sum(), "有B站评分:", df["B站评分"].notna().sum())
    print(df.groupby("年份").size().to_string())
    print("—— 评分 Top10 ——")
    print(df.nlargest(10, "全球评分")[["中文名", "日文名", "季度标签", "全球评分", "主制作公司"]].to_string(index=False))


if __name__ == "__main__":
    main()