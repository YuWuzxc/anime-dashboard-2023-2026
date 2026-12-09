# -*- coding: utf-8 -*-
"""
build_pyecharts_dashboard.py
============================
用 Python + pyecharts 生成《2023–2026 日本新番数据观察》交互式仪表板（带回检索与多维筛选）。

设计思路
--------
1. 数据层：读 build_dataset.py 产出的 data/anime_2023_2026.csv（807 部），
   压缩成前端可用的精简记录（n/jp/ro/y/s/sc/ep/g/stu/src）内联进 HTML。
2. 图表层：5 张图全部由 pyecharts 构建并渲染（季度趋势、评分分布、题材 Top10、
   制作公司 Top10、原作类型），初始状态为「全部样本」，保证 pyecharts 是唯一生成源。
3. 交互层：筛选与检索在前端完成 —— 每条记录都在页面里，任意组合条件可即时重算，
   再把聚合结果通过 ECharts 的 setOption 回填到同一批图表实例上。
   之所以这样做：pyecharts 输出的是静态 option，若按「年份×季度×题材×公司×分数」
   预渲染所有组合，状态数达到上万种，文件会被撑爆；把记录内联、只回填数据，
   既能保留 pyecharts 的样式与配置，又能做到零延迟筛选、且完全离线可用。

筛选维度：关键词（中文名/日文名/罗马音）、年份、季度、题材（多选）、原作类型、
制作公司、评分下限。任一维度可组合，题材内部为「任一命中」语义。
"""

import json
import re
from pathlib import Path

import pandas as pd
from opencc import OpenCC
from pyecharts import options as opts
from pyecharts.charts import Bar, Line, Pie
from pyecharts.globals import CurrentConfig

# ---------------------------------------------------------------- 路径与常量
ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "data" / "anime_2023_2026.csv"
MEDIA = ROOT / "data" / "anime_media.json"      # 悬停卡用的封面与简介（fetch_media.py 产出）
ZH = ROOT / "data" / "anime_zh.json"           # 中文标题与中文简介（translate_media.py 产出）
OUT = ROOT / "日本新番数据看板_pyecharts.html"

# 配色：主蓝、辅浅蓝、青绿、橙、紫
C_MAIN, C_BLUE2, C_GREEN, C_ORANGE, C_PURPLE = "#3B82F6", "#60A5FA", "#10B981", "#F59E0B", "#8B5CF6"
PALETTE = ["#3B82F6", "#10B981", "#F59E0B", "#8B5CF6", "#EC4899", "#06B6D4", "#F97316", "#64748B"]

SEASON_ORDER = ["冬季", "春季", "夏季", "秋季"]
SHORT = {"冬季": "冬", "春季": "春", "夏季": "夏", "秋季": "秋"}

# 日文新字体 → 简体：让「転生」也能被「转生」搜到（opencc 只管繁简，不管日文简化字）
JP2CN = {
    "転": "转", "剣": "剑", "戦": "战", "竜": "龙", "黒": "黑", "撃": "击", "鉄": "铁",
    "円": "圆", "芸": "艺", "広": "广", "応": "应", "楽": "乐", "気": "气", "様": "样",
    "桜": "樱", "姫": "姬", "涙": "泪", "獣": "兽", "闘": "斗", "齢": "龄", "悪": "恶",
    "実": "实", "変": "变", "辺": "边", "児": "儿", "剤": "剂", "剰": "剩", "労": "劳",
    "効": "效", "勧": "劝", "厳": "严", "収": "收", "覚": "觉", "学": "学", "図": "图",
    "団": "团", "囲": "围", "圧": "压", "歴": "历", "県": "县", "験": "验", "権": "权",
    "歓": "欢", "歩": "步", "渉": "涉", "画": "画", "昼": "昼", "売": "卖", "続": "续",
    "読": "读", "経": "经", "軽": "轻", "転": "转", "点": "点", "塩": "盐", "曜": "曜",
}
CC = OpenCC("t2s")


def search_key(cn: str, jp: str, ro: str) -> str:
    """构造检索用文本：中文名、日文原名、罗马音，以及「日文转简体」的版本。
    这样输入「转生」可以匹配到《転生したら…》这类标题。"""
    jp_cn = "".join(JP2CN.get(ch, ch) for ch in jp)
    jp_cn = CC.convert(jp_cn)
    parts = [cn, jp, ro, jp_cn]
    return " ".join(p for p in parts if p).lower()


# ---------------------------------------------------------------- 数据准备
def load_data() -> pd.DataFrame:
    """读取 CSV，并把「题材」拆成列表，便于按题材筛选与统计。

    另算一列「显示名」：官方中文名优先，缺译名的用 anime_zh.json 里的机翻标题补上，
    再没有才退回日文名。这样表格、图表、悬停卡里不会出现大段日文。
    """
    df = pd.read_csv(CSV, encoding="utf-8-sig")
    df["题材列表"] = df["题材"].fillna("").apply(lambda s: [t for t in s.split("/") if t])

    zh = json.loads(ZH.read_text(encoding="utf-8")) if ZH.exists() else {}

    def pick(row):
        cn = row["中文名"] if isinstance(row["中文名"], str) else ""
        if cn:
            return cn, False
        t = (zh.get(str(int(row["AniListID"]))) or {}).get("t") or ""
        if t:
            # 机翻标题里偶尔带书名号，去掉再空格归一
            t = " ".join(re.sub(r"[《》]", "", t).split())
            return t, True
        return row["日文名"] if isinstance(row["日文名"], str) else "", False

    picks = df.apply(pick, axis=1, result_type="expand")
    df["显示名"] = picks[0]
    df["译名"] = picks[1]
    return df


TAG_RE = re.compile(r"<[^>]+>")


def clean_text(s: str) -> str:
    """去掉简介里残留的 <br> 之类标签、剧透标记与多余空白。"""
    s = TAG_RE.sub(" ", s or "")
    s = s.replace("~!", "").replace("!~", "")
    return " ".join(s.split())


def to_records(df: pd.DataFrame, media: dict | None = None, zh: dict | None = None) -> list:
    """压成前端精简记录，字段名尽量短以控制体积。
    k 为检索用文本（含日文转简体后的版本），只在筛选时使用，不显示。
    cov 来自 anime_media.json；desc 取 anime_zh.json 的中文简介。
    tr 标记当前显示名是否为机翻（悬停卡上要注明）。"""
    media = media or {}
    zh = zh or {}
    recs = []
    for r in df.itertuples(index=False):
        cn = clean_text(r.显示名) if isinstance(r.显示名, str) else ""
        jp = r.日文名 if isinstance(r.日文名, str) else ""
        ro = r.罗马音 if isinstance(r.罗马音, str) else ""
        aid = int(r.AniListID) if not pd.isna(r.AniListID) else None
        extra = media.get(str(aid), {}) if aid else {}
        trans = zh.get(str(aid), {}) if aid else {}
        recs.append({
            "n": cn,
            "jp": jp,
            "ro": ro,
            "k": search_key(cn, jp, ro),
            # AniList 条目 id：结果表点作品名时跳 anilist.co/anime/{id}
            "aid": aid,
            "cov": extra.get("c", ""),
            "desc": clean_text(trans.get("d") or ""),
            "tr": 1 if bool(r.译名) else 0,
            "y": int(r.年份),
            "s": r.季度,
            "sc": None if pd.isna(r.全球评分) else round(float(r.全球评分), 1),
            "ep": None if pd.isna(r.话数) else int(r.话数),
            "g": list(r.题材列表),
            "stu": r.主制作公司 if isinstance(r.主制作公司, str) else "",
            "src": r.原作类型 if isinstance(r.原作类型, str) else "其他",
        })
    return recs


# ---------------------------------------------------------------- 聚合函数
def season_series(df: pd.DataFrame):
    """按季度统计产量与均分，季度顺序固定为 冬→春→夏→秋。"""
    labels, counts, avgs = [], [], []
    for y in range(2023, 2027):
        for s in SEASON_ORDER:
            key = f"{y} {s}"
            sub = df[df["季度标签"] == key]
            labels.append(f"{y % 100:02d}{SHORT[s]}")
            counts.append(int(len(sub)))
            avgs.append(round(float(sub["全球评分"].mean()), 2) if sub["全球评分"].notna().any() else None)
    return labels, counts, avgs


def score_bins(df: pd.DataFrame):
    """评分分布：3.5 分起、0.5 分一箱，共 12 箱。"""
    s = df["全球评分"].dropna()
    labels, counts = [], []
    for i in range(12):
        lo = 3.5 + i * 0.5
        hi = lo + 0.5
        labels.append(f"{lo:g}–{hi:g}")
        counts.append(int(((s >= lo) & (s < hi)).sum()))
    return labels, counts


def genre_top(df: pd.DataFrame, k: int = 10):
    """题材覆盖 Top K：多标签口径，因此是「有多少部作品带这个标签」。"""
    cnt = {}
    for arr in df["题材列表"]:
        for t in arr:
            cnt[t] = cnt.get(t, 0) + 1
    items = sorted(cnt.items(), key=lambda x: (-x[1], x[0]))[:k]
    return [i[0] for i in items], [i[1] for i in items]


def studio_top(df: pd.DataFrame, k: int = 10):
    """制作公司产量 Top K（只统计有主制作公司的记录）。"""
    d = df[df["主制作公司"].notna()]
    cnt = d["主制作公司"].value_counts().head(k)
    return list(cnt.index), [int(v) for v in cnt.values]


def top_score_rows(df: pd.DataFrame, k: int = 10):
    """评分最高的 k 部：只统计有评分的，并列时按热度（popularity）降序。"""
    d = df[df["全球评分"].notna()].sort_values(["全球评分", "热度"], ascending=False).head(k)
    names = [n if isinstance(n, str) and n else jp for n, jp in zip(d["显示名"], d["日文名"])]
    # 用字符串保留一位小数：前端深拷贝 option 时函数型 formatter 会被 JSON 丢掉，
    # 而数值 9 会被渲染成「9」，与表格里的「9.0」对不上
    scores = [f"{float(v):.1f}" for v in d["全球评分"]]
    return names, scores


def source_pie(df: pd.DataFrame):
    """原作类型构成。"""
    vc = df["原作类型"].fillna("未知").value_counts()
    return list(vc.index), [int(v) for v in vc.values]


# ---------------------------------------------------------------- 图表构建
def chart_season(df: pd.DataFrame) -> Bar:
    labels, counts, avgs = season_series(df)
    bar = (
        Bar(init_opts=opts.InitOpts(width="100%", height="330px", bg_color="transparent"))
        .add_xaxis(labels)
        .add_yaxis(
            "作品数",
            counts,
            yaxis_index=0,
            itemstyle_opts=opts.ItemStyleOpts(color=C_BLUE2, border_radius=[4, 4, 0, 0]),
            label_opts=opts.LabelOpts(is_show=False),
            bar_max_width=22,
        )
        .extend_axis(
            yaxis=opts.AxisOpts(
                name="平均分",
                min_=5,
                max_=9,
                axislabel_opts=opts.LabelOpts(font_size=10, color="#94A3B8"),
                splitline_opts=opts.SplitLineOpts(is_show=False),
            )
        )
        .set_global_opts(
            xaxis_opts=opts.AxisOpts(axislabel_opts=opts.LabelOpts(font_size=10, color="#64748B")),
            yaxis_opts=opts.AxisOpts(
                name="部数",
                axislabel_opts=opts.LabelOpts(font_size=10, color="#94A3B8"),
                splitline_opts=opts.SplitLineOpts(linestyle_opts=opts.LineStyleOpts(color="#F1F5F9")),
            ),
            legend_opts=opts.LegendOpts(pos_top="0%", pos_right="2%", item_width=12, item_height=8),
            tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow"),
        )
    )
    line = (
        Line()
        .add_xaxis(labels)
        .add_yaxis(
            "平均分",
            avgs,
            yaxis_index=1,
            is_smooth=True,
            symbol_size=6,
            itemstyle_opts=opts.ItemStyleOpts(color=C_ORANGE),
            linestyle_opts=opts.LineStyleOpts(width=2.4, color=C_ORANGE),
            label_opts=opts.LabelOpts(is_show=False),
        )
    )
    bar.overlap(line)
    return bar


def chart_score(df: pd.DataFrame) -> Bar:
    labels, counts = score_bins(df)
    bar = (
        Bar(init_opts=opts.InitOpts(width="100%", height="330px", bg_color="transparent"))
        .add_xaxis(labels)
        .add_yaxis(
            "作品数",
            counts,
            itemstyle_opts=opts.ItemStyleOpts(color=C_GREEN, border_radius=[4, 4, 0, 0]),
            label_opts=opts.LabelOpts(is_show=False),
            bar_max_width=26,
        )
        .set_global_opts(
            xaxis_opts=opts.AxisOpts(
                name="全球评分",
                name_location="middle",
                name_gap=26,
                axislabel_opts=opts.LabelOpts(font_size=9, color="#64748B", rotate=45),
            ),
            yaxis_opts=opts.AxisOpts(
                name="部数",
                axislabel_opts=opts.LabelOpts(font_size=10, color="#94A3B8"),
                splitline_opts=opts.SplitLineOpts(linestyle_opts=opts.LineStyleOpts(color="#F1F5F9")),
            ),
            legend_opts=opts.LegendOpts(is_show=False),
            tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow"),
        )
    )
    bar.options["grid"] = {"left": 58, "right": 30, "top": 34, "bottom": 48}
    return bar


def chart_genre(df: pd.DataFrame) -> Bar:
    names, counts = genre_top(df)
    bar = (
        Bar(init_opts=opts.InitOpts(width="100%", height="330px", bg_color="transparent"))
        .add_xaxis(names[::-1])
        .add_yaxis(
            "作品数",
            counts[::-1],
            itemstyle_opts=opts.ItemStyleOpts(color=C_PURPLE, border_radius=[0, 4, 4, 0]),
            label_opts=opts.LabelOpts(is_show=True, position="right", font_size=10, color="#475569"),
            bar_max_width=16,
        )
        .reversal_axis()
        .set_global_opts(
            xaxis_opts=opts.AxisOpts(
                name="部数",
                name_location="middle",
                name_gap=22,
                axislabel_opts=opts.LabelOpts(font_size=9, color="#94A3B8"),
                splitline_opts=opts.SplitLineOpts(linestyle_opts=opts.LineStyleOpts(color="#F1F5F9")),
            ),
            yaxis_opts=opts.AxisOpts(axislabel_opts=opts.LabelOpts(font_size=10, color="#475569")),
            legend_opts=opts.LegendOpts(is_show=False),
            tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow"),
        )
    )
    bar.options["grid"] = {"left": 92, "right": 44, "top": 16, "bottom": 44}
    return bar


def chart_studio(df: pd.DataFrame) -> Bar:
    names, counts = studio_top(df)
    bar = (
        Bar(init_opts=opts.InitOpts(width="100%", height="330px", bg_color="transparent"))
        .add_xaxis(names[::-1])
        .add_yaxis(
            "产量",
            counts[::-1],
            itemstyle_opts=opts.ItemStyleOpts(color=C_MAIN, border_radius=[0, 4, 4, 0]),
            label_opts=opts.LabelOpts(is_show=True, position="right", font_size=10, color="#475569"),
            bar_max_width=16,
        )
        .reversal_axis()
        .set_global_opts(
            xaxis_opts=opts.AxisOpts(
                name="部数",
                name_location="middle",
                name_gap=22,
                axislabel_opts=opts.LabelOpts(font_size=9, color="#94A3B8"),
                splitline_opts=opts.SplitLineOpts(linestyle_opts=opts.LineStyleOpts(color="#F1F5F9")),
            ),
            yaxis_opts=opts.AxisOpts(axislabel_opts=opts.LabelOpts(font_size=10, color="#475569")),
            legend_opts=opts.LegendOpts(is_show=False),
            tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow"),
        )
    )
    bar.options["grid"] = {"left": 118, "right": 44, "top": 16, "bottom": 44}
    return bar


def chart_top_score(df: pd.DataFrame) -> Bar:
    """评分 Top10（横向条形）。点击柱条由前端打开对应 AniList 页面。"""
    names, scores = top_score_rows(df)
    nums = [float(x) for x in scores]
    lo = max(0, min(nums) - 0.5) if nums else 0
    bar = (
        Bar(init_opts=opts.InitOpts(width="100%", height="360px", bg_color="transparent"))
        .add_xaxis(names[::-1])
        .add_yaxis(
            "评分",
            scores[::-1],
            itemstyle_opts=opts.ItemStyleOpts(color=C_ORANGE, border_radius=[0, 4, 4, 0]),
            label_opts=opts.LabelOpts(
                is_show=True, position="right", font_size=11, color="#475569", formatter="{c}"
            ),
            bar_max_width=13,
        )
        .reversal_axis()
        .set_global_opts(
            xaxis_opts=opts.AxisOpts(
                name="全球评分",
                name_location="middle",
                name_gap=24,
                min_=lo,
                max_=10,
                axislabel_opts=opts.LabelOpts(font_size=9, color="#94A3B8"),
                splitline_opts=opts.SplitLineOpts(linestyle_opts=opts.LineStyleOpts(color="#F1F5F9")),
            ),
            yaxis_opts=opts.AxisOpts(axislabel_opts=opts.LabelOpts(font_size=10.5, color="#475569")),
            legend_opts=opts.LegendOpts(is_show=False),
            tooltip_opts=opts.TooltipOpts(
                trigger="axis", axis_pointer_type="shadow",
                formatter="{b}<br/>评分 {c}　<span style='color:#94A3B8'>点击打开 AniList</span>",
            ),
        )
    )
    bar.options["grid"] = {"left": 176, "right": 60, "top": 18, "bottom": 38}
    # 日文标题较长，超宽就省略号截断（LabelOpts 不接受 width/overflow，只能改原始 option）
    yax = bar.options["yAxis"]
    node = yax[0] if isinstance(yax, list) else yax
    node["axisLabel"] = {
        "fontSize": 10.5, "color": "#475569",
        "width": 156, "overflow": "truncate", "ellipsis": "…",
    }
    return bar


def chart_source(df: pd.DataFrame) -> Pie:
    names, values = source_pie(df)
    return (
        Pie(init_opts=opts.InitOpts(width="100%", height="330px", bg_color="transparent"))
        .add(
            "",
            [list(z) for z in zip(names, values)],
            radius=["40%", "64%"],
            center=["50%", "50%"],
            label_opts=opts.LabelOpts(formatter="{b}\n{d}%", font_size=11, color="#475569"),
            itemstyle_opts=opts.ItemStyleOpts(border_color="#fff", border_width=2),
        )
        .set_colors(PALETTE)
        .set_global_opts(
            legend_opts=opts.LegendOpts(
                pos_bottom="0%", item_width=12, item_height=8,
                textstyle_opts=opts.TextStyleOpts(font_size=11),
            ),
            tooltip_opts=opts.TooltipOpts(trigger="item", formatter="{b}<br/>{c} 部（{d}%）"),
        )
    )


# ---------------------------------------------------------------- 嵌入 HTML
def embed(chart, stable_id: str) -> str:
    """取出 pyecharts 渲染结果中的图表 div + 初始化脚本，并把随机 id 换成稳定 id，
    便于前端用 document.getElementById 找到实例做 setOption。

    注意：stable_id 会同时替换进 JS 变量名（chart_<id> / option_<id>），
    因此只能用字母，不能带连字符，否则会生成非法标识符。
    """
    html = chart.render_embed()
    body = re.search(r"<body[^>]*>(.*?)</body>", html, re.S).group(1)
    # 去掉每个图表自带的 echarts 脚本标签，页面 head 里只留一份
    body = re.sub(r'<script[^>]*src="[^"]*echarts[^"]*"[^>]*>\s*</script>', "", body)
    m = re.search(r"var chart_([0-9a-f]+)", body)
    if m:
        body = body.replace(m.group(1), stable_id)
    return body.strip()


def main():
    df = load_data()
    media = json.loads(MEDIA.read_text(encoding="utf-8")) if MEDIA.exists() else {}
    zh = json.loads(ZH.read_text(encoding="utf-8")) if ZH.exists() else {}
    records = to_records(df, media, zh)
    CurrentConfig.ONLINE_HOST = "https://assets.pyecharts.org/assets/v6/"

    # 关闭初始动画：筛选时是整体替换 option，动画会让数据与坐标轴短暂错位
    built = [
        ("c_season", chart_season(df)),
        ("c_score", chart_score(df)),
        ("c_genre", chart_genre(df)),
        ("c_studio", chart_studio(df)),
        ("c_source", chart_source(df)),
        ("c_top", chart_top_score(df)),
    ]
    charts = {}
    for cid, c in built:
        c.options["animation"] = False
        charts[cid] = embed(c, cid)

    # 初始 KPI（全部样本），由 Python 计算，前端首帧直接显示，避免闪烁
    sc = df["全球评分"].dropna()
    kpi = {
        "n": len(df),
        "avg": round(float(sc.mean()), 2),
        "median": round(float(sc.median()), 2),
        "rate8": round(float((sc >= 8).sum()) / len(sc) * 100, 1),
    }

    page = TEMPLATE
    page = page.replace("__DATA__", json.dumps(records, ensure_ascii=False, separators=(",", ":")))
    page = page.replace("__SEASON_CHART__", charts["c_season"])
    page = page.replace("__SCORE_CHART__", charts["c_score"])
    page = page.replace("__GENRE_CHART__", charts["c_genre"])
    page = page.replace("__STUDIO_CHART__", charts["c_studio"])
    page = page.replace("__SOURCE_CHART__", charts["c_source"])
    page = page.replace("__TOP_CHART__", charts["c_top"])
    page = page.replace("__KPI__", json.dumps(kpi, ensure_ascii=False))

    OUT.write_text(page, encoding="utf-8")
    print(f"已生成：{OUT.name}（{OUT.stat().st_size / 1024:.1f} KB，{len(records)} 条记录）")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>2023–2026 日本新番数据观察 · 交互仪表板</title>
<link rel="stylesheet" href="https://miaoda.feishu.cn/fonts/css2?family=Noto+Sans+SC:wght@400;500;700&display=swap"/>
<script src="https://assets.pyecharts.org/assets/v6/echarts.min.js"></script>
<script>
  if (typeof echarts === 'undefined') {
    document.write('<script src="https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js"><\/script>');
  }
</script>
<style>
  :root{
    --bg:#F5F7FB; --card:#fff; --ink:#0F172A; --sub:#64748B;
    --line:#E6EBF3; --brand:#3B82F6; --soft:#EEF3FB;
  }
  *{box-sizing:border-box;}
  body{
    margin:0;background:var(--bg);color:var(--ink);
    font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;
    -webkit-font-smoothing:antialiased;
  }
  .wrap{max-width:1460px;margin:0 auto;padding:26px 22px 44px;}
  header h1{font-size:25px;margin:0 0 6px;letter-spacing:.4px;}
  header p{margin:0;color:var(--sub);font-size:12.5px;line-height:1.7;}

  /* 布局：左侧悬浮筛选栏 + 右侧内容 */
  .layout{display:flex;gap:16px;align-items:flex-start;}
  .content{flex:1;min-width:0;}

  /* 筛选区 */
  .panel{
    background:var(--card);border:1px solid var(--line);border-radius:16px;
    padding:15px 15px 13px;
  }
  .side{
    position:sticky;top:14px;flex:0 0 288px;width:288px;
    max-height:calc(100vh - 28px);overflow-y:auto;
    display:flex;flex-direction:column;gap:13px;
    box-shadow:0 8px 24px rgba(15,23,42,.06);
  }
  .side::-webkit-scrollbar{width:6px;}
  .side::-webkit-scrollbar-thumb{background:#DDE5F0;border-radius:3px;}
  .field{display:flex;flex-direction:column;gap:7px;}
  .side .label{min-width:0;}
  .side .search{width:100%;min-width:0;flex:none;}
  .side select{width:100%;max-width:none;}
  .side .reset{width:100%;}
  .side .chip{padding:4px 8px;font-size:11.5px;}
  .side .chips{gap:5px;}
  .cond{
    font-size:11.5px;color:var(--sub);line-height:1.65;
    border-top:1px dashed var(--line);padding-top:10px;
  }
  .row{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px;}
  .row:last-child{margin-bottom:0;}
  .label{font-size:12px;color:var(--sub);min-width:52px;}
  .chips{display:flex;gap:7px;flex-wrap:wrap;}
  .chip{
    border:1px solid var(--line);background:#fff;color:#475569;cursor:pointer;
    padding:5px 13px;border-radius:999px;font-size:12.5px;font-family:inherit;
    transition:all .16s ease;white-space:nowrap;
  }
  .chip:hover{border-color:#BFD3F5;color:var(--brand);}
  .chip.on{background:var(--ink);border-color:var(--ink);color:#fff;}
  .chip.on:hover{color:#fff;}
  .search{
    flex:1;min-width:220px;display:flex;align-items:center;gap:8px;
    border:1px solid var(--line);border-radius:10px;padding:0 12px;background:#fff;
  }
  .search input{
    border:none;outline:none;flex:1;height:36px;font-size:13px;
    font-family:inherit;color:var(--ink);background:transparent;
  }
  .search span{color:#94A3B8;font-size:14px;}
  select{
    height:36px;border:1px solid var(--line);border-radius:10px;padding:0 10px;
    font-size:12.5px;font-family:inherit;color:#475569;background:#fff;outline:none;
    max-width:230px;
  }
  .reset{
    border:1px solid var(--line);background:#fff;color:#64748B;cursor:pointer;
    height:36px;padding:0 14px;border-radius:10px;font-size:12.5px;font-family:inherit;
  }
  .reset:hover{color:#EF4444;border-color:#FBD5D5;}
  .hint{font-size:12px;color:var(--sub);}

  /* KPI */
  .kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-bottom:14px;}
  .kpi{
    background:var(--card);border:1px solid var(--line);border-radius:14px;
    padding:13px 16px;display:flex;flex-direction:column;gap:5px;
  }
  .kpi span{font-size:12px;color:var(--sub);}
  .kpi strong{font-size:23px;font-weight:700;letter-spacing:.4px;}
  .kpi em{font-size:12px;font-style:normal;color:var(--sub);margin-left:3px;}

  /* 图表 */
  .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(410px,1fr));gap:14px;}
  .card{
    background:var(--card);border:1px solid var(--line);border-radius:16px;
    padding:15px 18px 8px;box-shadow:0 1px 2px rgba(15,23,42,.03);
  }
  .card.wide{grid-column:1 / -1;}
  .card h3{margin:0;font-size:13.5px;font-weight:600;display:flex;justify-content:space-between;align-items:baseline;}
  .card h3 .meta{font-size:11.5px;color:var(--sub);font-weight:400;}
  .card .hint{margin:4px 0 6px;font-size:11.5px;color:var(--sub);}
  .chart-container{width:100% !important;}

  /* 结果表 */
  .result{margin-top:16px;background:var(--card);border:1px solid var(--line);border-radius:16px;overflow:hidden;}
  .result .head{display:flex;justify-content:space-between;align-items:center;padding:14px 18px 10px;}
  .result h3{margin:0;font-size:13.5px;font-weight:600;}
  .result .count{font-size:12px;color:var(--sub);}
  table{width:100%;border-collapse:collapse;font-size:12.5px;}
  thead th{
    text-align:left;font-weight:500;color:var(--sub);font-size:11.5px;
    padding:8px 10px;border-bottom:1px solid var(--line);background:#FAFBFE;white-space:nowrap;
  }
  thead th:first-child{padding-left:18px;}
  tbody td{padding:8px 10px;border-bottom:1px solid #F4F7FB;color:#334155;}
  tbody td:first-child{padding-left:18px;}
  tbody tr:hover td{background:#FAFCFF;}
  .tname{font-weight:500;color:var(--ink);}
  .tname a{color:inherit;text-decoration:none;border-bottom:1px solid transparent;transition:color .15s,border-color .15s;}
  .tname a:hover{color:var(--brand);border-bottom-color:#BFD3F5;}
  .tname .ext{font-style:normal;font-size:9px;color:#CBD5E1;margin-left:3px;vertical-align:super;}
  .tname a:hover .ext{color:var(--brand);}
  .tip{font-weight:400;font-size:11.5px;color:#94A3B8;margin-left:8px;}
  .tjp{display:block;font-size:11px;color:#94A3B8;margin-top:1px;}

  /* 悬停卡：鼠标停在结果行上，向下浮出封面与简介 */
  .hovers{
    position:fixed;z-index:80;width:600px;max-width:calc(100vw - 24px);
    background:#fff;border:1px solid var(--line);border-radius:14px;
    box-shadow:0 20px 44px rgba(15,23,42,.18);
    padding:13px 15px;display:flex;gap:13px;
    opacity:0;transform:translateY(-6px);visibility:hidden;pointer-events:none;
    transition:opacity .14s ease,transform .14s ease;
  }
  .hovers.on{opacity:1;transform:translateY(0);visibility:visible;}
  .hovers img{width:82px;height:116px;object-fit:cover;border-radius:9px;background:var(--soft);flex:0 0 82px;}
  .hovers .hc{min-width:0;flex:1;}
  .hovers .hc-t{font-size:13.5px;font-weight:600;line-height:1.35;}
  .hovers .hc-jp{font-size:11.5px;color:#94A3B8;margin-top:2px;}
  .hovers .hc-m{font-size:11.5px;color:var(--sub);margin-top:6px;display:flex;flex-wrap:wrap;gap:4px 10px;}
  .hovers .hc-m b{color:#334155;font-weight:600;}
  .hovers .hc-d{
    font-size:12px;line-height:1.62;color:#475569;margin-top:7px;padding-top:7px;
    border-top:1px dashed var(--line);
    display:-webkit-box;-webkit-line-clamp:4;-webkit-box-orient:vertical;overflow:hidden;
  }
  .hovers .hc-src{font-size:10.5px;color:#B6C2D2;margin-top:5px;}
  .score{font-variant-numeric:tabular-nums;font-weight:600;}
  .empty{padding:26px;text-align:center;color:var(--sub);font-size:13px;}
  .more{padding:13px;text-align:center;border-top:1px solid #F4F7FB;display:flex;gap:10px;justify-content:center;align-items:center;}
  .more button{
    border:1px solid var(--line);background:#fff;color:#475569;cursor:pointer;
    padding:7px 16px;border-radius:9px;font-size:12.5px;font-family:inherit;
  }
  .more button:hover{color:var(--brand);border-color:#BFD3F5;}
  .more button.ghost{background:transparent;border-color:transparent;color:var(--brand);}
  .more .done{font-size:12px;color:var(--sub);}
  footer{margin-top:18px;font-size:11.5px;color:var(--sub);line-height:1.8;}
  @media (max-width:1100px){
    .layout{flex-direction:column;}
    .side{position:static;flex:1 1 auto;width:100%;max-height:none;box-shadow:none;}
    .grid{grid-template-columns:1fr;}
    .kpis{grid-template-columns:repeat(2,1fr);}
  }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>2023–2026 日本新番数据观察</h1>
    <p>样本 807 部日本 TV 动画｜数据来源：AniList API + 哔哩哔哩番剧搜索接口｜评分为 AniList 社区评分（10 分制）｜支持关键词检索与多维筛选</p>
  </header>

  <div class="layout">
  <aside class="panel side">
    <div class="field">
      <div class="search">
        <span>🔍</span>
        <input id="q" type="search" placeholder="检索：中文名/日文名/罗马音"/>
      </div>
    </div>
    <div class="field"><span class="label">年份</span><div class="chips" id="years"></div></div>
    <div class="field"><span class="label">季度</span><div class="chips" id="seasons"></div></div>
    <div class="field"><span class="label">题材</span><div class="chips" id="genres"></div></div>
    <div class="field"><span class="label">原作</span><div class="chips" id="sources"></div></div>
    <div class="field">
      <span class="label">制作公司</span>
      <select id="studio"><option value="">全部制作公司</option></select>
    </div>
    <div class="field">
      <span class="label">评分下限</span>
      <select id="minscore">
        <option value="0">不限评分</option>
        <option value="6">评分 ≥ 6.0</option>
        <option value="7">评分 ≥ 7.0</option>
        <option value="7.5">评分 ≥ 7.5</option>
        <option value="8">评分 ≥ 8.0</option>
      </select>
    </div>
    <button class="reset" id="reset">清空条件</button>
    <div class="cond" id="cond">当前为全部样本</div>
  </aside>

  <main class="content">

  <div class="kpis">
    <div class="kpi"><span>作品数</span><strong id="k-n">–<em>部</em></strong></div>
    <div class="kpi"><span>平均分</span><strong id="k-avg">–</strong></div>
    <div class="kpi"><span>评分中位数</span><strong id="k-med">–</strong></div>
    <div class="kpi"><span>8 分以上</span><strong id="k-r8">–<em>%</em></strong></div>
  </div>

  <div class="grid">
    <section class="card wide">
      <h3>季度产量与平均分 <span class="meta" id="m-season"></span></h3>
      <p class="hint">柱为当季作品数（左轴），折线为当季平均分（右轴）｜<b>点击柱条下钻到该季度</b></p>
      __SEASON_CHART__
    </section>
    <section class="card">
      <h3>评分分布 <span class="meta" id="m-score"></span></h3>
      <p class="hint">按 0.5 分一箱统计，可看口碑集中度与长尾｜<b>点击柱条筛出该分数段</b></p>
      __SCORE_CHART__
    </section>
    <section class="card">
      <h3>题材覆盖 Top10 <span class="meta" id="m-genre"></span></h3>
      <p class="hint">多标签口径：一部作品可属多个题材，故为覆盖率｜<b>点击柱条选中该题材</b></p>
      __GENRE_CHART__
    </section>
    <section class="card">
      <h3>制作公司产量 Top10 <span class="meta" id="m-studio"></span></h3>
      <p class="hint">仅统计有主制作公司的记录｜<b>点击柱条筛出该公司</b></p>
      __STUDIO_CHART__
    </section>
    <section class="card">
      <h3>原作类型构成 <span class="meta" id="m-source"></span></h3>
      <p class="hint">改编与原创的比例关系</p>
      __SOURCE_CHART__
    </section>
    <section class="card wide">
      <h3>评分 Top10 作品 <span class="meta" id="m-top"></span></h3>
      <p class="hint">按全球评分排序，同分看热度｜<b>点击柱条在新标签打开 AniList 详情页</b></p>
      __TOP_CHART__
    </section>
  </div>

  <section class="result">
    <div class="head">
      <h3>筛选结果<span class="tip">鼠标停在行上看封面与简介｜点击作品名在 AniList 查看详情</span></h3>
      <span class="count" id="count"></span>
    </div>
    <div id="table-box"></div>
  </section>

  <footer>
    口径说明：评分缺失的作品不参与均分与分布统计；题材为多标签，覆盖率之和大于 100%；
    2026 年秋冬档部分作品尚未开播；中文译名仅覆盖已引进作品，无译名时显示日文原名。
  </footer>
  </main>
  </div>

  <div class="hovers" id="hov">
    <img id="hov-img" alt="封面"/>
    <div class="hc">
      <div class="hc-t" id="hov-t"></div>
      <div class="hc-jp" id="hov-jp"></div>
      <div class="hc-m" id="hov-m"></div>
      <div class="hc-d" id="hov-d"></div>
      <div class="hc-src" id="hov-src"></div>
    </div>
  </div>
</div>

<script>
const DATA = __DATA__;
const KPI0 = __KPI__;
const SHORT = {冬季:'冬', 春季:'春', 夏季:'夏', 秋季:'秋'};
const SEASONS = ['冬季','春季','夏季','秋季'];
const YEARS = ['2023','2024','2025','2026'];
const N_BINS = 12;

const state = {
  q: '',
  years: new Set(),
  seasons: new Set(),
  genres: new Set(),
  sources: new Set(),
  studio: '',
  minScore: 0,
  bin: null          // 评分分布下钻：[lo, hi)，null 表示不限
};

/* ---------------- 工具 ---------------- */
const $ = id => document.getElementById(id);
const pct = (a, b) => b ? (a / b * 100).toFixed(1) : '0.0';
const fmt1 = v => (Math.round(v * 10) / 10).toFixed(1);

function seasonLabelsOf(selectedYears) {
  const ys = selectedYears.length ? selectedYears.slice().sort() : YEARS.slice();
  const labels = [];
  ys.forEach(y => SEASONS.forEach(s => labels.push(y.slice(-2) + SHORT[s])));
  return labels;
}

/* ---------------- 筛选 ---------------- */
function filtered() {
  const q = state.q.trim().toLowerCase();
  return DATA.filter(r => {
    if (state.years.size && !state.years.has(String(r.y))) return false;
    if (state.seasons.size && !state.seasons.has(r.s)) return false;
    if (state.sources.size && !state.sources.has(r.src)) return false;
    if (state.studio && r.stu !== state.studio) return false;
    if (state.minScore && !(r.sc !== null && r.sc >= state.minScore)) return false;
    if (state.bin && !(r.sc !== null && r.sc >= state.bin[0] && r.sc < state.bin[1])) return false;
    if (state.genres.size && !r.g.some(g => state.genres.has(g))) return false;
    if (q) {
      const hay = (r.k || ((r.n + ' ' + r.jp + ' ' + r.ro).toLowerCase()));
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

/* ---------------- 聚合 ---------------- */
function aggregate(rows) {
  const scores = rows.map(r => r.sc).filter(v => v !== null).sort((a, b) => a - b);
  const n = rows.length;
  const avg = scores.length ? scores.reduce((a, b) => a + b, 0) / scores.length : 0;
  const median = scores.length
    ? (scores.length % 2 ? scores[(scores.length - 1) / 2]
       : (scores[scores.length / 2 - 1] + scores[scores.length / 2]) / 2)
    : 0;
  const n8 = scores.filter(v => v >= 8).length;

  // 季度：按当前已选年份展开，未选年份则展开全部 4 年
  const ySel = [...state.years];
  const yearsForAxis = ySel.length ? ySel : YEARS;
  const labels = [], counts = [], avgs = [], labelMeta = [];
  yearsForAxis.slice().sort().forEach(y => {
    SEASONS.forEach(s => {
      const sub = rows.filter(r => String(r.y) === y && r.s === s);
      labels.push(y.slice(-2) + SHORT[s]);
      labelMeta.push([y, s]);
      counts.push(sub.length);
      const ss = sub.map(r => r.sc).filter(v => v !== null);
      avgs.push(ss.length ? +(ss.reduce((a, b) => a + b, 0) / ss.length).toFixed(2) : null);
    });
  });

  // 评分分布
  const bins = new Array(N_BINS).fill(0);
  scores.forEach(v => {
    const i = Math.floor((v - 3.5) / 0.5);
    if (i >= 0 && i < N_BINS) bins[i] += 1;
  });

  // 题材 Top10
  const gc = {};
  rows.forEach(r => r.g.forEach(g => { gc[g] = (gc[g] || 0) + 1; }));
  const gTop = Object.entries(gc).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 10);

  // 公司 Top10
  const sc2 = {};
  rows.forEach(r => { if (r.stu) sc2[r.stu] = (sc2[r.stu] || 0) + 1; });
  const sTop = Object.entries(sc2).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 10);

  // 原作类型
  const pc = {};
  rows.forEach(r => { const k = r.src || '未知'; pc[k] = (pc[k] || 0) + 1; });

  // 评分 Top10 作品（同分按名称稳定排序）
  const topRows = rows.filter(r => r.sc !== null)
    .sort((a, b) => (b.sc - a.sc) || (a.n || a.jp).localeCompare(b.n || b.jp, 'zh'))
    .slice(0, 10);

  return { n, avg, median, n8, rate8: scores.length ? n8 / scores.length * 100 : 0,
           labels, counts, avgs, labelMeta, bins, gTop, sTop, pc, topRows };
}

/* ---------------- 图表更新 ---------------- */
/* 思路：把 pyecharts 生成的完整 option 各存一份（BASE），筛选时深拷贝出来只改数据数组，
   再用 setOption(option, true) 整体替换。这样既保留 pyecharts 的全部样式，
   又避免默认增量合并造成的坐标轴与数据错位（如 16 个类目配 4 组数据）。 */
function inst(id) {
  const dom = $(id);
  return dom ? echarts.getInstanceByDom(dom) : null;
}

const CHART_IDS = ['c_season', 'c_score', 'c_genre', 'c_studio', 'c_source', 'c_top'];
const BASE = {};
let LAST_META = [];
let LAST_COUNTS = [];   // 季度图当前类目对应的 [年, 季]
let TOPROWS = [];     // 评分 Top10 当前（已反转）的记录，点击时按 dataIndex 取
CHART_IDS.forEach(id => {
  const i = inst(id);
  if (i) BASE[id] = JSON.parse(JSON.stringify(i.getOption()));
  if (i) i.getZr().setCursorStyle('pointer');   // 图表可点击，鼠标呈手型
});

function apply(id, mutate) {
  const i = inst(id);
  if (!i || !BASE[id]) return;
  const o = JSON.parse(JSON.stringify(BASE[id]));
  mutate(o);
  i.setOption(o, true);   // true = notMerge，整体替换
}

function paint(a) {
  apply('c_season', o => {
    o.xAxis[0].data = a.labels;
    o.series[0].data = a.counts;
    if (o.series[1]) o.series[1].data = a.avgs;
  });

  apply('c_score', o => { o.series[0].data = a.bins; });

  apply('c_genre', o => {
    o.yAxis[0].data = a.gTop.map(x => x[0]).reverse();
    o.series[0].data = a.gTop.map(x => x[1]).reverse();
  });

  apply('c_studio', o => {
    o.yAxis[0].data = a.sTop.map(x => x[0]).reverse();
    o.series[0].data = a.sTop.map(x => x[1]).reverse();
  });

  apply('c_source', o => {
    o.series[0].data = Object.entries(a.pc)
      .sort((x, y) => y[1] - x[1])
      .map(([k, v]) => ({ name: k, value: v }));
  });

  // 评分 Top10：横向条形，ECharts 类目自下而上，故反转
  const tr = a.topRows.slice().reverse();
  TOPROWS = tr;
  apply('c_top', o => {
    o.yAxis[0].data = tr.map(r => r.n || r.jp);
    o.series[0].data = tr.map(r => r.sc.toFixed(1));
    // 分数普遍集中在高位，动态收窄坐标轴起点，否则柱子长度都一样看不出差距
    o.xAxis[0].min = tr.length ? Math.max(0, Math.floor(Math.min(...tr.map(r => r.sc)) * 2) / 2 - 0.5) : 0;
    o.xAxis[0].max = 10;
  });

  LAST_META = a.labelMeta;
  LAST_COUNTS = a.counts;    // 空季度柱不响应点击   // 季度柱点击时用 dataIndex 找回「年 + 季」
}

/* ---------------- 文案与表格 ---------------- */
function texts(a) {
  $('k-n').innerHTML = a.n + '<em>部</em>';
  $('k-avg').textContent = a.n ? a.avg.toFixed(2) : '–';
  $('k-med').textContent = a.n ? a.median.toFixed(2) : '–';
  $('k-r8').innerHTML = (a.n ? a.rate8.toFixed(0) : '–') + '<em>%</em>';

  $('m-season').textContent = `共 ${a.counts.reduce((x, y) => x + y, 0)} 部`;
  $('m-score').textContent = a.n ? `中位数 ${a.median.toFixed(1)} 分，8 分以上 ${a.n8} 部` : '';
  $('m-genre').textContent = a.gTop.length ? `首位：${a.gTop[0][0]}（${a.gTop[0][1]} 部）` : '';
  $('m-studio').textContent = a.sTop.length ? `首位：${a.sTop[0][0]}（${a.sTop[0][1]} 部）` : '';
  $('m-source').textContent = a.pc['漫画改编'] ? `漫画改编占 ${pct(a.pc['漫画改编'], a.n)}%` : '';
  $('m-top').textContent = a.topRows.length
    ? `榜首：${a.topRows[0].n || a.topRows[0].jp}（${a.topRows[0].sc.toFixed(1)} 分）` : '';

  const conds = [];
  if (state.q.trim()) conds.push(`关键词「${state.q.trim()}」`);
  if (state.years.size) conds.push([...state.years].sort().join('/'));
  if (state.seasons.size) conds.push([...state.seasons].join('/'));
  if (state.genres.size) conds.push([...state.genres].join('/'));
  if (state.sources.size) conds.push([...state.sources].join('/'));
  if (state.studio) conds.push(state.studio);
  if (state.minScore) conds.push('评分≥' + state.minScore);
  if (state.bin) conds.push(`评分 ${state.bin[0]}–${state.bin[1]}`);
  $('cond').textContent = conds.length ? '当前条件：' + conds.join(' · ') : '当前为全部样本';
}

const PAGE = 50;          // 结果表首屏条数
let shown = PAGE;         // 当前已展示条数
let lastSig = '';         // 上次渲染时的筛选条件签名，用于判断是否需要重置分页
let DISPLAYED = [];       // 当前表格里实际渲染的记录，悬停时按行号取用

function table(rows) {
  const box = $('table-box');
  hideCard();                       // 表格重绘时收起悬停卡，避免指向已消失的行
  $('count').textContent = `命中 ${rows.length} 部 / 共 ${DATA.length} 部`;
  if (!rows.length) {
    box.innerHTML = '<div class="empty">没有符合当前条件的作品，试试放宽筛选</div>';
    return;
  }
  const all = rows.slice().sort((a, b) => (b.sc ?? -1) - (a.sc ?? -1));
  const list = all.slice(0, shown);
  DISPLAYED = list;
  let html = '<table><thead><tr><th>作品</th><th>年份</th><th>季度</th><th>评分</th><th>话数</th><th>制作公司</th><th>原作</th></tr></thead><tbody>';
  list.forEach((r, i) => {
    const name = r.n || r.jp;
    const jp = r.n && r.jp && r.n !== r.jp ? `<span class="tjp">${r.jp}</span>` : '';
    const url = r.aid ? `https://anilist.co/anime/${r.aid}/` : '';
    const nameHtml = url
      ? `<a href="${url}" target="_blank" rel="noopener noreferrer" title="在 AniList 查看详情">${esc(name)}<i class="ext">↗</i></a>`
      : esc(name);
    html += `<tr data-i="${i}">
      <td><span class="tname">${nameHtml}</span>${jp}</td>
      <td>${r.y}</td><td>${r.s}</td>
      <td class="score">${r.sc === null ? '–' : r.sc.toFixed(1)}</td>
      <td>${r.ep === null ? '–' : r.ep}</td>
      <td>${esc(r.stu || '–')}</td><td>${esc(r.src || '–')}</td>
    </tr>`;
  });
  html += '</tbody></table>';

  // 底部：未展示完时给「显示更多 / 显示全部」，全部展示后给一行提示
  if (all.length > shown) {
    html += `<div class="more">
      <button id="more-btn">显示更多（已显示 ${list.length} / ${all.length}）</button>
      <button id="all-btn" class="ghost">显示全部</button>
    </div>`;
  } else if (all.length > PAGE) {
    html += `<div class="more"><span class="done">已显示全部 ${all.length} 部</span></div>`;
  }
  box.innerHTML = html;

  const moreBtn = document.getElementById('more-btn');
  if (moreBtn) moreBtn.addEventListener('click', () => { shown += PAGE; table(filtered()); });
  const allBtn = document.getElementById('all-btn');
  if (allBtn) allBtn.addEventListener('click', () => { shown = all.length; table(filtered()); });
}

function esc(s) {
  return String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
}

/* ---------------- 结果行悬停卡 ---------------- */
/* 卡片是 fixed 定位的浮层而非「把行撑高」：展开会挤动下面的行，
   鼠标容易被推走导致闪烁，浮层则不会触发重排。 */
let hoverTr = null, hoverTimer = null;

function hideCard() {
  if (hoverTimer) { clearTimeout(hoverTimer); hoverTimer = null; }
  hoverTr = null;
  const c = $('hov');
  if (c) c.classList.remove('on');
}

function fillCard(r) {
  const img = $('hov-img');
  if (r.cov) {
    img.src = r.cov;
    img.style.display = '';
  } else {
    img.removeAttribute('src');
    img.style.display = 'none';
  }
  $('hov-t').textContent = r.n || r.jp;
  $('hov-jp').textContent = (r.n && r.jp && r.n !== r.jp) ? r.jp : '';
  const bits = [
    `${r.y} ${r.s}`,
    r.ep ? `${r.ep} 话` : '',
    r.stu || '',
    (r.g || []).slice(0, 3).join(' / ')
  ].filter(Boolean).map(b => `<span>${esc(b)}</span>`);
  if (r.sc !== null) bits.push(`<span>评分 <b>${r.sc.toFixed(1)}</b></span>`);
  $('hov-m').innerHTML = bits.join('');
  $('hov-d').textContent = r.desc || '暂无中文简介。';
  $('hov-src').textContent = (r.tr ? '译名为机器翻译' : '')
    + (r.desc ? (r.tr ? '；' : '') + '简介由 AniList 原文机器翻译' : '封面：AniList');
}

function placeCard(tr) {
  const card = $('hov');
  card.classList.add('on');            // 先显示再量高度，才能判断放上还是放下
  const b = tr.getBoundingClientRect();
  const h = card.offsetHeight, w = card.offsetWidth;
  let top = b.bottom + 6;
  if (top + h > window.innerHeight - 10) top = Math.max(10, b.top - h - 6);
  const left = Math.min(Math.max(12, b.left + 16), window.innerWidth - w - 12);
  card.style.top = top + 'px';
  card.style.left = left + 'px';
}

$('table-box').addEventListener('mouseover', e => {
  const tr = e.target.closest('tr[data-i]');
  if (!tr || tr === hoverTr) return;   // 同一行内移动不重绘
  hoverTr = tr;
  if (hoverTimer) clearTimeout(hoverTimer);
  // 稍微延迟，快速划过整张表时不至于一路闪卡片
  hoverTimer = setTimeout(() => {
    const r = DISPLAYED[+tr.dataset.i];
    if (r) { fillCard(r); placeCard(tr); }
  }, 90);
});
$('table-box').addEventListener('mouseleave', hideCard);
window.addEventListener('scroll', hideCard, { passive: true });

/* ---------------- 渲染主流程 ---------------- */
let timer = null;

// 把当前筛选条件压成签名：条件一变，结果表的分页就回到首屏
function sigOf() {
  return JSON.stringify([
    state.q, [...state.years].sort(), [...state.seasons].sort(),
    [...state.genres].sort(), [...state.sources].sort(),
    state.studio, state.minScore, state.bin ? state.bin.join('-') : ''
  ]);
}

function render() {
  const sig = sigOf();
  if (sig !== lastSig) { shown = PAGE; lastSig = sig; }
  const rows = filtered();
  const a = aggregate(rows);
  paint(a);
  texts(a);
  table(rows);
}
function schedule() {
  // 16ms 防抖：打字时不必每键全量重绘；用 setTimeout 而非 requestAnimationFrame，
  // 避免页面在后台标签页时被节流、导致筛选看起来没反应
  if (timer) clearTimeout(timer);
  timer = setTimeout(render, 16);
}

/* ---------------- 控件初始化 ---------------- */
function chip(text, on, onClick) {
  const b = document.createElement('button');
  b.className = 'chip' + (on ? ' on' : '');
  b.textContent = text;
  b.addEventListener('click', () => { onClick(); schedule(); });
  return b;
}

function initChips() {
  const yBox = $('years');
  YEARS.forEach(y => yBox.appendChild(chip(y, false, () => toggle(state.years, y, yBox, y))));
  yBox.appendChild(chip('全部', true, () => {
    state.years.clear();
    [...yBox.children].forEach(c => c.classList.remove('on'));
    yBox.lastChild.classList.add('on');
  }));

  const sBox = $('seasons');
  SEASONS.forEach(s => sBox.appendChild(chip(s, false, () => toggle(state.seasons, s, sBox, s))));
  sBox.appendChild(chip('全部', true, () => {
    state.seasons.clear();
    [...sBox.children].forEach(c => c.classList.remove('on'));
    sBox.lastChild.classList.add('on');
  }));

  // 题材：按全量样本取 Top12 生成筛选项
  const gc = {};
  DATA.forEach(r => r.g.forEach(g => { gc[g] = (gc[g] || 0) + 1; }));
  const topGenres = Object.entries(gc).sort((a, b) => b[1] - a[1]).slice(0, 12).map(x => x[0]);
  const gBox = $('genres');
  topGenres.forEach(g => gBox.appendChild(chip(g, false, () => {
    state.genres.has(g) ? state.genres.delete(g) : state.genres.add(g);
    [...gBox.children].forEach(c => { if (c.textContent === g) c.classList.toggle('on', state.genres.has(g)); });
  })));

  // 原作类型
  const pc = {};
  DATA.forEach(r => { const k = r.src || '其他'; pc[k] = (pc[k] || 0) + 1; });
  const srcs = Object.entries(pc).sort((a, b) => b[1] - a[1]).map(x => x[0]);
  const pBox = $('sources');
  srcs.forEach(s => pBox.appendChild(chip(s, false, () => {
    state.sources.has(s) ? state.sources.delete(s) : state.sources.add(s);
    [...pBox.children].forEach(c => { if (c.textContent === s) c.classList.toggle('on', state.sources.has(s)); });
  })));

  // 制作公司下拉：全量 Top30
  const sc = {};
  DATA.forEach(r => { if (r.stu) sc[r.stu] = (sc[r.stu] || 0) + 1; });
  const sel = $('studio');
  Object.entries(sc).sort((a, b) => b[1] - a[1]).slice(0, 30).forEach(([name, n]) => {
    const o = document.createElement('option');
    o.value = name;
    o.textContent = `${name}（${n} 部）`;
    sel.appendChild(o);
  });
}

function toggle(set, val, box, label) {
  // 「全部」按钮与具体选项互斥：选具体项时自动熄灭「全部」
  if (set.has(val)) set.delete(val);
  else {
    set.add(val);
    [...box.children].forEach(c => { if (c.textContent === '全部') c.classList.remove('on'); });
  }
  [...box.children].forEach(c => { if (c.textContent === label) c.classList.toggle('on', set.has(val)); });
  if (!set.size) [...box.children].forEach(c => { if (c.textContent === '全部') c.classList.add('on'); });
}

/* ---------------- 图表点击：联动与下钻 ---------------- */
/* 让筛选按钮组跟着 state 亮灭：图上下钻后，上方 chips 也要同步 */
function syncChips(box, set) {
  [...box.children].forEach(c => {
    const on = c.textContent === '全部' ? set.size === 0 : set.has(c.textContent);
    c.classList.toggle('on', on);
  });
}

function selectStudio(name) {
  const sel = $('studio');
  // 下钻出来的公司可能不在下拉的 Top30 里，缺了就补一个选项
  if (name && ![...sel.options].some(o => o.value === name)) {
    const o = document.createElement('option');
    o.value = name;
    o.textContent = name;
    sel.appendChild(o);
  }
  sel.value = name || '';
}

const BINS = Array.from({ length: N_BINS }, (_, i) => [3.5 + i * 0.5, 4 + i * 0.5]);

function onChart(id, fn) {
  const i = inst(id);
  if (i) i.on('click', fn);
}

// 季度柱 → 下钻到「该年该季」；再点同一根柱回到全部
onChart('c_season', p => {
  const meta = LAST_META[p.dataIndex];
  if (!meta || !LAST_COUNTS[p.dataIndex]) return;   // 空季度不响应，免得点了只剩空表
  const [y, s] = meta;
  const same = state.years.size === 1 && state.years.has(String(y))
            && state.seasons.size === 1 && state.seasons.has(s);
  state.years.clear(); state.seasons.clear();
  if (!same) { state.years.add(String(y)); state.seasons.add(s); }
  syncChips($('years'), state.years);
  syncChips($('seasons'), state.seasons);
  schedule();
});

// 评分分布柱 → 只看该分数段；再点同一根柱取消
onChart('c_score', p => {
  const b = BINS[p.dataIndex];
  if (!b) return;
  state.bin = (state.bin && state.bin[0] === b[0]) ? null : b;
  schedule();
});

// 题材柱 → 选中/取消该题材（和题材 chips 同一份状态，双向同步）
onChart('c_genre', p => {
  const box = $('genres');
  if (![...box.children].some(c => c.textContent === p.name)) return;
  toggle(state.genres, p.name, box, p.name);
  schedule();
});

// 公司柱 → 下拉框筛出该公司；再点同一根柱取消
onChart('c_studio', p => {
  if (!p.name) return;
  state.studio = state.studio === p.name ? '' : p.name;
  selectStudio(state.studio);
  schedule();
});

// 评分 Top10 柱 → 新标签打开该作品的 AniList 详情页
onChart('c_top', p => {
  const r = TOPROWS[p.dataIndex];
  if (r && r.aid) window.open(`https://anilist.co/anime/${r.aid}/`, '_blank', 'noopener');
});

$('q').addEventListener('input', e => { state.q = e.target.value; schedule(); });
$('studio').addEventListener('change', e => { state.studio = e.target.value; schedule(); });
$('minscore').addEventListener('change', e => { state.minScore = parseFloat(e.target.value); schedule(); });
$('reset').addEventListener('click', () => {
  state.q = ''; $('q').value = '';
  state.years.clear(); state.seasons.clear(); state.genres.clear(); state.sources.clear();
  state.studio = ''; $('studio').value = '';
  state.minScore = 0; $('minscore').value = '0';
  state.bin = null;
  document.querySelectorAll('.chip').forEach(c => c.classList.remove('on'));
  document.querySelectorAll('.chip').forEach(c => { if (c.textContent === '全部') c.classList.add('on'); });
  schedule();
});

window.addEventListener('resize', () => {
  ['c_season','c_score','c_genre','c_studio','c_source','c_top'].forEach(id => {
    const i = inst(id);
    if (i) i.resize();
  });
});

initChips();
render();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    main()