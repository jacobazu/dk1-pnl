"""Page from results/: live on the main tab, backtest, risk and sizing on their own. Writes docs/index.html."""
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from common import CAP

FONT = "system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif"
INK, GREY, GRID, LINE = "#1c1917", "#78716c", "#f5f5f4", "#d6d3d1"
GREEN, AMBER, RED = "#15803d", "#d97706", "#b91c1c"
LIGHTS = {"green": (GREEN, "ok"), "amber": (AMBER, "watch"), "red": (RED, "off")}
COLORS = {"Battery, day-ahead only": "#1c7fb0", "Day-ahead to imbalance": "#c0800c"}
IMB = "Day-ahead to imbalance"
PLOTLY_JS = "https://cdn.jsdelivr.net/npm/plotly.js-dist-min@2.35.2/plotly.min.js"

daily = pd.read_csv("results/daily.csv", parse_dates=["date"])
metrics = pd.read_csv("results/metrics.csv")
variants = pd.read_csv("results/variants.csv")
worst = pd.read_csv("results/worst_day.csv")
tail = pd.read_csv("results/risk_tail.csv")
checks = pd.read_csv("results/risk_checks.csv")
curve = pd.read_csv("results/risk_tailcurve.csv")
drops = pd.read_csv("results/risk_drawdown.csv")
where = pd.read_csv("results/risk_where.csv")
stress = pd.read_csv("results/risk_stress.csv")
spikes = pd.read_csv("results/risk_spikes.csv", parse_dates=["month"])
st_daily = pd.read_csv("results/strategies_daily.csv")
st_res = pd.read_csv("results/strategies.csv")
st_choice = pd.read_csv("results/strategies_choices.csv")


def eur(x, d=0):
    return f"{x:,.{d}f} €".replace(",", " ") if pd.notna(x) else "–"


def style(fig, height, hover="x unified", top=10):
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=top, b=10), font=dict(family=FONT, color=GREY, size=12),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", hovermode=hover,
                      legend=dict(orientation="h", x=0, y=-0.15, font=dict(color=INK)))
    fig.update_xaxes(showgrid=False, linecolor=LINE)
    fig.update_yaxes(gridcolor=GRID, zerolinecolor=LINE)
    return fig.to_html(full_html=False, include_plotlyjs=False, config=dict(displayModeBar=False, responsive=True))


def card(title, body):
    return f"<div class='card'><div class='card-title'>{title}</div>{body}</div>"


def kpis(kind):
    out = []
    for s in COLORS:
        m = metrics[(metrics["strategy"] == s) & (metrics["kind"] == kind)].set_index("fees")
        if m.empty:
            continue
        a, b = m.loc["as in the repos"], m.loc["small trader"]
        cells = [("€ a day", eur(a["mean_day"]), f"small trader {eur(b['mean_day'])}"),
                 ("Total", eur(a["total"]), f"{int(a['days'])} days, {a['from']} to {a['to']}"),
                 ("Days with a profit", f"{a['hit_rate']:.0%}", f"small trader {b['hit_rate']:.0%}"),
                 ("Worst drawdown", eur(a["max_drawdown"]), f"worst day {eur(a['worst_day'])}"),
                 ("Sharpe, yearly", f"{a['sharpe']:.1f}", f"small trader {b['sharpe']:.1f}"),
                 ("€ per MWh", eur(a["per_mwh"], 2), f"small trader {eur(b['per_mwh'], 2)}")]
        body = "".join(f"<div><div class='kl'>{l}</div><div class='kv'>{v}</div><div class='ks'>{sub}</div></div>"
                       for l, v, sub in cells)
        out.append(f"<div class='card'><div class='card-title'><i style='background:{COLORS[s]}'></i>{s}</div>"
                   f"<div class='kpis'>{body}</div></div>")
    return "".join(out)


def cumulative(kind, small=True):
    fig = go.Figure()
    d = daily[daily["kind"] == kind]
    for s, g in d.groupby("strategy"):
        counted = g[~g["backfilled"]]
        fig.add_trace(go.Scatter(x=counted["date"], y=counted["pnl"].cumsum(), name=s, line=dict(color=COLORS[s], width=2.5),
                                 hovertemplate="%{y:,.0f} €"))
        if small:
            fig.add_trace(go.Scatter(x=counted["date"], y=counted["pnl_small"].cumsum(), name=f"{s}, small trader",
                                     line=dict(color=COLORS[s], width=1.5, dash="dash"), hovertemplate="%{y:,.0f} €"))
    return style(fig, 340)


def bars(kind):
    fig = go.Figure()
    d = daily[daily["kind"] == kind]
    for s, g in d.groupby("strategy"):
        counted, star = g[~g["backfilled"]], g[g["backfilled"]]
        fig.add_trace(go.Bar(x=counted["date"], y=counted["pnl"], name=s, marker=dict(color=COLORS[s]),
                             hovertemplate="%{y:,.0f} €"))
        if len(star):
            fig.add_trace(go.Scatter(x=star["date"], y=star["pnl"], name=f"{s} *", mode="markers",
                                     marker=dict(symbol="star", size=10, color=COLORS[s]), hovertemplate="%{y:,.0f} €"))
    fig.update_layout(barmode="group")
    return style(fig, 300)


def drawdown(kind):
    fig = go.Figure()
    for s, g in daily[(daily["kind"] == kind) & ~daily["backfilled"]].groupby("strategy"):
        cum = g["pnl"].cumsum()
        fig.add_trace(go.Scatter(x=g["date"], y=cum - cum.cummax(), name=s, fill="tozeroy",
                                 line=dict(color=COLORS[s], width=1.5), hovertemplate="%{y:,.0f} €"))
    return style(fig, 260)


def worst_day():
    w = worst
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, row_heights=[0.55, 0.08, 0.37], vertical_spacing=0.03)
    fig.add_trace(go.Scatter(x=w["time"], y=w["spot"], name="Spot", line=dict(color=GREY, width=2, shape="hv"),
                             hovertemplate="%{y:,.0f} €/MWh"), 1, 1)
    fig.add_trace(go.Scatter(x=w["time"], y=w["imbalance"], name="Imbalance price",
                             line=dict(color=COLORS["Day-ahead to imbalance"], width=2.5, shape="hv"),
                             hovertemplate="%{y:,.0f} €/MWh"), 1, 1)
    for pos, label, colour in [(1, "Long", INK), (-1, "Short", "#1c7fb0")]:
        g = w[w["position"] == pos]
        fig.add_trace(go.Bar(x=g["time"], y=[1] * len(g), name=label, marker=dict(color=colour), hoverinfo="skip"), 2, 1)
    fig.add_trace(go.Bar(x=w["time"], y=w["pnl"], marker=dict(color=[GREEN if v > 0 else RED for v in w["pnl"]]),
                         showlegend=False, hovertemplate="%{y:,.0f} €"), 3, 1)
    fig.update_layout(barmode="overlay", bargap=0)
    fig.update_yaxes(ticksuffix=" €/MWh", row=1, col=1)
    fig.update_yaxes(visible=False, row=2, col=1)
    fig.update_yaxes(ticksuffix=" €", row=3, col=1)
    fig.update_xaxes(nticks=12)
    title = f"Worst live day, {pd.Timestamp(w['date'].iloc[0]):%d %b %Y}: {eur(w['pnl'].sum())}"
    return card(title, style(fig, 460))


def days(x):
    return "–" if pd.isna(x) else f"{x:.1f}" if x < 10 else f"{x:,.0f}".replace(",", " ")


def years(x):
    return "–" if pd.isna(x) else "1 000+" if x >= 999 else f"{x:.1f}" if x < 10 else f"{x:,.0f}".replace(",", " ")


def risk_kpis():
    out = []
    for s in COLORS:
        t = tail[tail["strategy"] == s].set_index("kind")
        if "backtest" not in t.index:
            continue
        b = t.loc["backtest"]
        lv = t.loc["live"] if "live" in t.index else None

        def live(col, f=eur):
            return f"live {f(lv[col])}" if lv is not None and pd.notna(lv[col]) else ""

        pct = lambda x: f"{x:.0%}"
        cells = [("Bad day, 1 in 20", eur(b["var95"]), live("var95")),
                 ("Average of the worst 1 in 40", eur(b["es975"]), live("es975")),
                 ("Worst day", eur(b["worst"]), live("worst")),
                 ("Days of profit to win it back", days(b["worst_days"]), live("worst_days", days)),
                 ("Confidence it beats zero", pct(b["psr"]), live("psr", pct)),
                 ("Days of record for 95%", days(b["record_days"]), live("record_days", days)),
                 ("Biggest drop in a year", eur(b["dd_median"]), f"1 in 20 years {eur(b['dd_p95'])}"),
                 ("Without the best 5% of days", eur(b["without_best"]), live("without_best"))]
        body = "".join(f"<div><div class='kl'>{l}</div><div class='kv'>{v}</div><div class='ks'>{sub}</div></div>"
                       for l, v, sub in cells)
        out.append(f"<div class='card'><div class='card-title'><i style='background:{COLORS[s]}'></i>{s}"
                   f"<span class='ks'>backtest, live below</span></div><div class='kpis'>{body}</div></div>")
    return "".join(out)


def check_table():
    names = {"var95": "Days worse than the 1-in-20 line", "var99": "Days worse than the 1-in-100 line",
             "es975": "Size of the misses past the 1-in-40 line"}
    rows = []
    for _, r in checks.iterrows():
        colour, word = LIGHTS[r["light"]]
        size = f"{r['size']:.1f}x" if pd.notna(r["size"]) else ""
        rows.append(f"<tr><td>{r['strategy']}</td><td>{names[r['measure']]}</td>"
                    f"<td class='n'>{int(r['worse'])} of {int(r['days'])}</td><td class='n'>{r['expected']:.1f}</td>"
                    f"<td class='n'>{size}</td><td><span class='dot' style='background:{colour}'></span>{word}</td></tr>")
    head = "<tr><th>Strategy</th><th>Backtest's line, live days</th><th class='n'>Live days</th>" \
           "<th class='n'>Expected</th><th class='n'>Size, 1.0x as expected</th><th></th></tr>"
    return f"<table>{head}{''.join(rows)}</table>" \
           "<p class='note'><a href='https://github.com/jacobazu/dk1-pnl#risk'>How it is worked out</a></p>"


def live_lines(s=IMB):
    g = daily[(daily["strategy"] == s) & (daily["kind"] == "live") & ~daily["backfilled"]]
    c = checks[checks["strategy"] == s].set_index("measure")["line"]
    fig = go.Figure(go.Bar(x=g["date"], y=g["pnl"], marker=dict(color=[RED if v < c["var95"] else COLORS[s] for v in g["pnl"]]),
                           hovertemplate="%{y:,.0f} €", showlegend=False))
    for m, label, dash, where_ in [("var95", "1 in 20", "dot", "top left"), ("var99", "1 in 100", "dash", "bottom left")]:
        fig.add_hline(y=c[m], line=dict(color=GREY, width=1, dash=dash), annotation_text=label,
                      annotation_position=where_, annotation_font=dict(color=GREY, size=11))
    fig.update_yaxes(ticksuffix=" €")
    return card(f"Live days against the backtest's bad-day lines, {s.lower()}", style(fig, 300))


def tail_chart(s=IMB):
    c = curve[curve["strategy"] == s]
    if c.empty:
        return ""
    loss = -daily[(daily["strategy"] == s) & (daily["kind"] == "backtest") & ~daily["backfilled"]]["pnl"].to_numpy()
    pts = np.sort(loss)[::-1]
    every_ = (len(loss) + 1) / np.arange(1, len(pts) + 1) / 365
    keep = every_ >= c["years"].min()  # days in the tail
    fig = go.Figure([
        go.Scatter(x=c["years"], y=c["hi"], mode="lines", line=dict(width=0), hoverinfo="skip", showlegend=False),
        go.Scatter(x=c["years"], y=c["lo"], mode="lines", line=dict(width=0), fill="tonexty",
                   fillcolor="rgba(192,128,12,.16)", hoverinfo="skip", name="9 in 10 band"),
        go.Scatter(x=c["years"], y=c["loss"], mode="lines", line=dict(color=COLORS[s], width=2.5),
                   name="Tail fitted on the backtest", hovertemplate="once every %{x:.1f} years: %{y:,.0f} €<extra></extra>"),
        go.Scatter(x=every_[keep], y=pts[keep], mode="markers", marker=dict(color=GREY, size=6), name="Backtest days",
                   hovertemplate="%{y:,.0f} €<extra></extra>")])
    t = tail[(tail["strategy"] == s) & (tail["kind"] == "live")]
    if len(t) and pd.notna(t["every_years"].iloc[0]):
        r = t.iloc[0]
        fig.add_trace(go.Scatter(x=[r["every_years"]], y=[-r["worst"]], mode="markers+text", text=["worst live day"],
                                 textposition="middle right", marker=dict(color=RED, size=11, symbol="diamond"),
                                 name="Worst live day", hovertemplate=f"{eur(r['worst'])}: once every {years(r['every_years'])} "
                                 f"years, band {years(r['every_lo'])} to {years(r['every_hi'])}<extra></extra>"))
    fig.update_xaxes(type="log", title=dict(text="once every ... years", font=dict(size=12)))
    fig.update_yaxes(type="log", ticksuffix=" €")
    return card(f"How often a day loses this much, {s.lower()}", style(fig, 360, "closest"))


def drop_chart():
    fig = go.Figure()
    for s, g in drops.groupby("strategy"):
        fig.add_trace(go.Scatter(x=g["drawdown"], y=1 - g["pct"] / 100, name=s, line=dict(color=COLORS[s], width=2.5),
                                 hovertemplate="%{x:,.0f} € or more in %{y:.0%} of years<extra></extra>"))
    b = tail[(tail["strategy"] == IMB) & (tail["kind"] == "backtest")]
    if len(b):
        fig.add_vline(x=b["max_dd"].iloc[0], line=dict(color=GREY, width=1, dash="dot"), annotation_text="backtest",
                      annotation_font=dict(color=GREY, size=11))
    fig.update_xaxes(ticksuffix=" €", range=[0, 1.15 * drops.loc[drops["pct"] == 99, "drawdown"].max()])
    fig.update_yaxes(tickformat=".0%", range=[0, 1.02])
    return card("Biggest drop in a year: share of years rebuilt from backtest days with a drop this big or bigger",
                style(fig, 300, "closest"))


def where_chart():
    titles = {"gap": "Imbalance price minus spot, size, €/MWh", "spot": "Spot price forecast, €/MWh",
              "hour": "Hour, Danish time", "edge": "Forecast edge, €/MWh"}
    fig = make_subplots(rows=2, cols=2, subplot_titles=list(titles.values()), vertical_spacing=0.2, horizontal_spacing=0.08)
    for i, by in enumerate(titles):
        g = where[where["by"] == by].sort_values("order")
        fig.add_trace(go.Bar(x=g["bucket"].astype(str), y=g["pnl"], customdata=g["quarters"], showlegend=False,
                             marker=dict(color=[GREEN if v > 0 else RED for v in g["pnl"]]),
                             hovertemplate="%{y:,.0f} €, %{customdata} quarters<extra></extra>"), i // 2 + 1, i % 2 + 1)
    fig.update_xaxes(type="category")
    fig.update_yaxes(ticksuffix=" €")
    fig.update_annotations(font=dict(size=12, color=GREY))
    return card(f"Where the live P&L came from, {IMB.lower()}", style(fig, 540, "closest", top=30))


def stress_table():
    rows = "".join(f"<tr><td>{r['scenario']}</td><td class='n'>{eur(r['pnl'])}</td>"
                   f"<td>{r['when'] if pd.notna(r['when']) else ''}</td></tr>" for _, r in stress.iterrows())
    head = "<tr><th>Scenario, 1 MW</th><th class='n'>P&L</th><th>When</th></tr>"
    start = spikes["month"].min()
    return card(f"Stress tests on every DK1 quarter since {start:%b %Y}", f"<table>{head}{rows}</table>")


def spikes_chart():
    fig = go.Figure([go.Bar(x=spikes["month"], y=spikes["over_500"] - spikes["over_1000"], name="500 to 1 000 €/MWh",
                            marker=dict(color="#e7c48a"), hovertemplate="%{y}"),
                     go.Bar(x=spikes["month"], y=spikes["over_1000"], name="1 000 €/MWh or more",
                            marker=dict(color=COLORS[IMB]), hovertemplate="%{y}")])
    bt = daily[(daily["strategy"] == IMB) & (daily["kind"] == "backtest")]["date"]
    fig.add_vrect(x0=bt.min(), x1=bt.max(), fillcolor="#ebe7e3", opacity=0.5, line_width=0, layer="below",
                  annotation_text="backtest", annotation_position="top left", annotation_font=dict(color=GREY, size=11))
    fig.update_layout(barmode="stack")
    return card("Quarters a month with the imbalance price this far from spot", style(fig, 280))


def register():
    rows = [("Price cap", f"Balancing bids go up to {CAP:,} €/MWh".replace(",", " ") + ". A lower cap has been consulted on.",
             [("Energinet", "https://energinet.dk/media/gzailbuw/implementation-guide-mfrr-eam-april-2023-release-ver-1-2-3-13-11-2023.pdf"),
              ("Svenska kraftnät", "https://www.svk.se/4ac0f3/contentassets/e9e10d7532f44912a1f5b80872c63e83/forandrat-takpris-pa-balansmarknaden-for-synpunkter.pdf")]),
            ("Market rules", "Nordic balancing market from March 2025, 15-minute day-ahead from October 2025. The backtest starts after both.", []),
            ("Getting out", "No intraday trade before delivery. Intraday prices aren't public.", []),
            ("Collateral", "Nord Pool and eSett ask for collateral. Not counted.", []),
            ("Runs", "A late or failed morning run means no position that day.", []),
            ("Conduct", "Selling power you don't have to earn the gap to the imbalance price was fined in Germany "
                        "(REMIT). Energinet expects balance responsible parties to aim to be in balance.",
             [("Bundesnetzagentur", "https://bundesnetzagentur.de/SharedDocs/Pressemitteilungen/EN/2021/20211005_BussgeldMarktmanipulation.html"),
              ("Energinet", "https://forsyningstilsynet.dk/Media/638215639738153946/2021_09_17_bilag1.pdf")])]
    body = "".join(f"<tr><td>{r}</td><td class='wrap'>{w}</td><td>{', '.join(f'<a href={u!r}>{n}</a>' for n, u in links)}</td></tr>"
                   for r, w, links in rows)
    return card("Other risks", f"<table><tr><th>Risk</th><th>What</th><th>Source</th></tr>{body}</table>")


def strategies_tab():
    # all series in the page, drawn again on every click
    series = {f"{r}|{int(l)}|{k}": {"d": g["date"].tolist(), "p": g["pnl"].round(2).tolist(), "s": g["star"].astype(int).tolist()}
              for (r, l, k), g in st_daily.sort_values("date").groupby(["rule", "limit", "kind"])}
    clean = lambda df: json.loads(df.to_json(orient="records"))
    data = {"series": series, "res": clean(st_res), "choice": {c: json.loads(st_choice[c].to_json(orient="values")) for c in st_choice.columns},
            "rules": [r for r in ["now", "edge", "size", "vol", "risk"] if any(k.startswith(r + "|") for k in series)],
            "names": {"now": "Now", "edge": "Minimum edge", "size": "Size by edge", "vol": "Volatility target",
                      "risk": "Risk-aware", "clim": "Benchmark forecast", "long": "Always long", "short": "Always short"}}
    return f"""
<div class="card"><div class="picker"><div class="pills" id="st-rule"></div>
  <label class="switch"><input type="checkbox" id="st-limit"> Monthly loss limit</label>
  <div class="pills" id="st-view"></div></div>
  <div class="kpis" id="st-kpis" style="margin-top:14px"></div></div>
<div class="card"><div class="card-title">Cumulative P&L, {IMB.lower()}, 1 MW</div><div id="st-cum" style="height:360px"></div></div>
<div class="card"><div class="card-title">P&L per day</div><div id="st-bars" style="height:240px"></div></div>
<div class="card" id="st-choice-card"><div class="card-title" id="st-choice-title"></div><div id="st-choice" style="height:200px"></div></div>
<div class="card"><div class="card-title">Every rule</div><div id="st-table"></div>
  <p class="note"><a href="https://github.com/jacobazu/dk1-pnl/blob/main/RULES.md">Rules</a></p></div>
<script>
const ST = {json.dumps(data)};
const ST_C = {{pick: "{COLORS[IMB]}", grey: "{LINE}", ink: "{INK}", soft: "{GREY}", green: "{GREEN}", red: "{RED}"}};
const st = {{rule: "now", limit: 0, view: ST.series["now|0|backtest"] ? "backtest" : "live"}};
const stKey = (r, l, v) => `${{r}}|${{l}}|${{v}}`;
const stCum = a => {{ let t = 0; return a.map(v => t += v); }};
const stEur = x => x == null || isNaN(x) ? "–" : Math.round(x).toLocaleString("en-GB").replace(/,/g, " ") + " €";
const stPct = x => x == null || isNaN(x) ? "–" : Math.round(100 * x) + "%";
const stBase = {{margin: {{l: 10, r: 10, t: 10, b: 10}}, font: {{family: "{FONT}".replace(/'/g, ""), color: ST_C.soft, size: 12}},
  paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)", xaxis: {{showgrid: false, linecolor: ST_C.grey, automargin: true}},
  yaxis: {{gridcolor: "#f5f5f4", zerolinecolor: ST_C.grey, ticksuffix: " €", automargin: true}}, showlegend: true,
  legend: {{orientation: "h", x: 0, y: -0.15, font: {{color: ST_C.ink}}}}, hovermode: "x unified"}};
const stConf = {{displayModeBar: false, responsive: true}};
const stRes = (r, l, v) => ST.res.find(x => x.rule === r && Boolean(x.limit) === Boolean(l) && x.kind === v);

function stPills() {{
  document.getElementById("st-rule").innerHTML = ST.rules.map(r =>
    `<button class="${{r === st.rule ? "active" : ""}}" data-r="${{r}}">${{ST.names[r]}}</button>`).join("");
  document.getElementById("st-view").innerHTML = ["backtest", "live"].map(v =>
    `<button class="${{v === st.view ? "active" : ""}}" data-v="${{v}}" ${{ST.series[stKey("now", 0, v)] ? "" : "disabled"}}>${{v === "backtest" ? "Backtest" : "Live"}}</button>`).join("");
  document.querySelectorAll("#st-rule button").forEach(b => b.onclick = () => {{ st.rule = b.dataset.r; stDraw(); }});
  document.querySelectorAll("#st-view button").forEach(b => b.onclick = () => {{ st.view = b.dataset.v; stDraw(); }});
}}

function stDraw() {{
  stPills();
  const v = st.view, tr = [];
  for (const r of ST.rules) for (const l of [0, 1]) {{
    const x = ST.series[stKey(r, l, v)];
    if (!x || (r === st.rule && l === st.limit)) continue;
    tr.push({{x: x.d, y: stCum(x.p), mode: "lines", line: {{color: ST_C.grey, width: 1}}, hoverinfo: "skip", showlegend: false}});
  }}
  for (const [r, dash] of [["clim", "dot"], ["long", "dash"], ["short", "dashdot"]]) {{
    const x = ST.series[stKey(r, 0, v)];
    if (x) tr.push({{x: x.d, y: stCum(x.p), mode: "lines", name: ST.names[r], line: {{color: ST_C.soft, width: 1.5, dash}},
      hovertemplate: ST.names[r] + " %{{y:,.0f}} €<extra></extra>"}});
  }}
  const me = ST.series[stKey(st.rule, st.limit, v)], name = ST.names[st.rule] + (st.limit ? ", loss limit" : "");
  if (me) {{
    const c = stCum(me.p), sx = [], sy = [];
    me.s.forEach((z, i) => {{ if (z) {{ sx.push(me.d[i]); sy.push(c[i]); }} }});
    tr.push({{x: me.d, y: c, mode: "lines", name, line: {{color: ST_C.pick, width: 3}}, hovertemplate: name + " %{{y:,.0f}} €<extra></extra>"}});
    if (sx.length) tr.push({{x: sx, y: sy, mode: "markers", marker: {{symbol: "star", size: 8, color: ST_C.pick}}, hoverinfo: "skip", showlegend: false}});
    Plotly.react("st-bars", [{{x: me.d, y: me.p, type: "bar", marker: {{color: me.p.map(y => y < 0 ? ST_C.red : ST_C.pick)}},
      hovertemplate: "%{{y:,.0f}} €<extra></extra>", showlegend: false}}], {{...stBase, showlegend: false}}, stConf);
  }}
  Plotly.react("st-cum", tr, stBase, stConf);

  const m = stRes(st.rule, st.limit, v), bt = stRes(st.rule, st.limit, "backtest");
  const verdict = bt && bt.verdict ? `<span class="dot" style="background:${{bt.verdict === "better" ? ST_C.green : ST_C.red}}"></span>${{bt.verdict}}` : "–";
  const cells = [["€ a day", m ? stEur(m.mean_day) : "–"], ["Total", m ? stEur(m.total) : "–"],
    ["Days with a profit", m ? stPct(m.hit_rate) : "–"], ["Worst day", m ? stEur(m.worst_day) : "–"],
    ["Max drawdown", m ? stEur(m.max_drawdown) : "–"], ["Average of the worst 1 in 40", m ? stEur(m.es975) : "–"],
    ["Sharpe, yearly", m && m.sharpe != null ? m.sharpe.toFixed(2) : "–"], ["Confidence it beats zero", m ? stPct(m.psr) : "–"],
    ["Confidence after 10 tries", bt ? stPct(bt.dsr) : "–"], ["Against now, backtest", verdict]];
  document.getElementById("st-kpis").innerHTML = cells.map(([l, x]) =>
    `<div><div class="kl">${{l}}</div><div class="kv">${{x}}</div></div>`).join("");

  const pickCol = {{edge: ["k", "Minimum edge it used, €/MWh"], size: ["m", "Edge for a full MW, €/MWh"],
    vol: ["vol_mw", "MW it traded"], risk: ["a", "Risk setting it used (0 is now)"]}}[st.rule];
  const card = document.getElementById("st-choice-card");
  if (pickCol && me) {{
    card.style.display = "";
    document.getElementById("st-choice-title").textContent = pickCol[1];
    const lo = me.d[0], hi = me.d[me.d.length - 1], xs = [], ys = [];
    ST.choice.date.forEach((d, i) => {{ if (d >= lo && d <= hi) {{ xs.push(d); ys.push(ST.choice[pickCol[0]][i]); }} }});
    Plotly.react("st-choice", [{{x: xs, y: ys, mode: "lines", line: {{color: ST_C.pick, width: 2, shape: "hv"}},
      hovertemplate: "%{{y}}<extra></extra>", showlegend: false}}], {{...stBase, showlegend: false, yaxis: {{...stBase.yaxis, ticksuffix: ""}}}}, stConf);
  }} else card.style.display = "none";

  const rows = [];
  for (const r of ST.rules) for (const l of [0, 1]) {{
    const x = stRes(r, l, v), b = stRes(r, l, "backtest");
    const on = r === st.rule && l === st.limit ? " class='on'" : "";
    const dot = b && b.verdict ? `<span class="dot" style="background:${{b.verdict === "better" ? ST_C.green : ST_C.red}}"></span>${{b.verdict}}` : "";
    rows.push(`<tr${{on}} data-r="${{r}}" data-l="${{l}}"><td>${{ST.names[r]}}${{l ? ", loss limit" : ""}}</td>
      <td class="n">${{x ? stEur(x.mean_day) : "–"}}</td><td class="n">${{x ? stEur(x.worst_day) : "–"}}</td>
      <td class="n">${{x ? stEur(x.max_drawdown) : "–"}}</td><td class="n">${{x && x.sharpe != null ? x.sharpe.toFixed(2) : "–"}}</td>
      <td class="n">${{b ? stPct(b.dsr) : "–"}}</td><td>${{dot}}</td></tr>`);
  }}
  document.getElementById("st-table").innerHTML = `<table class="pickable"><tr><th>Rule</th><th class="n">€ a day</th>
    <th class="n">Worst day</th><th class="n">Max drawdown</th><th class="n">Sharpe</th><th class="n">After 10 tries</th><th>Backtest</th></tr>
    ${{rows.join("")}}</table>`;
  document.querySelectorAll("#st-table tr[data-r]").forEach(t => t.onclick = () => {{
    st.rule = t.dataset.r; st.limit = +t.dataset.l; document.getElementById("st-limit").checked = !!st.limit; stDraw(); }});
}}
document.getElementById("st-limit").onchange = e => {{ st.limit = e.target.checked ? 1 : 0; stDraw(); }};
stDraw();
</script>"""


def variant_table():
    v = variants[variants["fees"] == "as in the repos"]
    light = {"better": GREEN, "not better": RED}
    rows = []
    for _, r in v.iterrows():
        c = light.get(r["verdict"], LINE)
        word = r["verdict"] if isinstance(r["verdict"], str) and r["verdict"] else ""
        rows.append(f"<tr><td>{r['strategy']}</td><td>{r['kind']}</td><td>{r['variant']}</td>"
                    f"<td class='n'>{int(r['days'])}</td><td class='n'>{eur(r['mean_day'])}</td>"
                    f"<td class='n'>{eur(r['max_drawdown'])}</td><td class='n'>{r['sharpe']:.2f}</td>"
                    f"<td><span class='dot' style='background:{c}'></span>{word}</td></tr>")
    head = "<tr><th>Strategy</th><th></th><th>Variant</th><th class='n'>Days</th><th class='n'>€ a day</th>" \
           "<th class='n'>Worst drawdown</th><th class='n'>Sharpe</th><th>Verdict</th></tr>"
    return f"<table>{head}{''.join(rows)}</table>"


tabs = {
    "Live": kpis("live") + card("Cumulative P&L, live paper trades, 1 MW", cumulative("live"))
            + card("P&L per day", bars("live")) + worst_day(),
    "Backtest": kpis("backtest") + card("Cumulative P&L, backtest, 1 MW", cumulative("backtest"))
                + card("Below the last high", drawdown("backtest")),
    "Risk": risk_kpis() + card("Checks on live days", check_table()) + live_lines() + tail_chart() + drop_chart()
            + where_chart() + stress_table() + spikes_chart() + register(),
    "Strategies": strategies_tab(),
    "Sizing and loss limit": card("Variants, fees as in the repos", variant_table()
                                  + "<p class='note'><a href='https://github.com/jacobazu/dk1-pnl/blob/main/RULES.md'>Rules</a></p>"),
}
nav = "".join(f"<button data-tab='t{i}' class='{'active' if i == 0 else ''}'>{k}</button>" for i, k in enumerate(tabs))
panes = "".join(f"<section id='t{i}' class='{'active' if i == 0 else ''}'>{v}</section>" for i, v in enumerate(tabs.values()))
updated = datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC")

html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>DK1 paper P&L</title>
<script src="{PLOTLY_JS}"></script>
<style>
  body {{ margin: 0; color: {INK}; font: 15px/1.55 {FONT}; background: #fff; }}
  header {{ padding: 16px 24px 0; border-bottom: 1px solid #e7e5e4; display: flex; flex-wrap: wrap; align-items: flex-end;
           gap: 6px 32px; }}
  header h1 {{ font-size: 18px; font-weight: 600; margin: 0 0 11px; }}
  nav {{ display: flex; flex-wrap: wrap; gap: 0 22px; }}
  nav button {{ font: 15px {FONT}; color: {GREY}; background: none; border: 0; border-bottom: 2px solid transparent;
               padding: 0 0 10px; margin-bottom: -1px; cursor: pointer; }}
  nav button:hover {{ color: {INK}; }}
  nav button.active {{ color: {INK}; border-bottom-color: {INK}; }}
  header .links {{ margin-left: auto; font-size: 14px; padding-bottom: 11px; }}
  header .links a {{ color: {GREY}; text-decoration: none; margin-left: 18px; }} header .links a:hover {{ color: {INK}; }}
  main {{ max-width: 1240px; margin: 0 auto; padding: 22px 24px 32px; }}
  section {{ display: none; }} section.active {{ display: block; }}
  .card {{ margin: 0 0 36px; min-width: 0; overflow-x: auto; }}
  .card-title {{ font-size: 16px; font-weight: 600; margin-bottom: 10px; display: flex; align-items: center; gap: 8px; }}
  .card-title i {{ width: 10px; height: 10px; border-radius: 50%; display: inline-block; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px 32px; }}
  .kl, .ks {{ color: {GREY}; font-size: 13.5px; }} .kv {{ font-size: 26px; font-variant-numeric: tabular-nums; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 14px; }}
  th, td {{ text-align: left; padding: 7px 8px 7px 0; border-bottom: 1px solid #e7e5e4; white-space: nowrap; }}
  th {{ color: {GREY}; font-weight: 500; font-size: 13px; }} .n {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .dot {{ width: 9px; height: 9px; border-radius: 50%; display: inline-block; margin-right: 6px; }}
  .note {{ color: {GREY}; font-size: 13.5px; max-width: 80ch; }} a {{ color: #9a5b06; text-underline-offset: 2px; }}
  .picker {{ display: flex; flex-wrap: wrap; align-items: baseline; gap: 10px 26px; }}
  .pills button {{ font: 14px {FONT}; color: {GREY}; background: none; border: 0; padding: 2px 0; margin: 2px 14px 2px 0;
                  cursor: pointer; }}
  .pills button:hover {{ color: {INK}; }}
  .pills button.active {{ color: {INK}; text-decoration: underline; text-decoration-thickness: 2px; text-underline-offset: 5px; }}
  .pills button:disabled {{ opacity: .35; cursor: default; }}
  .switch {{ font-size: 14px; color: {INK}; display: flex; align-items: center; gap: 6px; cursor: pointer; }}
  table.pickable tr[data-r] {{ cursor: pointer; }} table.pickable tr.on td {{ background: #f4f4f3; font-weight: 600; }}
  td.wrap {{ white-space: normal; min-width: 260px; }} .card-title .ks {{ font-weight: 400; margin-left: 6px; }}
  footer {{ max-width: 1240px; margin: 0 auto; padding: 0 24px 28px; color: {GREY}; font-size: 13px; }}
</style></head>
<body>
<header><h1>DK1 paper P&L</h1><nav>{nav}</nav>
<span class="links"><a href="https://jacobazu.github.io/">jacobazu.github.io</a><a href="https://github.com/jacobazu/dk1-pnl">code</a></span></header>
<main>{panes}</main>
<footer>Paper trades, 1 MW. Updated {updated}</footer>
<script>
document.querySelectorAll("nav button").forEach(b => b.onclick = () => {{
  document.querySelectorAll("nav button, section").forEach(e => e.classList.remove("active"));
  b.classList.add("active");
  document.getElementById(b.dataset.tab).classList.add("active");
  document.querySelectorAll("section.active .plotly-graph-div").forEach(g => Plotly.Plots.resize(g));
}});
</script>
</body></html>"""

Path("docs").mkdir(exist_ok=True)
Path("docs/index.html").write_text(html, encoding="utf-8")
print("page written,", len(html) // 1024, "kB")
