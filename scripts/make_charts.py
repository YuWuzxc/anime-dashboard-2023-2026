# -*- coding: utf-8 -*-
"""
make_charts.py —— 生成 7 张静态分析图（中文标注，200 dpi，约 2560px 宽）

七张图与「图表选择依据」的对应关系：
    01 季度趋势      时间型：柱（产量）+ 折线（均分），双轴分开两种量纲
    02 年度构成与评分 比例 + 分组分布：堆叠柱看结构，箱线看口径差异
    03 评分与题材    分布型 + 排名：直方图看集中度，条形看覆盖率
    04 评分榜        排名型：横向条形，类目名长也不挤
    05 题材热力      二维比较：题材 × 年份颜色编码
    06 制作公司      排名 + 关联：Top15 产量条形 + 产量-口碑散点
    07 原作与双平台  比例 + 一致性：环形图 + 散点对比两个平台

运行：python scripts/make_charts.py → 输出到 charts/
"""
import os
import numpy as np
import pandas as pd
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.ticker import MultipleLocator

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(BASE, "data")
C = os.path.join(BASE, "charts")
os.makedirs(C, exist_ok=True)

# ---------- 字体与配色 ----------
FONT = "C:/Windows/Fonts/msyh.ttc"
fm.fontManager.addfont(FONT)
mpl.rcParams["font.family"] = "Microsoft YaHei"
mpl.rcParams["axes.unicode_minus"] = False
mpl.rcParams["figure.facecolor"] = "white"
mpl.rcParams["axes.facecolor"] = "white"

INK = "#1B2130"
MUTED = "#7A8494"
GRID = "#E6E8EC"
PALETTE = ["#E4572E", "#2D6A8F", "#F2A541", "#57A773", "#8C6BB1", "#D1495B"]
YEAR_COLORS = {2023: "#2D6A8F", 2024: "#57A773", 2025: "#F2A541", 2026: "#E4572E"}

plt.rcParams.update({
    "axes.edgecolor": GRID, "axes.labelcolor": MUTED, "xtick.color": MUTED,
    "ytick.color": MUTED, "text.color": INK, "axes.titlecolor": INK,
    "axes.titlesize": 15, "axes.titleweight": "bold", "font.size": 11,
})


def style_ax(ax, grid_axis="y"):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.grid(axis=grid_axis, color=GRID, linewidth=0.9, alpha=0.9)
    ax.set_axisbelow(True)


def save(fig, name):
    p = os.path.join(C, name)
    fig.savefig(p, dpi=200, facecolor="white", bbox_inches="tight")
    plt.close(fig)
    print("saved", p)


def title_block(fig, title, sub):
    fig.text(0.022, 0.985, title, fontsize=20, fontweight="bold", color=INK, va="top")
    fig.text(0.022, 0.905, sub, fontsize=11.5, color=MUTED, va="top")


df = pd.read_csv(os.path.join(D, "anime_2023_2026.csv"))
df["中文名"] = df["中文名"].fillna("")
df["季度标签"] = df["季度标签"].str.replace("冬季", "冬").str.replace("春季", "春")\
    .str.replace("夏季", "夏").str.replace("秋季", "秋").str.replace(" ", "")
df["短标签"] = df["季度标签"].str.replace("2023", "23").str.replace("2024", "24")\
    .str.replace("2025", "25").str.replace("2026", "26").str.replace(" ", "")
scored = df.dropna(subset=["全球评分"]).copy()

order = [f"{y}{s}" for y in (2023, 2024, 2025, 2026) for s in ("冬", "春", "夏", "秋")]

# ---------- 1. 季度趋势 ----------
q = df.groupby("季度标签").agg(数量=("序号", "count"), 均分=("全球评分", "mean")).reindex(order)
fig, ax = plt.subplots(figsize=(13.2, 6.6))
bars = ax.bar(range(len(q)), q["数量"], color=[YEAR_COLORS[int(l[:4])] for l in q.index],
              width=0.66, zorder=3)
for i, v in enumerate(q["数量"]):
    ax.text(i, v + 0.9, int(v), ha="center", va="bottom", fontsize=9.5, color=INK)
ax.set_xticks(range(len(q)))
ax.set_xticklabels(q.index.str.replace("2023", "23").str.replace("2024", "24")
                   .str.replace("2025", "25").str.replace("2026", "26").str.replace(" ", ""),
                   fontsize=10)
ax.set_ylabel("新番数量（部）")
ax.set_ylim(0, q["数量"].max() * 1.16)
style_ax(ax)

ax2 = ax.twinx()
ax2.plot(range(len(q)), q["均分"], color="#111827", linewidth=2, marker="o",
         markersize=5, markerfacecolor="white", markeredgewidth=1.6, zorder=5)
ax2.set_ylim(6.0, 8.2)
ax2.set_ylabel("平均评分（10 分制）", color=MUTED)
for s in ("top", "left"):
    ax2.spines[s].set_visible(False)
ax2.spines["right"].set_color(GRID)
ax2.tick_params(colors=MUTED)
title_block(fig, "2023–2026 日本 TV 新番：数量与口碑",
            "柱=该季度新番数量　折线=该季度作品全球平均评分（AniList）")
handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in YEAR_COLORS.values()]
ax.legend(handles, [f"{y} 年" for y in YEAR_COLORS], loc="upper left",
          frameon=False, ncol=4, fontsize=10)
fig.subplots_adjust(top=0.83)
save(fig, "01_季度趋势.png")

# ---------- 2. 年度构成与评分 ----------
fig, axes = plt.subplots(1, 2, figsize=(13.2, 6.2), gridspec_kw={"width_ratios": [1.1, 1]})
ax = axes[0]
pivot = df.pivot_table(index="年份", columns="季度", values="序号", aggfunc="count").fillna(0)
pivot = pivot[["冬季", "春季", "夏季", "秋季"]]
bottom = np.zeros(len(pivot))
qcolors = ["#9EC1D4", "#57A773", "#F2A541", "#E4572E"]
for i, col in enumerate(pivot.columns):
    ax.bar(pivot.index.astype(str), pivot[col], bottom=bottom, width=0.55,
           color=qcolors[i], label=col.replace("季", ""), zorder=3)
    bottom += pivot[col].values
for i, y in enumerate(pivot.index):
    ax.text(i, bottom[i] + 3, int(bottom[i]), ha="center", fontsize=11, fontweight="bold")
ax.set_ylabel("新番数量（部）")
ax.set_ylim(0, bottom.max() * 1.18)
ax.legend(frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.5, 1.06), fontsize=10)
style_ax(ax)
ax.set_title("年度产量与季度构成", loc="left", pad=14)

ax = axes[1]
data = [scored[scored["年份"] == y]["全球评分"].dropna().values for y in sorted(scored["年份"].unique())]
bp = ax.boxplot(data, patch_artist=True, widths=0.5, showfliers=False,
                medianprops=dict(color=INK, linewidth=1.8))
for patch, y in zip(bp["boxes"], sorted(scored["年份"].unique())):
    patch.set_facecolor(YEAR_COLORS[y]); patch.set_alpha(0.75); patch.set_edgecolor("none")
for med in bp["medians"]:
    med.set_color("white")
ax.set_xticklabels([f"{y} 年" for y in sorted(scored["年份"].unique())])
ax.set_ylabel("评分（10 分制）")
ax.set_ylim(4.5, 9.5)
style_ax(ax)
ax.set_title("各年度评分分布", loc="left", pad=14)
title_block(fig, "四年产量结构：每年约 200 部，评分中位数稳定在 7 分上下",
            "左：按季度堆叠的年度产量　右：年度评分箱线图（箱体为四分位区间，排除离群点）")
fig.subplots_adjust(top=0.80, wspace=0.22)
save(fig, "02_年度构成与评分.png")

# ---------- 3. 评分分布 ----------
fig, axes = plt.subplots(1, 2, figsize=(13.2, 6.0), gridspec_kw={"width_ratios": [1.25, 1]})
ax = axes[0]
vals = scored["全球评分"].dropna()
bins = np.arange(4.5, 9.8, 0.25)
n, b, patches = ax.hist(vals, bins=bins, color="#2D6A8F", alpha=0.9, zorder=3)
mean_v, med_v = vals.mean(), vals.median()
ax.axvline(mean_v, color="#E4572E", linewidth=2, zorder=4)
ax.text(mean_v + 0.06, n.max() * 0.92, f"平均 {mean_v:.2f}", color="#E4572E", fontsize=11, fontweight="bold")
ax.axvline(med_v, color="#111827", linewidth=1.2, linestyle="--", zorder=4)
ax.text(med_v - 0.06, n.max() * 0.75, f"中位 {med_v:.2f}", color=INK, fontsize=10, ha="right")
ax.set_xlabel("评分（10 分制）")
ax.set_ylabel("作品数量")
ax.set_xlim(vals.min()-0.25, 9.4)
style_ax(ax)
ax.set_title(f"评分分布：8 分以上占 {(vals>=8).mean()*100:.0f}%", loc="left", pad=16)

ax = axes[1]
top_g = scored["题材"].str.split("/").explode().value_counts().head(12)
share = (top_g / len(scored) * 100)
ax.barh(range(len(share))[::-1], share.values, color="#57A773", height=0.66, zorder=3)
ax.set_yticks(range(len(share))[::-1])
ax.set_yticklabels(share.index, fontsize=10.5)
for i, (k, v) in enumerate(share.items()):
    ax.text(v + 1, len(share) - 1 - i, f"{v:.0f}%", va="center", fontsize=9.5, color=MUTED)
ax.set_xlabel("占全部作品比例（一部作品可多标签）")
ax.set_xlim(0, share.max() * 1.18)
style_ax(ax, "x")
ax.set_title("题材覆盖度 Top 12", loc="left", pad=16)
title_block(fig, "口碑盘子：中位数 7 分左右，喜剧/奇幻/日常是覆盖面最广的题材",
            f"样本：{len(scored)} 部有评分的日本 TV 动画（2023–2026）")
fig.subplots_adjust(top=0.795, wspace=0.28)
save(fig, "03_评分与题材.png")

# ---------- 4. 评分榜 ----------
cand = scored[scored["热度"].fillna(0) >= 3000].copy()
top = cand.nlargest(20, "全球评分").iloc[::-1]
fig, ax = plt.subplots(figsize=(11.6, 9.2))
labels = [str(r["中文名"] or r["日文名"]) for _, r in top.iterrows()]
colors = [YEAR_COLORS[int(r["年份"])] for _, r in top.iterrows()]
ax.barh(range(len(top)), top["全球评分"], color=colors, height=0.66, zorder=3)
for i, (_, r) in enumerate(top.iterrows()):
    ax.text(r["全球评分"] + 0.04, i, f"{r['全球评分']:.2f}", va="center", fontsize=10, color=INK)
ax.set_yticks(range(len(top)))
ax.set_yticklabels(labels, fontsize=10.5)
ax.set_xlim(6.5, 9.6)
ax.set_xlabel("全球评分（10 分制）")
style_ax(ax, "x")
handles = [plt.Rectangle((0, 0), 1, 1, color=c) for c in YEAR_COLORS.values()]
ax.legend(handles, [f"{y}" for y in YEAR_COLORS], loc="lower right", frameon=False, fontsize=10)
title_block(fig, "2023–2026 评分最高的 20 部新番",
            "筛选条件：全球关注度 ≥ 3000，颜色代表开播年份")
fig.subplots_adjust(top=0.90, left=0.24)
save(fig, "04_评分Top20.png")

# ---------- 5. 题材 × 年份 ----------
gen = scored.assign(g=scored["题材"].str.split("/")).explode("g")
tab = gen.pivot_table(index="g", columns="年份", values="序号", aggfunc="count").fillna(0)
share_tab = (tab / scored.groupby("年份").size() * 100).round(1)
share_tab = share_tab.loc[tab.sum(1).sort_values(ascending=False).index[:14]]
fig, ax = plt.subplots(figsize=(9.6, 7.4))
im = ax.imshow(share_tab.values, cmap="YlOrRd", aspect="auto", vmin=0, vmax=share_tab.values.max() * 0.9)
ax.set_xticks(range(len(share_tab.columns)))
ax.set_xticklabels([f"{c}" for c in share_tab.columns], fontsize=11)
ax.set_yticks(range(len(share_tab.index)))
ax.set_yticklabels(share_tab.index, fontsize=11)
for i in range(share_tab.shape[0]):
    for j in range(share_tab.shape[1]):
        v = share_tab.values[i, j]
        ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=9.5,
                color="white" if v > share_tab.values.max() * 0.55 else INK)
for s in ax.spines.values():
    s.set_visible(False)
ax.set_xticks(np.arange(-.5, len(share_tab.columns), 1), minor=True)
ax.set_yticks(np.arange(-.5, len(share_tab.index), 1), minor=True)
ax.grid(which="minor", color="white", linewidth=2)
ax.tick_params(which="minor", length=0)
cb = fig.colorbar(im, ax=ax, fraction=0.028, pad=0.03)
cb.outline.set_visible(False)
cb.ax.tick_params(colors=MUTED, labelsize=9)
title_block(fig, "题材结构：喜剧、动作、奇幻三强，各占四成上下",
            "数字为当年该题材作品占比（%）　颜色越深占比越高　一部作品可多标签")
fig.subplots_adjust(top=0.89)
save(fig, "05_题材热力.png")

# ---------- 6. 制作公司 ----------
fig, axes = plt.subplots(1, 2, figsize=(14.4, 7.2), gridspec_kw={"width_ratios": [1.15, 1]})
ax = axes[0]
stu = df[df["主制作公司"] != ""].groupby("主制作公司").agg(
    产量=("序号", "count"), 均分=("全球评分", "mean")).sort_values("产量", ascending=False).head(15)[::-1]
ax.barh(range(len(stu)), stu["产量"], color="#8C6BB1", height=0.62, zorder=3)
ax.set_yticks(range(len(stu)))
ax.set_yticklabels(stu.index, fontsize=10.5)
for i, v in enumerate(stu["产量"]):
    ax.text(v + 0.25, i, int(v), va="center", fontsize=9.5, color=INK)
ax.set_xlabel("四年内 TV 动画产量（部）")
ax.set_xlim(0, stu["产量"].max() * 1.15)
style_ax(ax, "x")
ax.set_title("产量 Top 15（按主制作公司）", loc="left", pad=16)

ax = axes[1]
s2 = df[df["主制作公司"] != ""].groupby("主制作公司").agg(
    产量=("序号", "count"), 均分=("全球评分", "mean"))
s2 = s2[s2["产量"] >= 5]
ax.scatter(s2["产量"], s2["均分"], s=60, color="#E4572E", alpha=0.75, edgecolor="white", linewidth=1.2, zorder=3)
picked = list(s2.nlargest(7, "产量").index) + list(s2.nlargest(3, "均分").index) + list(s2.nsmallest(3, "均分").index)
seen = []
for name in picked:
    if name in seen:
        continue
    seen.append(name)
    r = s2.loc[name]
    dy = 6 if len(seen) % 2 == 0 else -12
    ax.annotate(name, (r["产量"], r["均分"]), fontsize=8.8, color=INK,
                xytext=(5, dy), textcoords="offset points",
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.75))
ax.axhline(scored["全球评分"].mean(), color=MUTED, linestyle="--", linewidth=1, zorder=2)

ax.set_xlabel("产量（部，≥5 部）")
ax.set_ylabel("平均评分")
style_ax(ax, "both")
ax.set_title("产量 vs 口碑", loc="left", pad=16)
title_block(fig, "谁在批量供货，谁在拿高分",
            "左：按主制作公司统计的产量　右：产量≥5 部的公司产量与平均分对照（虚线=全体平均分）")
fig.subplots_adjust(top=0.775, wspace=0.3)
save(fig, "06_制作公司.png")

# ---------- 7. 原作类型 & 双平台评分 ----------
fig, axes = plt.subplots(1, 2, figsize=(13.6, 6.4), gridspec_kw={"width_ratios": [1, 1.15]})
ax = axes[0]
vc = df["原作类型"].value_counts()
src = vc[vc / len(df) >= 0.03].head(6).copy()
rest = vc[~vc.index.isin(src.index)].sum()
if rest:
    src["其他"] = rest
colors = ["#2D6A8F", "#F2A541", "#57A773", "#E4572E", "#8C6BB1", "#D1495B", "#C9CED6"]
wedges, _, autotexts = ax.pie(src.values, autopct=lambda p: f"{p:.0f}%" if p >= 4 else "",
                              startangle=120, colors=colors[:len(src)], pctdistance=0.78,
                              wedgeprops=dict(width=0.42, edgecolor="white", linewidth=2),
                              textprops=dict(color="white", fontsize=10.5, fontweight="bold"))
ax.legend(wedges, [f"{k}（{v}）" for k, v in src.items()], loc="upper center",
          bbox_to_anchor=(0.5, 0.06), ncol=2, frameon=False, fontsize=10)
ax.set_title("原作类型构成", loc="left", pad=16)

ax = axes[1]
both = scored.dropna(subset=["B站评分"])
ax.scatter(both["B站评分"], both["全球评分"], s=34, color="#2D6A8F", alpha=0.55,
           edgecolor="white", linewidth=0.6, zorder=3)
if len(both) > 5:
    z = np.polyfit(both["B站评分"], both["全球评分"], 1)
    xs = np.linspace(both["B站评分"].min(), both["B站评分"].max(), 50)
    ax.plot(xs, np.polyval(z, xs), color="#E4572E", linewidth=2, zorder=4,
            label=f"趋势线（相关系数 r={both['B站评分'].corr(both['全球评分']):.2f}）")
ax.set_xlabel("B 站评分")
ax.set_ylabel("全球评分（10 分制）")
ax.legend(frameon=False, loc="lower right", fontsize=9.5)
style_ax(ax, "both")
ax.set_title(f"两个平台的评分一致性（n={len(both)}）", loc="left", pad=16)
mb, ms = both["B站评分"].mean(), both["全球评分"].mean()
mc = df["原作类型"].isin(["漫画改编", "轻小说改编", "小说改编", "游戏改编", "网络漫画改编"]).mean() * 100
title_block(fig, f"改编占 {mc:.0f}%，B 站均分 {mb:.2f} 高于海外均分 {ms:.2f}",
            "左：作品原作来源构成　右：同时有双平台评分的作品对比（点≈作品）")
fig.subplots_adjust(top=0.795, wspace=0.28)
save(fig, "07_原作与双平台.png")

print("done")