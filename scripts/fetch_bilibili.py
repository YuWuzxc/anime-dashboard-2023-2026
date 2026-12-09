# -*- coding: utf-8 -*-
"""用 B 站番剧搜索接口为 AniList 记录补中文名 / B站评分 / 中文题材 / 制作公司
匹配要点：全半角归一 + 日文汉字转简体 + 季数一致性校验
"""
import json, os, re, time, random, threading, unicodedata
import requests
from concurrent.futures import ThreadPoolExecutor
from difflib import SequenceMatcher
from opencc import OpenCC

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(BASE, "data", "bilibili_cache.jsonl")

CC = OpenCC("t2s")
SHINJITAI = str.maketrans({
    "楽": "乐", "転": "转", "薬": "药", "戦": "战", "剣": "剑", "竜": "龙", "呪": "咒",
    "撃": "击", "機": "机", "鉄": "铁", "鎧": "铠", "髪": "发", "涙": "泪", "桜": "樱",
    "実": "实", "変": "变", "辺": "边", "広": "广", "円": "圆", "気": "气", "駅": "驿",
    "歳": "岁", "獣": "兽", "髄": "髓", "闘": "斗", "歴": "历", "暦": "历", "験": "验",
    "権": "权", "観": "观", "歓": "欢", "発": "发", "覚": "觉", "学": "学", "図": "图",
    "団": "团", "囲": "围", "壊": "坏", "声": "声", "売": "卖", "読": "读", "続": "续",
    "戦": "战", "戯": "戏", "様": "样", "謎": "谜", "魔": "魔", "恋": "恋", "悪": "恶",
    "殺": "杀", "獣": "兽", "霊": "灵", "獣": "兽", "黒": "黑", "撃": "击", "総": "总",
})

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
TAG = re.compile(r"<[^>]+>")
STUDIO_RE = re.compile(r"动画制作[：:]\s*([^\n，,；;]+)")
PUNCT = re.compile(r"[\s\-_:：·！!？?、，,。.（）()\[\]【】「」『』/／~～'\"·・★☆＊*]")

CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
          "Ⅰ": 1, "Ⅱ": 2, "Ⅲ": 3, "Ⅳ": 4, "Ⅴ": 5}


def _num(tok):
    if tok is None:
        return None
    tok = tok.strip()
    if tok.isdigit():
        return int(tok)
    return CN_NUM.get(tok)


def season_num_jp(t):
    t = t or ""
    for pat in (r"第([0-9一二三四五六七八九十]+)[期季]", r"[Ss]eason\s*([0-9]+)",
                r"([0-9]+)(?:st|nd|rd|th)\s*[Ss]eason", r"Part\s*([0-9]+)",
                r"([ⅠⅡⅢⅣⅤ])\s*$"):
        m = re.search(pat, t)
        if m:
            return _num(m.group(1))
    return None


def season_num_cn(t):
    t = t or ""
    for pat in (r"第([0-9一二三四五六七八九十]+)[季期部篇]", r"[Ss]eason\s*([0-9]+)",
                r"S([0-9])\b", r"([ⅠⅡⅢⅣⅤ])"):
        m = re.search(pat, t)
        if m:
            return _num(m.group(1))
    return None


def clean(s):
    return re.sub(r"\s+", " ", TAG.sub("", s or "")).strip()


def norm(s):
    s = unicodedata.normalize("NFKC", clean(s)).lower()
    return PUNCT.sub("", s)


def to_simplified(s):
    try:
        return CC.convert(s).translate(SHINJITAI)
    except Exception:
        return s


def variants(native, romaji):
    out = []
    for t in (to_simplified(native) if native else "", native, romaji):
        if not t:
            continue
        out.append(t)
        m = re.match(r"^(.+?)\s*(第[0-9一二三四五六七八九十]+[期季]|Season\s*\d+|"
                     r"\d+(?:st|nd|rd|th)\s*Season|Part\s*\d+|[ⅡⅢⅣⅤ])\s*$", t, flags=re.I)
        if m:
            out.append(m.group(1).strip())
        head = re.split(r"[：:!！?？~～]", t)[0].strip()
        if len(head) >= 3:
            out.append(head)
    seen, res = set(), []
    for q in out:
        k = q.lower()
        if k not in seen and len(q) >= 2:
            seen.add(k)
            res.append(q)
    return res[:3]


def new_session():
    s = requests.Session()
    s.headers.update({"User-Agent": UA, "Referer": "https://www.bilibili.com/",
                      "Accept-Language": "zh-CN,zh;q=0.9"})
    try:
        s.get("https://www.bilibili.com/", timeout=20)
    except Exception:
        pass
    return s


_local = threading.local()


def sess():
    if not hasattr(_local, "s"):
        _local.s = new_session()
    return _local.s


def search(keyword):
    """调 B 站番剧搜索接口。遇到 412（风控）重建会话并退避，两次仍失败就返回空。"""
    s = sess()
    params = {"search_type": "media_bangumi", "keyword": keyword}
    for attempt in range(2):
        try:
            r = s.get("https://api.bilibili.com/x/web-interface/search/type",
                      params=params, timeout=15)
            if r.status_code == 412:
                _local.s = new_session()
                time.sleep(5)
                continue
            if r.status_code != 200:
                time.sleep(1)
                continue
            data = r.json()
            if data.get("code") == 0:
                return (data.get("data") or {}).get("result") or []
            return []
        except Exception:
            time.sleep(1)
    return []


def sim(a, b):
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    if a in b or b in a:
        return 0.93
    return SequenceMatcher(None, a, b).ratio()


def pick(record, results):
    """从搜索结果里挑最可能匹配的一条。

    打分规则：日文原名相似度取最大值，覆盖不到时退而比较罗马音，
    中文名与日文名精确包含给 0.92 的折扣分；「中配版」轻微降权。
    相似度低于 0.86 视为没找到，宁可留空也不硬凑。
    """
    jp = norm(record["title"].get("native") or "")
    romaji = norm(record["title"].get("romaji") or "")
    jp_num = season_num_jp(record["title"].get("native") or "")
    best, best_r = None, 0.0
    for item in results:
        org = norm(item.get("org_title") or "")
        cn = norm(item.get("title") or "")
        cn_num = season_num_cn(clean(item.get("title") or ""))
        # 季数一致性：只收季数口径一致或双方都无季数的条目
        if jp_num is not None or cn_num is not None:
            if jp_num != cn_num:
                continue
        r = max(sim(org, jp), sim(org, romaji), sim(cn, jp) * 0.92)
        if "中配版" in clean(item.get("title") or ""):
            r -= 0.03
        if r > best_r:
            best, best_r = item, r
    if best is not None and best_r >= 0.86:
        return best, best_r
    return None, best_r


def work(record):
    """对单部作品：依次用多个查询变体去搜，命中即停，返回写进缓存的记录。"""
    native = record["title"].get("native") or ""
    romaji = record["title"].get("romaji") or ""
    out = {"id": record["id"], "cn": "", "bili_score": None, "bili_users": None,
           "styles": "", "studio_cn": "", "episodes_bili": None, "match": 0.0}
    for kw in variants(native, romaji):
        hit, r = pick(record, search(kw))
        if hit:
            title = clean(hit.get("title", ""))
            title = re.sub(r"\s*(中配版|国语版|日语版|中文字幕|仅限台湾地区)$", "", title).strip()
            ms = hit.get("media_score") or {}
            staff = hit.get("staff") or ""
            m = STUDIO_RE.search(staff)
            out.update({
                "cn": title,
                "bili_score": ms.get("score") if (ms.get("score") or 0) > 0 else None,
                "bili_users": ms.get("user_count"),
                "styles": hit.get("styles") or "",
                "studio_cn": m.group(1).strip() if m else "",
                "episodes_bili": hit.get("ep_size"),
                "match": round(r, 3),
            })
            return out
        time.sleep(0.35)
    return out


def main():
    """主循环：断点续跑 —— 读缓存里已处理的 id，只补没跑过的作品。

    按热度降序处理，保证被风控打断时，优先拿到最受关注作品的匹配结果。
    单线程 + 0.45 秒间隔，是实测不被 412 的最快节奏。
    """
    with open(os.path.join(BASE, "data", "anilist_raw.json"), encoding="utf-8") as f:
        raw = [r for r in json.load(f)
               if r.get("countryOfOrigin") == "JP" and not r.get("isAdult")]

    done = set()
    if os.path.exists(CACHE):
        with open(CACHE, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        done.add(json.loads(line)["id"])
                    except Exception:
                        pass
    raw = sorted(raw, key=lambda r: -(r.get("popularity") or 0))
    todo = [r for r in raw if r["id"] not in done]
    print(f"total={len(raw)} done={len(done)} todo={len(todo)}", flush=True)

    hits = 0
    f = open(CACHE, "a", encoding="utf-8")
    for i, r in enumerate(todo, 1):
        res = work(r)
        f.write(json.dumps(res, ensure_ascii=False) + "\n")
        f.flush()
        if res["cn"]:
            hits += 1
        if i % 20 == 0:
            print(f"{i}/{len(todo)} hit={hits} rate={hits/i:.0%}", flush=True)
        time.sleep(0.45)
    f.close()
    print(f"done hits={hits}/{len(raw)}", flush=True)


if __name__ == "__main__":
    main()