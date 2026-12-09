# -*- coding: utf-8 -*-
"""把封面简介里的英文简介、以及缺失的中文标题，翻译成中文。

策略：
- 标题（日→中）：先问 MyMemory（翻译记忆库，热门番剧基本能命中官方译名），失败或超额再走 Bing
- 简介（英→中）：走 Bing（MyMemory 免费额度撑不住 800 条长文本）
- 结果写 data/anime_zh.json，按 AniList id 存，已翻过的跳过，可断点续跑
"""
import html as html_mod
import http.cookiejar
import json
import re
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "data" / "anime_2023_2026.csv"
MEDIA = ROOT / "data" / "anime_media.json"
OUT = ROOT / "data" / "anime_zh.json"

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

_lock = threading.Lock()


# ---------------------------------------------------------------- Bing
class Bing:
    """网页版翻译接口：先取页面里的 IG/IID 与 token，再 POST。token 过期或出错就重建会话。"""

    def __init__(self):
        self.sess = None

    def _new(self):
        cj = http.cookiejar.CookieJar()
        op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
        page = op.open(urllib.request.Request(
            "https://cn.bing.com/translator",
            headers={"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}), timeout=20
        ).read().decode("utf-8", "ignore")
        ig = re.search(r'IG:"([0-9A-F]+)"', page).group(1)
        iid = re.search(r'data-iid="([^"]+)"', page).group(1)
        key, token, _ = re.search(
            r'params_AbusePreventionHelper\s*=\s*\[([0-9]+),"([^"]+)",([0-9]+)\]', page).groups()
        self.sess = (op, ig, iid, key, token)

    def translate(self, text, src="en", to="zh-Hans", retry=3):
        if not self.sess:
            with _lock:
                if not self.sess:
                    self._new()
        for attempt in range(retry):
            op, ig, iid, key, token = self.sess
            body = urllib.parse.urlencode({
                "fromLang": src, "text": text, "to": to, "token": token, "key": key,
            }).encode()
            req = urllib.request.Request(
                f"https://cn.bing.com/ttranslatev3?isVertical=1&&IG={ig}&IID={iid}", data=body,
                headers={"User-Agent": UA, "Content-Type": "application/x-www-form-urlencoded",
                         "Referer": "https://cn.bing.com/translator", "Origin": "https://cn.bing.com"})
            try:
                raw = op.open(req, timeout=25).read().decode("utf-8", "ignore")
                if not raw.strip():
                    raise ValueError("空响应")
                return json.loads(raw)[0]["translations"][0]["text"]
            except Exception:
                time.sleep(1 + attempt)
                with _lock:
                    self._new()
        return ""


BING = Bing()


# ---------------------------------------------------------------- MyMemory
def mymemory(text, pair="ja|zh-CN"):
    url = ("https://api.mymemory.translated.net/get?q=" + urllib.parse.quote(text)
           + "&langpair=" + urllib.parse.quote(pair))
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        d = json.load(urllib.request.urlopen(req, timeout=20))
        t = (d.get("responseData") or {}).get("translatedText") or ""
        t = html_mod.unescape(t).strip()
        if not t or "MYMEMORY WARNING" in t.upper():
            return ""
        return t
    except Exception:
        return ""


def clean_title(t):
    """去掉译名外层的书名号与多余空白。"""
    t = t.strip().strip("《》\"'“”")
    return re.sub(r"\s+", " ", t)


def main():
    media = json.loads(MEDIA.read_text(encoding="utf-8")) if MEDIA.exists() else {}
    df = pd.read_csv(CSV, encoding="utf-8-sig")
    out = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}

    jobs = []
    for r in df.itertuples(index=False):
        aid = str(int(r.AniListID))
        cn = r.中文名 if isinstance(r.中文名, str) else ""
        jp = r.日文名 if isinstance(r.日文名, str) else ""
        cur = out.setdefault(aid, {})
        # 标题：已有官方中文名就不翻
        if "t" not in cur:
            cur["t"] = cn or None
        if "d" not in cur:
            cur["d"] = None
        jobs.append((aid, cn, jp, media.get(aid, {}).get("d", "")))

    todo_title = [(aid, jp) for aid, cn, jp, _ in jobs if not cn and not out[aid].get("t") and jp]
    todo_desc = [(aid, d) for aid, cn, jp, d in jobs if d and not out[aid].get("d")]
    print(f"待翻标题 {len(todo_title)} 条，待翻简介 {len(todo_desc)} 条", flush=True)

    # 标题：串行问 MyMemory，过量后自动落到 Bing
    done = 0
    for aid, jp in todo_title:
        t = mymemory(jp)
        src = "mymemory"
        if not t or t == jp:          # 没翻动（原样返回）也当作失败
            t = BING.translate(jp, src="ja")
            src = "bing"
        out[aid]["t"] = clean_title(t)
        done += 1
        if done % 25 == 0:
            print(f"  标题 {done}/{len(todo_title)}（最近用 {src}）", flush=True)
        time.sleep(0.25)
    print(f"标题完成 {done} 条", flush=True)

    # 简介：并发问 Bing
    lock = threading.Lock()
    counter = {"n": 0}

    def work(item):
        aid, text = item
        zh = BING.translate(text, src="en")
        with lock:
            out[aid]["d"] = zh
            counter["n"] += 1
            if counter["n"] % 25 == 0:
                print(f"  简介 {counter['n']}/{len(todo_desc)}", flush=True)

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(work, todo_desc))

    OUT.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    have_t = sum(1 for v in out.values() if v.get("t"))
    have_d = sum(1 for v in out.values() if v.get("d"))
    print(f"完成：{len(out)} 条，标题 {have_t}，简介 {have_d}，{OUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
