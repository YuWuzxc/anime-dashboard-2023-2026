# -*- coding: utf-8 -*-
"""
build_pyecharts_dashboard.py
============================
用 Python + pyecharts 生成《2023–2026 日本新番数据观察》交互式仪表板。

设计思路
--------
1. 数据层：直接读取 build_dataset.py 产出的 data/anime_2023_2026.csv（807 部）。
2. 图表层：对「全部 / 2023 / 2024 / 2025 / 2026」五种筛选状态，各生成 5 张图
   （季度产量与均分、评分分布、题材 Top10、制作公司 Top10、原作类型）。
3. 交互层：五种状态的图表预先渲染成独立面板，前端按钮切换面板并调用
   ECharts 的 resize()，实现「全局年份筛选」；每张图内部保留图例开关与
   tooltip 悬停，作为二级交互。

这样做的原因：pyecharts 生成的是静态 HTML，跨图联动若靠 setOption 动态替换
容易丢失交互状态；预先渲染 + 面板切换最稳，且完全离线可用（仅依赖 ECharts 脚本）。
"""

import json
import re
from pathlib import Path

import pandas as pd
from pyecharts import options as opts
from pyecharts.charts import Bar, Line, Pie
from pyecharts.commons.utils import JsCode
from pyecharts.globals import CurrentConfig

# ---------------------------------------------------------------- 路径与常量
ROOT = Path(__file__).resolve().parent.parent
CSV = ROOT / "data" / "anime_2023_2026.csv"
OUT = ROOT / "日本新番数据看板_pyecharts.html"

# 统一配色：主色蓝、辅色青绿、强调橙、点缀紫
C_MAIN, C_BLUE2, C_GREEN, C_ORANGE, C_PURPLE = "#3B82F6", "#60A5FA", "#10B981", "#F59E0B", "#8B5CF6"
PALETTE = ["#3B82F6", "#10B981", "#F59E0B", "#8B5CF6", "#EC4899", "#06B6D4", "#F97316", "#64748B"]

# 季度固定顺序，避免按字母序排乱
SEASON_ORDER = ["冬季", "春季", "夏季", "秋季"]
SHORT = {"冬季": "冬", "春季": "春", "夏季": "夏", "秋季": "秋"}

# 五种筛选状态
STATES = [
    ("all", "全部年份"),
    ("2023", "2023"),
    ("2024", "2024"),
    ("2025", "2025"),
    ("2026", "2026"),
]


# ---------------------------------------------------------------- 数据准备
def load_data() -> pd.DataFrame:
    """读取数据集，并把题材字段拆成列表，方便后续统计。"""
    df = pd.read_csv(CSV, encoding="utf-8-sig")
    df["题材列表"] = df["题材"].fillna("").apply(lambda s: [t for t in s.split("/") if t])
    return df


def kpi_of(df: pd.DataFrame) -> dict:
    """计算单个筛选状态下的 4 个核心指标。"""
    score = df["全球评分"].dropna()
    n8 = int((score >= 8).sum())
    return {
        "n": len(df),
        "avg": round(float(score.mean()), 2) if len(score) else 0,
        "median": round(float(score.median()), 2) if len(score) else 0,
        "n8_rate": round(n8 / len(score) * 100, 1) if len(score) else 0,
        "n8": n8,
    }


def season_series(df: pd.DataFrame, year: str):
    """季度产量 + 平均分。全部年份返回 16 个季度，单年份返回该年 4 个季度。"""
    if year == "all":
        labels = [f"{y % 100:02d}{SHORT[s]}" for y in range(2023, 2027) for s in SEASON_ORDER]
        keys = [f"{y} {s}" for y in range(2023, 2027) for s in SEASON_ORDER]
    else:
        labels = [SHORT[s] for s in SEASON_ORDER]
        keys = [f"{year} {s}" for s in SEASON_ORDER]

    cnt = df["季度标签"].value_counts()
    avg = df.groupby("季度标签")["全球评分"].mean()
    counts = [int(cnt.get(k, 0)) for k in keys]
    avgs = [round(float(avg.get(k, 0)), 2) if k in avg.index else None for k in keys]
    return labels, counts, avgs


def score_bins(df: pd.DataFrame):
    """评分分布：按 0.5 分一箱切片，统计每箱作品数。"""
    s = df["全球评分"].dropna()
    edges = [3.5 + 0.5 * i for i in range(12)]  # 3.5 ~ 9.0
    labels, counts = [], []
    for lo in edges:
        hi = lo + 0.5
        labels.append(f"{lo:g}–{hi:g}")
        counts.append(int(((s >= lo) & (s < hi)).sum()))
    return labels, counts


def genre_top(df: pd.DataFrame, k: int = 10):
    """题材覆盖 Top K（一部作品可多标签，故为覆盖率口径）。"""
    cnt = {}
    for arr in df["题材列表"]:
        for t in arr:
            cnt[t] = cnt.get(t, 0) + 1
    items = sorted(cnt.items(), key=lambda x: x[1], reverse=True)[:k]
    total = len(df)
    return [i[0] for i in items], [i[1] for i in items], [round(i[1] / total * 100, 1) for i in items]


def studio_top(df: pd.DataFrame, k: int = 10):
    """制作公司产量 Top K，附带各家平均分。"""
    d = df.dropna(subset=["主制作公司"])
    grp = d.groupby("主制作公司")
    cnt = grp.size().sort_values(ascending=False).head(k)
    avg = grp["全球评分"].mean()
    names = list(cnt.index)
    return names, [int(v) for v in cnt.values], [round(float(avg.get(n, 0)), 2) for n in names]


def source_pie(df: pd.DataFrame):
    """原作类型构成（比例型数据用环形图）。"""
    vc = df["原作类型"].fillna("未知").value_counts()
    return list(vc.index), [int(v) for v in vc.values]


# ---------------------------------------------------------------- 图表构建
def chart_season(df: pd.DataFrame, year: str) -> Bar:
    labels, counts, avgs = season_series(df, year)
    bar = (
        Bar(init_opts=opts.InitOpts(width="100%", height="340px", bg_color="transparent"))
        .add_xaxis(labels)
        .add_yaxis(
            "作品数",
            counts,
            yaxis_index=0,
            itemstyle_opts=opts.ItemStyleOpts(
                color=JsCode(
                    "new echarts.graphic.LinearGradient(0,0,0,1,[{offset:0,color:'#60A5FA'},{offset:1,color:'#BFDBFE'}])"
                ),
                border_radius=[4, 4, 0, 0],
            ),
            label_opts=opts.LabelOpts(is_show=True, position="top", font_size=10, color="#475569"),
            bar_max_width=26,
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
            xaxis_opts=opts.AxisOpts(axislabel_opts=opts.LabelOpts(font_size=11, color="#64748B", rotate=0)),
            yaxis_opts=opts.AxisOpts(
                name="部数",
                min_=0,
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
            symbol_size=7,
            itemstyle_opts=opts.ItemStyleOpts(color=C_ORANGE),
            linestyle_opts=opts.LineStyleOpts(width=2.5, color=C_ORANGE),
            label_opts=opts.LabelOpts(is_show=False),
        )
    )
    bar.overlap(line)
    return bar


def chart_score(df: pd.DataFrame) -> Bar:
    labels, counts = score_bins(df)
    bar = (
        Bar(init_opts=opts.InitOpts(width="100%", height="340px", bg_color="transparent"))
        .add_xaxis(labels)
        .add_yaxis(
            "作品数",
            counts,
            itemstyle_opts=opts.ItemStyleOpts(color=C_GREEN, border_radius=[4, 4, 0, 0]),
            label_opts=opts.LabelOpts(is_show=True, position="top", font_size=10, color="#475569"),
            bar_max_width=30,
        )
        .set_global_opts(
            xaxis_opts=opts.AxisOpts(
                name="全球评分",
                name_location="middle",
                name_gap=28,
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
    # 45° 旋转的分数刻度较长，右侧留白避免最后一个区间被裁切
    bar.options["grid"] = {"left": 60, "right": 34, "top": 30, "bottom": 46}
    return bar


def chart_genre(df: pd.DataFrame) -> Bar:
    names, counts, rates = genre_top(df)
    formatter = JsCode(
        "function(p){var R=%s;return p.name+'<br/>作品数：'+p.value+' 部<br/>覆盖率：'+R[p.dataIndex]+'%%';}"
        % json.dumps(rates, ensure_ascii=False)
    )
    bar = (
        Bar(init_opts=opts.InitOpts(width="100%", height="340px", bg_color="transparent"))
        .add_xaxis(names[::-1])
        .add_yaxis(
            "作品数",
            counts[::-1],
            itemstyle_opts=opts.ItemStyleOpts(color=C_PURPLE, border_radius=[0, 4, 4, 0]),
            label_opts=opts.LabelOpts(is_show=True, position="right", font_size=10, color="#475569"),
            bar_max_width=18,
        )
        .reversal_axis()
        .set_global_opts(
            xaxis_opts=opts.AxisOpts(
                name="部数",
                name_location="middle",
                name_gap=24,
                axislabel_opts=opts.LabelOpts(font_size=10, color="#94A3B8"),
                splitline_opts=opts.SplitLineOpts(linestyle_opts=opts.LineStyleOpts(color="#F1F5F9")),
            ),
            yaxis_opts=opts.AxisOpts(
                axislabel_opts=opts.LabelOpts(font_size=11, color="#475569")
            ),
            legend_opts=opts.LegendOpts(is_show=False),
            tooltip_opts=opts.TooltipOpts(trigger="item", formatter=formatter),
        )
    )
    # pyecharts 的 Bar 不暴露 grid_opts，直接补 grid 配置，给左侧标签留出空间
    bar.options["grid"] = {"left": 122, "right": 46, "top": 18, "bottom": 44}
    return bar


def chart_studio(df: pd.DataFrame) -> Bar:
    names, counts, avgs = studio_top(df)
    formatter = JsCode(
        "function(p){var A=%s;return p.name+'<br/>产量：'+p.value+' 部<br/>平均分：'+A[p.dataIndex].toFixed(2);}"
        % json.dumps(avgs)
    )
    bar = (
        Bar(init_opts=opts.InitOpts(width="100%", height="340px", bg_color="transparent"))
        .add_xaxis(names[::-1])
        .add_yaxis(
            "产量",
            counts[::-1],
            itemstyle_opts=opts.ItemStyleOpts(color=C_BLUE2, border_radius=[0, 4, 4, 0]),
            label_opts=opts.LabelOpts(is_show=True, position="right", font_size=10, color="#475569"),
            bar_max_width=18,
        )
        .reversal_axis()
        .set_global_opts(
            xaxis_opts=opts.AxisOpts(
                name="部数",
                name_location="middle",
                name_gap=24,
                axislabel_opts=opts.LabelOpts(font_size=10, color="#94A3B8"),
                splitline_opts=opts.SplitLineOpts(linestyle_opts=opts.LineStyleOpts(color="#F1F5F9")),
            ),
            yaxis_opts=opts.AxisOpts(
                axislabel_opts=opts.LabelOpts(font_size=10, color="#475569")
            ),
            legend_opts=opts.LegendOpts(is_show=False),
            tooltip_opts=opts.TooltipOpts(trigger="item", formatter=formatter),
        )
    )
    # 公司名偏长（如 Bandai Namco Pictures），左侧多留一点并允许截断
    bar.options["grid"] = {"left": 132, "right": 46, "top": 18, "bottom": 44}
    return bar


def chart_source(df: pd.DataFrame) -> Pie:
    names, values = source_pie(df)
    return (
        Pie(init_opts=opts.InitOpts(width="100%", height="340px", bg_color="transparent"))
        .add(
            "",
            [list(z) for z in zip(names, values)],
            radius=["42%", "66%"],
            center=["50%", "52%"],
            label_opts=opts.LabelOpts(formatter="{b}\n{d}%", font_size=11, color="#475569"),
            itemstyle_opts=opts.ItemStyleOpts(border_color="#fff", border_width=2),
        )
        .set_colors(PALETTE)
        .set_global_opts(
            legend_opts=opts.LegendOpts(pos_bottom="0%", item_width=12, item_height=8, textstyle_opts=opts.TextStyleOpts(font_size=11)),
            tooltip_opts=opts.TooltipOpts(trigger="item", formatter="{b}<br/>{c} 部（{d}%）"),
        )
    )


# ---------------------------------------------------------------- 组装 HTML
def extract_body(chart_html: str) -> str:
    """从 render_embed() 的完整 HTML 中取出 body 内的 div + script。"""
    m = re.search(r"<body[^>]*>(.*?)</body>", chart_html, re.S)
    return m.group(1).strip() if m else chart_html


def build_panel(df: pd.DataFrame, year: str, is_first: bool) -> str:
    """为一个筛选状态生成整块面板：4 个 KPI + 5 张图表卡片。"""
    sub = df if year == "all" else df[df["年份"].astype(str) == year]
    k = kpi_of(sub)

    charts = [
        ("季度产量与平均分", "柱为当季作品数，折线为当季平均分（右轴）", chart_season(sub, year), "wide"),
        ("评分分布", f"中位数 {k['median']:.1f} 分，8 分以上 {k['n8']} 部", chart_score(sub), ""),
        ("题材覆盖 Top10", "一部作品可属多个题材，故为覆盖率口径", chart_genre(sub), ""),
        ("制作公司产量 Top10", "悬停可看该公司在本筛选条件下的平均分", chart_studio(sub), ""),
        ("原作类型构成", "改编作品长期占据主体", chart_source(sub), ""),
    ]

    cards, ids = [], []
    for title, sub_title, chart, wide in charts:
        body = extract_body(chart.render_embed())
        ids += re.findall(r"var chart_([0-9a-f]+) = echarts\.init", body)
        cards.append(
            f"""<section class="card {'wide' if wide else ''}">
  <h3>{title}</h3><p class="hint">{sub_title}</p>
  {body}
</section>"""
        )

    panel = f"""<div class="panel" data-state="{year}" style="display:{'block' if is_first else 'none'}">
  <div class="kpis">
    <div class="kpi"><span>作品数</span><strong>{k['n']}<em>部</em></strong></div>
    <div class="kpi"><span>平均分</span><strong>{k['avg']:.2f}</strong></div>
    <div class="kpi"><span>评分中位数</span><strong>{k['median']:.2f}</strong></div>
    <div class="kpi"><span>8 分以上</span><strong>{k['n8_rate']:.0f}<em>%</em></strong></div>
  </div>
  <div class="grid">
    {''.join(cards)}
  </div>
</div>"""
    return panel, ids


def main():
    df = load_data()
    CurrentConfig.ONLINE_HOST = "https://assets.pyecharts.org/assets/v6/"

    panels, all_ids = [], []
    for i, (state, _label) in enumerate(STATES):
        html, ids = build_panel(df, state, is_first=(i == 0))
        panels.append(html)
        all_ids += ids

    buttons = "".join(
        f'<button class="pill{" active" if i == 0 else ""}" data-state="{s}">{label}</button>'
        for i, (s, label) in enumerate(STATES)
    )

    page = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>2023–2026 日本新番数据观察 · pyecharts 仪表板</title>
<link rel="stylesheet" href="https://miaoda.feishu.cn/fonts/css2?family=Noto+Sans+SC:wght@400;500;700&display=swap"/>
<script src="https://assets.pyecharts.org/assets/v6/echarts.min.js"></script>
<script>
  // ECharts 主源失败时的兜底 CDN
  if (typeof echarts === 'undefined') {{
    document.write('<script src="https://cdn.jsdelivr.net/npm/echarts@5.5.1/dist/echarts.min.js"><\\/script>');
  }}
</script>
<style>
  :root {{
    --bg:#F6F8FB; --card:#FFFFFF; --ink:#0F172A; --sub:#64748B;
    --line:#E7ECF3; --brand:#3B82F6;
  }}
  * {{ box-sizing:border-box; }}
  body {{
    margin:0; background:var(--bg); color:var(--ink);
    font-family:"Noto Sans SC","Microsoft YaHei",system-ui,sans-serif;
    -webkit-font-smoothing:antialiased;
  }}
  .wrap {{ max-width:1180px; margin:0 auto; padding:34px 22px 46px; }}
  header h1 {{ font-size:26px; margin:0 0 6px; letter-spacing:.5px; }}
  header p {{ margin:0; color:var(--sub); font-size:13px; line-height:1.7; }}
  .filters {{ display:flex; gap:8px; flex-wrap:wrap; margin:22px 0 18px; }}
  .pill {{
    border:1px solid var(--line); background:#fff; color:#475569; cursor:pointer;
    padding:7px 16px; border-radius:999px; font-size:13px; font-family:inherit;
    transition:all .18s ease;
  }}
  .pill:hover {{ border-color:#BFD3F5; color:var(--brand); }}
  .pill.active {{ background:var(--ink); border-color:var(--ink); color:#fff; }}
  .kpis {{ display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-bottom:14px; }}
  .kpi {{
    background:var(--card); border:1px solid var(--line); border-radius:14px;
    padding:14px 16px; display:flex; flex-direction:column; gap:6px;
  }}
  .kpi span {{ font-size:12px; color:var(--sub); }}
  .kpi strong {{ font-size:24px; font-weight:700; letter-spacing:.5px; }}
  .kpi em {{ font-size:12px; font-style:normal; color:var(--sub); margin-left:3px; }}
  .grid {{ display:grid; grid-template-columns:1fr 1fr; gap:14px; }}
  .card {{
    background:var(--card); border:1px solid var(--line); border-radius:16px;
    padding:16px 18px 10px; box-shadow:0 1px 2px rgba(15,23,42,.03);
  }}
  .card.wide {{ grid-column:1 / -1; }}
  .card h3 {{ margin:0; font-size:14px; font-weight:600; }}
  .card .hint {{ margin:4px 0 8px; font-size:11.5px; color:var(--sub); }}
  .card .chart-container {{ width:100% !important; }}
  footer {{ margin-top:22px; font-size:11.5px; color:var(--sub); line-height:1.8; }}
  @media (max-width:900px) {{
    .grid {{ grid-template-columns:1fr; }}
    .kpis {{ grid-template-columns:repeat(2,1fr); }}
  }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>2023–2026 日本新番数据观察</h1>
    <p>样本 807 部日本 TV 动画｜数据来源：AniList API + 哔哩哔哩番剧搜索接口｜评分口径：AniList 社区评分（10 分制）</p>
  </header>
  <div class="filters">{buttons}</div>
  {''.join(panels)}
  <footer>
    说明：题材为多标签口径，覆盖率之和大于 100%；2026 年秋冬档部分作品尚未开播，评分为空；中文译名仅覆盖已引进作品。
  </footer>
</div>
<script>
  // 面板切换：显示目标状态，并让该面板内的图表重新计算尺寸
  var CHART_IDS = {json.dumps(all_ids)};
  function stateOf(el) {{ return el.closest ? el.closest('.panel').dataset.state : null; }}
  function resizeIn(state) {{
    var panel = document.querySelector('.panel[data-state="' + state + '"]');
    if (!panel) return;
    [].forEach.call(panel.querySelectorAll('.chart-container'), function (d) {{
      var inst = echarts.getInstanceByDom(d);
      if (inst) inst.resize();
    }});
  }}
  document.querySelectorAll('.pill').forEach(function (btn) {{
    btn.addEventListener('click', function () {{
      var state = this.dataset.state;
      document.querySelectorAll('.pill').forEach(function (b) {{ b.classList.toggle('active', b === btn); }});
      document.querySelectorAll('.panel').forEach(function (p) {{
        p.style.display = (p.dataset.state === state) ? 'block' : 'none';
      }});
      requestAnimationFrame(function () {{ resizeIn(state); }});
    }});
  }});
  window.addEventListener('resize', function () {{
    var active = document.querySelector('.pill.active');
    if (active) resizeIn(active.dataset.state);
  }});
</script>
</body>
</html>
"""
    OUT.write_text(page, encoding="utf-8")
    print(f"已生成：{OUT.name}（{OUT.stat().st_size / 1024:.1f} KB，{len(all_ids)} 张图表实例）")


if __name__ == "__main__":
    main()