"""Page from results/: live on the main tab, backtest and sizing on their own. Writes docs/index.html."""
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

FONT = "'Instrument Sans', system-ui, sans-serif"
INK, GREY, GRID, LINE = "#1c1917", "#78716c", "#f5f5f4", "#d6d3d1"
GREEN, RED = "#15803d", "#b91c1c"
COLORS = {"Battery, day-ahead only": "#1c7fb0", "Day-ahead to imbalance": "#c0800c"}
PLOTLY_JS = "https://cdn.jsdelivr.net/npm/plotly.js-dist-min@2.35.2/plotly.min.js"

daily = pd.read_csv("results/daily.csv", parse_dates=["date"])
metrics = pd.read_csv("results/metrics.csv")
variants = pd.read_csv("results/variants.csv")
worst = pd.read_csv("results/worst_day.csv")


def eur(x, d=0):
    return f"{x:,.{d}f} €".replace(",", " ") if pd.notna(x) else "–"


def style(fig, height):
    fig.update_layout(height=height, margin=dict(l=10, r=10, t=10, b=10), font=dict(family=FONT, color=GREY, size=12),
                      paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", hovermode="x unified",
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
    "Sizing and loss limit": card("Variants, fees as in the repos", variant_table()
                                  + "<p class='note'><a href='https://github.com/jacobazu/dk1-pnl/blob/main/RULES.md'>Rules</a></p>"),
}
nav = "".join(f"<button data-tab='t{i}' class='{'active' if i == 0 else ''}'>{k}</button>" for i, k in enumerate(tabs))
panes = "".join(f"<section id='t{i}' class='{'active' if i == 0 else ''}'>{v}</section>" for i, v in enumerate(tabs.values()))
updated = datetime.now(timezone.utc).strftime("%d %b %Y %H:%M UTC")

html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>DK1 paper P&L</title>
<link href="https://fonts.googleapis.com/css2?family=Instrument+Sans:wght@400;500;600&display=swap" rel="stylesheet">
<script src="{PLOTLY_JS}"></script>
<style>
  body {{ margin: 0; color: {INK}; font: 15px/1.5 {FONT}; background: #fff; }}
  header {{ padding: 8px 20px; border-bottom: 1px solid #ebe7e3; display: flex; flex-wrap: wrap; align-items: center; gap: 4px 20px; }}
  header h1 {{ font-size: 17px; font-weight: 600; margin: 10px 8px 10px 0; }}
  nav button {{ font: 500 14.5px {FONT}; color: {GREY}; background: none; border: 0; padding: 7px 15px; border-radius: 99px; cursor: pointer; }}
  nav button.active {{ color: #fff; background: {INK}; }}
  header .links {{ margin-left: auto; font-size: 14px; }} header .links a {{ color: {GREY}; text-decoration: none; margin-left: 14px; }}
  main {{ max-width: 1280px; margin: 0 auto; padding: 18px 16px 40px; }}
  section {{ display: none; }} section.active {{ display: block; }}
  .card {{ border: 1px solid #ebe7e3; border-radius: 14px; padding: 16px 20px; margin-bottom: 18px; min-width: 0; overflow-x: auto; }}
  .card-title {{ font-weight: 500; margin-bottom: 10px; display: flex; align-items: center; gap: 8px; }}
  .card-title i {{ width: 10px; height: 10px; border-radius: 50%; display: inline-block; }}
  .kpis {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 14px; }}
  .kl, .ks {{ color: {GREY}; font-size: 13px; }} .kv {{ font-size: 26px; font-weight: 500; font-variant-numeric: tabular-nums; }}
  table {{ border-collapse: collapse; width: 100%; font-size: 14px; }}
  th, td {{ text-align: left; padding: 7px 8px 7px 0; border-bottom: 1px solid #ebe7e3; white-space: nowrap; }}
  th {{ color: {GREY}; font-weight: 500; font-size: 13px; }} .n {{ text-align: right; font-variant-numeric: tabular-nums; }}
  .dot {{ width: 9px; height: 9px; border-radius: 50%; display: inline-block; margin-right: 6px; }}
  .note {{ color: {GREY}; font-size: 13px; }} a {{ color: #1c7fb0; }}
  footer {{ color: {GREY}; font-size: 12px; text-align: center; padding-bottom: 24px; }}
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
