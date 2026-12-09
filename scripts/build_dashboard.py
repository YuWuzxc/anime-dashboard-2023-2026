# -*- coding: utf-8 -*-
"""
build_dashboard.py —— 把数据集内联进单文件 HTML 看板（Chart.js 版）

做法：读 data/anime_2023_2026.json，把数据以 JSON 字面量替换进模板里的
__DATA__ / __TOTAL__ 占位符，最终产出一个不依赖本地文件的 HTML：
双击即可打开，也能直接丢到任何静态托管上。

与 build_pyecharts_dashboard.py 的区别
--------------------------------------
本脚本输出的是纯前端版本（Chart.js），交互更细；pyecharts 版本是课程要求的
Python 实现版本，两者数据同源、结论一致，互为备份。
"""
import json, os

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(BASE, "data")

with open(os.path.join(D, "anime_2023_2026.json"), encoding="utf-8") as f:
    data = json.load(f)

DATA_JSON = json.dumps(data, ensure_ascii=False, separators=(",", ":"))

TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>日本新番数据观察 2023–2026</title>
<link rel="stylesheet" href="https://miaoda.feishu.cn/fonts/css2?family=Noto+Sans+SC:wght@300;400;500;700;900&display=swap">
<style>
:root{
  --ink:#1B2130; --muted:#78808F; --line:#E7E7E2; --bg:#F6F6F3; --card:#FFFFFF;
  --accent:#E4572E; --blue:#2D6A8F; --amber:#F2A541; --green:#57A773; --purple:#8C6BB1;
  --radius:16px;
}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{
  background:var(--bg); color:var(--ink);
  font-family:"Noto Sans SC","Microsoft YaHei","PingFang SC","Hiragino Sans GB",sans-serif;
  -webkit-font-smoothing:antialiased;
}
.wrap{max-width:1240px;margin:0 auto;padding:0 24px}
.hero{padding:56px 0 26px;border-bottom:1px solid var(--line)}
.hero h1{margin:0 0 10px;font-size:38px;font-weight:900;letter-spacing:-.5px;line-height:1.15}
.hero h1 em{font-style:normal;color:var(--accent)}
.hero .sub{margin:0;color:var(--muted);font-size:15px;line-height:1.7;max-width:760px}
.hero .meta{margin-top:16px;font-size:12.5px;color:#9AA1AC}
.hero .meta b{color:#6C7484;font-weight:500}

nav.filters{position:sticky;top:0;z-index:20;background:rgba(246,246,243,.94);
  backdrop-filter:blur(10px);border-bottom:1px solid var(--line);padding:12px 0}
.filter-row{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.fgroup{display:flex;gap:6px;align-items:center;flex-wrap:wrap}
.flabel{font-size:12px;color:var(--muted);margin-right:2px}
.chip{border:1px solid var(--line);background:#fff;border-radius:999px;padding:5px 13px;
  font-size:13px;color:#4A5261;cursor:pointer;transition:.16s;line-height:1.5}
.chip:hover{border-color:#C9CEDA}
.chip.on{background:var(--ink);color:#fff;border-color:var(--ink)}
select{border:1px solid var(--line);background:#fff;border-radius:999px;padding:6px 12px;
  font-size:13px;color:#4A5261;font-family:inherit;max-width:190px;cursor:pointer}
.count{margin-left:auto;font-size:13px;color:var(--muted)}
.count b{color:var(--accent);font-size:17px;font-weight:700}
main{padding:26px 0 60px}
.kpis{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:18px}
.kpi{background:var(--card);border-radius:var(--radius);padding:18px 20px;border:1px solid var(--line)}
.kpi .k{font-size:12.5px;color:var(--muted);letter-spacing:.2px}
.kpi .v{font-size:30px;font-weight:800;margin-top:8px;letter-spacing:-.5px}
.kpi .v small{font-size:14px;font-weight:500;color:var(--muted);margin-left:3px}
.kpi .d{font-size:12px;color:#9AA1AC;margin-top:6px}
.card{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);padding:20px 22px}
.card h2{margin:0;font-size:16.5px;font-weight:700}
.card .hint{margin:6px 0 0;font-size:12.5px;color:var(--muted)}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin-bottom:16px}
.chart-box{position:relative;height:310px;margin-top:14px}
.chart-box.tall{height:360px}
.heat{display:grid;grid-template-columns:60px repeat(4,1fr);gap:6px;margin-top:16px}
.heat .hcell{font-size:12px;color:var(--muted);display:flex;align-items:center;justify-content:center}
.heat .cell{aspect-ratio:2.4;border-radius:10px;display:flex;flex-direction:column;
  align-items:center;justify-content:center;font-weight:700;font-size:18px;cursor:default}
.heat .cell span.small{font-size:11px;font-weight:400;opacity:.75;margin-top:2px}
table{width:100%;border-collapse:collapse;margin-top:14px;font-size:13.5px}
th{text-align:left;font-weight:500;color:var(--muted);font-size:12px;padding:8px 10px;
  border-bottom:1px solid var(--line);white-space:nowrap;cursor:pointer}
th:hover{color:var(--ink)}
td{padding:10px;border-bottom:1px solid #F1F1EE;vertical-align:middle}
tr:hover td{background:#FAFAF8}
.rank{color:#B9BEC8;font-variant-numeric:tabular-nums}
.title-cell b{font-weight:600}
.title-cell i{display:block;font-style:normal;font-size:11.5px;color:#9AA1AC;margin-top:2px}
.score{font-weight:700;color:var(--blue);font-variant-numeric:tabular-nums}
.score.hi{color:var(--accent)}
.tag{display:inline-block;border-radius:6px;background:#F1F2F5;color:#5B6373;font-size:11.5px;
  padding:2px 7px;margin:1px 3px 1px 0;white-space:nowrap}
.ep{color:var(--muted);font-variant-numeric:tabular-nums}
.toolbar{display:flex;gap:12px;align-items:center;margin-top:14px;flex-wrap:wrap}
.search{flex:1;min-width:180px;border:1px solid var(--line);border-radius:10px;padding:8px 12px;
  font-size:13.5px;font-family:inherit;outline:none;background:#FCFCFB}
.search:focus{border-color:#C9CEDA}
.more{background:none;border:none;color:var(--blue);font-size:13px;cursor:pointer;font-family:inherit}
footer{border-top:1px solid var(--line);padding:22px 0 40px;color:#9AA1AC;font-size:12.5px;line-height:1.9}
@media (max-width:900px){
  .kpis{grid-template-columns:repeat(2,1fr)}
  .grid2{grid-template-columns:1fr}
  .hero h1{font-size:28px}
  .count{margin-left:0;width:100%}
  th:nth-child(4),td:nth-child(4){display:none}
}
</style>
</head>
<body>
<header class="hero">
  <div class="wrap">
    <h1>日本新番数据观察 <em>2023–2026</em></h1>
    <p class="sub">__TOTAL__ 部 TV 动画的数量、口碑、题材与制作公司全景。数据按季度对齐，可以自己筛年份、挑季度、锁定题材和公司，图表会立刻跟着变。</p>
    <div class="meta">数据来源：<b>AniList</b>（开播日期 / 评分 / 题材 / 制作公司）+ <b>哔哩哔哩番剧</b>（中文名 / B站评分）。截至 2026 年 12 月，2026 年秋冬部分作品尚未开播或评分。</div>
  </div>
</header>

<nav class="filters">
  <div class="wrap filter-row">
    <div class="fgroup"><span class="flabel">年份</span><div id="yearChips" class="fgroup"></div></div>
    <div class="fgroup"><span class="flabel">季度</span><div id="seasonChips" class="fgroup"></div></div>
    <select id="genreSel"></select>
    <select id="studioSel"></select>
    <span class="count">当前筛选 <b id="cnt">0</b> 部</span>
  </div>
</nav>

<main class="wrap">
  <section class="kpis">
    <div class="kpi"><div class="k">作品数量</div><div class="v" id="kpiCount">–</div><div class="d" id="kpiCountD">–</div></div>
    <div class="kpi"><div class="k">平均评分</div><div class="v" id="kpiAvg">–</div><div class="d" id="kpiAvgD">–</div></div>
    <div class="kpi"><div class="k">参与制作的动画公司</div><div class="v" id="kpiStu">–</div><div class="d" id="kpiStuD">–</div></div>
    <div class="kpi"><div class="k">最高分作品</div><div class="v" id="kpiTop" style="font-size:19px;line-height:1.4">–</div><div class="d" id="kpiTopD">–</div></div>
  </section>

  <section class="grid2">
    <div class="card">
      <h2>季度产量与口碑</h2>
      <p class="hint">柱=当季新番数量，线=当季平均评分</p>
      <div class="chart-box"><canvas id="cQuarter"></canvas></div>
    </div>
    <div class="card">
      <h2>评分分布</h2>
      <p class="hint">按 0.25 分分箱，红线为平均值</p>
      <div class="chart-box"><canvas id="cScore"></canvas></div>
    </div>
  </section>

  <section class="grid2">
    <div class="card">
      <h2>题材分布 Top 10</h2>
      <p class="hint">一部作品可同时属于多个题材</p>
      <div class="chart-box"><canvas id="cGenre"></canvas></div>
    </div>
    <div class="card">
      <h2>制作公司产量 Top 10</h2>
      <p class="hint">按主制作公司统计，括号内为该司平均分</p>
      <div class="chart-box"><canvas id="cStudio"></canvas></div>
    </div>
  </section>

  <section class="card" style="margin-bottom:16px">
    <h2>年度 × 季度 产量矩阵</h2>
    <p class="hint">颜色越深产量越高，反映每年的“档期密度”</p>
    <div class="heat" id="heat"></div>
  </section>

  <section class="card">
    <h2>作品榜单</h2>
    <p class="hint">默认按全球评分排序，点表头可切换排序，支持搜索</p>
    <div class="toolbar">
      <input class="search" id="search" placeholder="搜索番剧名 / 制作公司 / 题材…">
      <button class="more" id="toggleRows">展开全部</button>
    </div>
    <table>
      <thead><tr>
        <th style="width:44px">#</th>
        <th data-sort="name">作品</th>
        <th data-sort="y" style="width:92px">档期</th>
        <th data-sort="sc" style="width:80px">全球评分</th>
        <th data-sort="bs" style="width:90px">B站评分</th>
        <th>题材</th>
        <th data-sort="stu" style="width:150px">制作公司</th>
      </tr></thead>
      <tbody id="tbody"></tbody>
    </table>
  </section>
</main>

<footer>
  <div class="wrap">
    数据抓取自 AniList GraphQL API 与哔哩哔哩番剧搜索接口，抓取时间 2026-12-09。仅统计日本 TV 动画（不含剧场版、OVA、短片）。<br>
    中文名取自 B 站已引进的作品，未引进的显示日文原名。评分来自海外社区投票（10 分制），与 B 站评分口径不同；「—”表示暂无可比数据。
  </div>
</footer>

<script src="https://fastly.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<script>
const DATA = __DATA__;
const INK='#1B2130', MUTED='#78808F', GRID='#ECEDEF';
const YEAR_COLOR={2023:'#2D6A8F',2024:'#57A773',2025:'#F2A541',2026:'#E4572E'};
const SEASONS=['冬季','春季','夏季','秋季'], SEASON_SHORT={'冬季':'冬','春季':'春','夏季':'夏','秋季':'秋'};
const YEARS=[2023,2024,2025,2026];
const charts={};

const state={years:new Set(YEARS),seasons:new Set(SEASONS),genre:'全部题材',studio:'全部公司'};

function filtered(){
  return DATA.filter(d=>
    state.years.has(d.y) && state.seasons.has(d.s) &&
    (state.genre==='全部题材'|| (d.g||[]).includes(state.genre)) &&
    (state.studio==='全部公司'|| d.stu===state.studio));
}
function fmt(n,d=1){return (n===null||n===undefined||isNaN(n))?'—':Number(n).toFixed(d);}
function shortName(d){return d.n||d.jp;}
function addYears(){
  const box=document.getElementById('yearChips');
  YEARS.forEach(y=>{
    const b=document.createElement('button');
    b.className='chip on'; b.textContent=y+' 年'; b.dataset.y=y;
    b.onclick=()=>{state.years.has(y)?state.years.delete(y):state.years.add(y);
      b.classList.toggle('on'); render();};
    box.appendChild(b);
  });
}
function addSeasons(){
  const box=document.getElementById('seasonChips');
  SEASONS.forEach(s=>{
    const b=document.createElement('button');
    b.className='chip on'; b.textContent=SEASON_SHORT[s]; b.dataset.s=s;
    b.onclick=()=>{state.seasons.has(s)?state.seasons.delete(s):state.seasons.add(s);
      b.classList.toggle('on'); render();};
    box.appendChild(b);
  });
}
function fillSelects(){
  const gc={}, sc={};
  DATA.forEach(d=>{(d.g||[]).forEach(g=>gc[g]=(gc[g]||0)+1); if(d.stu) sc[d.stu]=(sc[d.stu]||0)+1;});
  const gs=document.getElementById('genreSel');
  gs.innerHTML='<option>全部题材</option>'+Object.entries(gc).sort((a,b)=>b[1]-a[1])
    .map(([k,v])=>`<option value="${k}">${k}（${v}）</option>`).join('');
  gs.onchange=()=>{state.genre=gs.value; render();};
  const ss=document.getElementById('studioSel');
  ss.innerHTML='<option>全部公司</option>'+Object.entries(sc).sort((a,b)=>b[1]-a[1])
    .map(([k,v])=>`<option value="${k}">${k}（${v}）</option>`).join('');
  ss.onchange=()=>{state.studio=ss.value; render();};
}
function kpis(list){
  document.getElementById('cnt').textContent=list.length;
  document.getElementById('kpiCount').textContent=list.length;
  document.getElementById('kpiCountD').textContent=list.length?`${[...new Set(list.map(d=>d.y))].sort().join(' / ')}`:'当前条件下没有作品';
  const scored=list.filter(d=>d.sc);
  const avg=scored.reduce((s,d)=>s+d.sc,0)/(scored.length||1);
  document.getElementById('kpiAvg').innerHTML=scored.length?fmt(avg,2)+'<small>/ 10</small>':'—';
  document.getElementById('kpiAvgD').textContent=scored.length?`基于 ${scored.length} 部有评分作品`:'暂无评分数据';
  const stus=new Set(list.map(d=>d.stu).filter(Boolean));
  document.getElementById('kpiStu').textContent=stus.size;
  document.getElementById('kpiStuD').textContent=`平均每部 ${(list.length/(stus.size||1)).toFixed(1)} 部`;
  const top=scored.slice().sort((a,b)=>b.sc-a.sc||(b.pop||0)-(a.pop||0))[0];
  document.getElementById('kpiTop').textContent=top?shortName(top):'—';
  document.getElementById('kpiTopD').textContent=top?`${top.y} ${SEASON_SHORT[top.s]} · ${fmt(top.sc,2)} 分`:'';
}
function quarterData(list){
  const labels=[],counts=[],avgs=[],colors=[];
  YEARS.forEach(y=>{ if(!state.years.has(y)) return;
    SEASONS.forEach(s=>{ if(!state.seasons.has(s)) return;
      const sub=list.filter(d=>d.y===y&&d.s===s);
      labels.push(String(y).slice(2)+SEASON_SHORT[s]);
      counts.push(sub.length);
      const sc=sub.filter(d=>d.sc);
      avgs.push(sc.length?+(sc.reduce((a,d)=>a+d.sc,0)/sc.length).toFixed(2):null);
      colors.push(YEAR_COLOR[y]);
    });
  });
  return {labels,counts,avgs,colors};
}
function mk(id,cfg){ if(charts[id]) charts[id].destroy(); charts[id]=new Chart(document.getElementById(id),cfg); }

function render(){
  const list=filtered();
  kpis(list);
  // 季度
  const q=quarterData(list);
  mk('cQuarter',{data:{labels:q.labels,datasets:[
      {type:'bar',label:'新番数量',data:q.counts,backgroundColor:q.colors,borderRadius:5,barPercentage:.66,order:2,yAxisID:'y'},
      {type:'line',label:'平均评分',data:q.avgs,borderColor:INK,borderWidth:2,pointBackgroundColor:'#fff',
       pointBorderColor:INK,pointRadius:3,tension:.3,order:1,yAxisID:'y1',spanGaps:true}
    ]},
    options:{responsive:true,maintainAspectRatio:false,
      plugins:{legend:{display:true,position:'top',align:'end',labels:{boxWidth:10,boxHeight:10,font:{size:11},color:MUTED}},
        tooltip:{backgroundColor:'rgba(27,33,48,.92)',padding:10,titleFont:{size:12},bodyFont:{size:12}}},
      scales:{y:{beginAtZero:true,grid:{color:GRID,drawTicks:false},border:{display:false},ticks:{color:MUTED,font:{size:11}}},
        y1:{position:'right',min:6,max:8.4,grid:{display:false},border:{display:false},ticks:{color:MUTED,font:{size:11}}},
        x:{grid:{display:false},border:{display:false},ticks:{color:MUTED,font:{size:11}}}}}});
  // 评分分布
  const scores=list.filter(d=>d.sc).map(d=>d.sc);
  const bins={}; for(let b=5;b<9.75;b+=0.25){bins[(b).toFixed(2)]=0;}
  scores.forEach(s=>{const k=(Math.max(5,Math.min(9.5,Math.floor(s/0.25)*0.25))).toFixed(2); if(k in bins) bins[k]++;});
  const labels=Object.keys(bins), vals=Object.values(bins);
  const avg=scores.length?scores.reduce((a,b)=>a+b,0)/scores.length:null;
  mk('cScore',{type:'bar',data:{labels,datasets:[{data:vals,backgroundColor:'#2D6A8F',borderRadius:3,barPercentage:.95}]},
    options:{responsive:true,maintainAspectRatio:false,
      plugins:{legend:{display:false},tooltip:{callbacks:{title:c=>c[0].label+' 分档',label:c=>c.raw+' 部'},
        backgroundColor:'rgba(27,33,48,.92)',padding:10}},
      scales:{x:{grid:{display:false},border:{display:false},ticks:{color:MUTED,font:{size:10},maxRotation:90,autoSkip:true,maxTicksLimit:12}},
        y:{beginAtZero:true,grid:{color:GRID,drawTicks:false},border:{display:false},ticks:{color:MUTED,font:{size:11}}}}},
    plugins:[{id:'avgline',afterDraw(c){ if(avg===null) return;
        const x=c.scales.x.getPixelForValue((Math.floor(avg/0.25)*0.25-5)/0.25);
        const {top,bottom}=c.chartArea; const ctx=c.ctx;
        ctx.save();ctx.strokeStyle='#E4572E';ctx.lineWidth=1.6;ctx.setLineDash([]);
        ctx.beginPath();ctx.moveTo(x,top);ctx.lineTo(x,bottom);ctx.stroke();
        ctx.fillStyle='#E4572E';ctx.font='600 11px "Noto Sans SC",sans-serif';
        ctx.fillText('平均 '+avg.toFixed(2),Math.min(x+6,c.chartArea.right-58),top+12);ctx.restore();}}]});
  // 题材
  const gc={}; list.forEach(d=>(d.g||[]).forEach(g=>gc[g]=(gc[g]||0)+1));
  const gs=Object.entries(gc).sort((a,b)=>b[1]-a[1]).slice(0,10).reverse();
  mk('cGenre',{type:'bar',data:{labels:gs.map(g=>g[0]),datasets:[{data:gs.map(g=>g[1]),
      backgroundColor:'#57A773',borderRadius:4,barPercentage:.7}]},
    options:{indexAxis:'y',responsive:true,maintainAspectRatio:false,
      plugins:{legend:{display:false},tooltip:{backgroundColor:'rgba(27,33,48,.92)',padding:10,
        callbacks:{label:c=>c.raw+' 部作品'}}},
      scales:{x:{beginAtZero:true,grid:{color:GRID,drawTicks:false},border:{display:false},ticks:{color:MUTED,font:{size:11}}},
        y:{grid:{display:false},border:{display:false},ticks:{color:INK,font:{size:11.5}}}}}});
  // 公司
  const sc={}; list.forEach(d=>{if(!d.stu)return; sc[d.stu]=sc[d.stu]||{n:0,s:[]}; sc[d.stu].n++;
    if(d.sc) sc[d.stu].s.push(d.sc);});
  const st=Object.entries(sc).sort((a,b)=>b[1].n-a[1].n).slice(0,10).reverse();
  mk('cStudio',{type:'bar',data:{labels:st.map(x=>{
      const avg=x[1].s.length?x[1].s.reduce((a,b)=>a+b,0)/x[1].s.length:null;
      return avg?`${x[0]}（${avg.toFixed(2)}）`:x[0];}),
      datasets:[{data:st.map(x=>x[1].n),backgroundColor:'#8C6BB1',borderRadius:4,barPercentage:.7}]},
    options:{indexAxis:'y',responsive:true,maintainAspectRatio:false,
      plugins:{legend:{display:false},tooltip:{backgroundColor:'rgba(27,33,48,.92)',padding:10,
        callbacks:{label:c=>c.raw+' 部作品'}}},
      scales:{x:{beginAtZero:true,grid:{color:GRID,drawTicks:false},border:{display:false},ticks:{color:MUTED,font:{size:11}}},
        y:{grid:{display:false},border:{display:false},ticks:{color:INK,font:{size:10.5}}}}}});
  renderHeat();
  renderTable(list);
}

function renderHeat(){
  const box=document.getElementById('heat'); box.innerHTML='';
  const cnt={};
  DATA.filter(d=>state.years.has(d.y)&&state.seasons.has(d.s)).forEach(d=>{
    cnt[d.y+'_'+d.s]=(cnt[d.y+'_'+d.s]||0)+1;
  });
  const vals=Object.values(cnt); const max=Math.max(1,...vals), min=Math.min(...vals);
  const corner=document.createElement('div'); corner.className='hcell'; box.appendChild(corner);
  SEASONS.forEach(s=>{const h=document.createElement('div');h.className='hcell';h.textContent=SEASON_SHORT[s];box.appendChild(h);});
  YEARS.forEach(y=>{
    const h=document.createElement('div');h.className='hcell';h.style.justifyContent='flex-end';
    h.style.paddingRight='6px';h.textContent=y;box.appendChild(h);
    SEASONS.forEach(s=>{
      const n=DATA.filter(d=>d.y===y&&d.s===s).length;
      const alpha=(n-min)/Math.max(1,max-min);
      const cell=document.createElement('div');cell.className='cell';
      cell.style.background=`rgba(228,87,46,${(0.12+alpha*0.78).toFixed(2)})`;
      cell.style.color=alpha>0.55?'#fff':INK;
      cell.innerHTML=`<span>${n}</span><span class="small">${SEASON_SHORT[s]}番</span>`;
      box.appendChild(cell);
    });
  });
}

let sortKey='sc', sortDir=-1, showAll=false;
function renderTable(list){
  const tb=document.getElementById('tbody');
  const kw=(document.getElementById('search').value||'').trim().toLowerCase();
  let rows=list.filter(d=>!kw || [d.n,d.jp,d.stu,(d.g||[]).join(''),d.src].join(' ').toLowerCase().includes(kw));
  rows.sort((a,b)=>{
    if(sortKey==='name') return (shortName(a)).localeCompare(shortName(b),'zh')*sortDir;
    if(sortKey==='stu') return String(a.stu||'').localeCompare(String(b.stu||''),'zh')*sortDir;
    if(sortKey==='y') return ((a.y*10+SEASONS.indexOf(a.s))-(b.y*10+SEASONS.indexOf(b.s)))*sortDir;
    const av=a[sortKey]===null?-1:a[sortKey], bv=b[sortKey]===null?-1:b[sortKey];
    return (av-bv)*sortDir || (b.pop||0)-(a.pop||0);
  });
  const shown=showAll?rows:rows.slice(0,20);
  tb.innerHTML=shown.map((d,i)=>`<tr>
    <td class="rank">${i+1}</td>
    <td class="title-cell"><b>${shortName(d)}</b>${d.n&&d.jp?`<i>${d.jp}</i>`:''}</td>
    <td>${d.y} ${SEASON_SHORT[d.s]}</td>
    <td class="score ${d.sc>=8?'hi':''}">${fmt(d.sc,2)}</td>
    <td class="ep">${fmt(d.bs,1)}</td>
    <td>${(d.g||[]).slice(0,3).map(g=>`<span class="tag">${g}</span>`).join('')}</td>
    <td style="font-size:12.5px;color:#4A5261">${d.stu||'—'}</td>
  </tr>`).join('');
  document.getElementById('toggleRows').textContent=showAll?'收起':'展开全部（'+rows.length+'）';
}
document.addEventListener('click',e=>{
  const th=e.target.closest('th[data-sort]');
  if(th){ const k=th.dataset.sort; sortDir=(sortKey===k)?-sortDir:(k==='name'?1:-1); sortKey=k; render(); }
});
document.getElementById('search').oninput=()=>renderTable(filtered());
document.getElementById('toggleRows').onclick=()=>{showAll=!showAll; renderTable(filtered());
  if(showAll) document.getElementById('tbody').scrollIntoView({behavior:'smooth',block:'center'});};

function boot(){ addYears(); addSeasons(); fillSelects(); render(); }
if(typeof Chart==='undefined'){
  const s=document.createElement('script');
  s.src='https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js';
  s.onload=boot; document.head.appendChild(s);
}else{ boot(); }
</script>
</body>
</html>
"""

html = TEMPLATE.replace("__DATA__", DATA_JSON).replace("__TOTAL__", str(len(data)))
out = os.path.join(BASE, "日本新番数据看板.html")
with open(out, "w", encoding="utf-8") as f:
    f.write(html)
print("written", out, len(html) // 1024, "KB", "records", len(data))