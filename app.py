"""CampusPulse action dashboard. Run: streamlit run app.py"""
import base64
import hashlib
import io
import os
from datetime import datetime
from html import escape
from pathlib import Path
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import core
from app.publication_safety import safe_text
from rag_client import ask_snapshot, build_snapshot_payload, file_sha256

ROOT = Path(__file__).resolve().parent
DATA = Path(os.getenv("CAMPUSPULSE_DATA") or ROOT / "campuspulse_data.csv").expanduser().resolve()
LOG, PLAYBOOK = ROOT / "action_log.csv", ROOT / "playbook.csv"
OWN = "Official page"
BLUE, CYAN, AMBER, GREEN, GREY, RED, INK, MUTED = "#2563eb", "#00a3c7", "#f2a600", "#0e9f6e", "#c3cddb", "#d6212a", "#231f20", "#666666"
SIGNAL = {"Above usual": GREEN, "Around usual": BLUE, "Below usual": RED, "Too few posts": GREY}
LOGO = ROOT / "giu_logo.png"
STATUSES = ["New", "Assigned", "Done", "Not relevant"]
BADGE = {"Act now": ("▲", "#a32020", "#fde8ea"), "Plan": ("●", "#1d4ed8", "#dbe7fd"), "Watch": ("○", "#334155", "#e2e8f0")}

st.set_page_config(page_title="CampusPulse", page_icon=":material/campaign:", layout="wide")
st.html("""<style>
.block-container{padding-top:1.2rem;max-width:1240px;padding-left:2rem;padding-right:2rem}header[data-testid="stHeader"]{background:transparent}
h1{font-size:1.75rem!important;padding-bottom:.2rem!important} h2{font-size:1.2rem!important} h3{font-size:1rem!important}
.lead{font-size:1.45rem;line-height:1.35;font-weight:650;color:#191919;margin:.2rem 0 .3rem;text-wrap:balance}
.sub{color:#666;font-size:.92rem;margin:0 0 .4rem}
[class*="st-key-card"]{background:#fff;border-radius:8px}
a{color:#1d4ed8!important}
.brand{background:#fff;border:1px solid #d9e2ee;border-radius:10px;padding:12px 18px}.brand img{height:54px;display:block}
section[data-testid="stSidebar"]{border-right:1px solid #d9e2ee}[data-testid="stSidebarContent"] [data-testid="stVerticalBlock"]{gap:.3rem}[data-testid="stPageLink"] a{color:#191919!important;padding:.5rem .7rem;border-radius:8px}
.st-key-topics{border-left:2px solid #d9e2ee;margin-left:1.1rem;padding-left:.5rem}.st-key-topics button{justify-content:flex-start;text-align:left;min-height:0;padding:.3rem .5rem}.st-key-topics button>div{justify-content:flex-start}.st-key-topics button p{font-size:.87rem;line-height:1.3}
[class*="st-key-src"] button{border-radius:12px;border-width:1.5px;padding:.45rem .7rem;min-height:54px;background:#fff;justify-content:flex-start}[class*="st-key-src"] button p{line-height:1.3;text-align:left}[class*="st-key-src"] button>div{justify-content:flex-start}
[class*="st-key-src"] [data-testid="stIconMaterial"]{font-size:1.5rem;color:#94a3b8}
.st-key-src-on-0 button{border-color:#2563eb;background:#e3edff}.st-key-src-on-0 [data-testid="stIconMaterial"]{color:#2563eb}.st-key-src-on-1 button{border-color:#0e7490;background:#dcf3f8}.st-key-src-on-1 [data-testid="stIconMaterial"]{color:#0e7490}.st-key-src-on-2 button{border-color:#4f46b8;background:#ebeafa}.st-key-src-on-2 [data-testid="stIconMaterial"]{color:#4f46b8}
[class*="st-key-tc-"] button{min-height:74px;justify-content:flex-start;background:#fff}[class*="st-key-tc-"] button>div{justify-content:flex-start}[class*="st-key-src"] button *,[class*="st-key-tc-"] button *{text-align:left!important}[class*="st-key-tc-"] button p{white-space:normal!important;line-height:1.35}
.strip{padding:.5rem .8rem;border-radius:6px}.prog{display:flex;gap:2px;height:16px;border-radius:5px;overflow:hidden;margin:.2rem 0 .5rem}.lg{display:flex;flex-wrap:wrap;gap:16px;font-size:.85rem;color:#666}.lg i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:6px}
[class*="st-key-panel"]{background:#fff;border-radius:10px}

.pn h3{margin:0 0 2px!important;padding:0!important}.cgrid{display:grid;gap:14px}.c4{grid-template-columns:repeat(4,minmax(0,1fr))}.c3{grid-template-columns:repeat(3,minmax(0,1fr))}
.dv{display:grid;grid-template-columns:minmax(96px,34%) 1fr 48px;gap:10px;align-items:center;margin:11px 0;font-size:13.5px}.dv>span:first-child{text-align:right}.dv .ax{position:relative;height:20px;background:linear-gradient(#94a3b8,#94a3b8) 50%/2px 100% no-repeat}.dv .ax i{position:absolute;top:0;height:20px;border-radius:3px}.dv b{font-size:14px}.dvh{color:#666;font-size:12.5px;margin:0}.dvh .ax{height:auto;background:none;display:flex;justify-content:space-between}
.hm{display:grid;grid-template-columns:minmax(92px,30%) repeat(4,1fr);gap:4px;font-size:13px;margin-top:12px}.hm div{border-radius:6px;padding:7px 3px;text-align:center;line-height:1.25}.hm .h{color:#666;align-self:end}.hm .l{text-align:right;padding-right:8px;align-self:center}.hm small{display:block;font-size:11px}.hm b{font-size:15px}
.tp{display:grid;grid-template-columns:34px minmax(0,1fr);gap:4px 12px;margin:14px 0}.tp .no{width:32px;height:32px;border-radius:50%;background:#14213d;color:#fff;display:grid;place-items:center;font-weight:700}.tp .tx{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;unicode-bidi:plaintext;text-align:start;font-size:14px}.tp .bx{grid-column:2;display:flex;gap:2px;align-items:center;font-size:13px}.tp .bx i{height:14px;border-radius:3px;min-width:2px}.tp .bx b{padding-left:6px}.tp .mt{grid-column:2;color:#666;font-size:12.5px}
.vc{display:flex;gap:8px;height:205px;align-items:flex-end;margin-top:10px}.vc>div{flex:1;min-width:0;height:100%;display:flex;flex-direction:column;justify-content:flex-end;text-align:center;font-size:13px}.vc i{display:block;border-radius:4px 4px 0 0;margin-top:3px}.vc small{font-size:12px;color:#666;white-space:nowrap;padding-top:3px}.vc small+small{padding-top:0;font-size:11px}
.fx{background:#fff;border:1px solid #d9e2ee;border-radius:12px;padding:14px 16px;display:flex;gap:14px}.fx .ct{flex:none;width:58px;height:58px;border-radius:50%;background:#c81e2a;color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;font-weight:700;font-size:21px;line-height:1}.fx .ct small{font-size:11px;font-weight:500}.fx .tx{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden;unicode-bidi:plaintext;text-align:start;font-size:14px;line-height:1.45}.fx>div:last-child{min-width:0}
@media(max-width:800px){.c4{grid-template-columns:repeat(2,minmax(0,1fr))}.c3{grid-template-columns:minmax(0,1fr)}.fmt .big{font-size:33px}.vc{gap:4px}.vc small{font-size:10.5px}.hm{font-size:11.5px;gap:3px}}
.kp,.fm{background:var(--b);border-radius:10px;padding:10px 14px 11px;color:#191919;height:100%}.kt{font-size:13.5px;font-weight:600}.kr{display:flex;justify-content:space-between;gap:8px;margin-bottom:3px}.kr b{display:block;font-size:25px;line-height:1.25;color:var(--c)}.kc{text-align:right;line-height:1.1;flex:none}.kc svg,.kc img{display:block;margin-left:auto}.kc small{font-size:11.5px;color:#55606f}.kp p,.fm p{margin:0;font-size:12.8px;line-height:1.4;color:#3f4a59}
.ft{display:flex;align-items:center;gap:8px;font-size:15px}.ft .ic{width:26px;height:26px;border-radius:7px;background:var(--c);color:#fff;display:grid;place-items:center;font-size:14px;flex:none}.fb{font-size:27px;font-weight:700;color:var(--c);line-height:1.2;margin-top:6px}.fb small{font-size:13px;font-weight:400;color:#3f4a59}.fm svg,.fm img{display:block;width:100%;height:auto;margin:4px 0 5px}.fv{display:inline-block;background:var(--c);color:#fff;border-radius:20px;padding:2px 10px;font-size:12.5px;font-weight:600;margin-bottom:7px}
.how{background:#fff;border:1px solid #d9e2ee;border-radius:10px;padding:12px 18px;display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px 26px;font-size:13.5px;line-height:1.45;color:#3f4a59}.how b{display:block;color:#191919;font-size:14px}
.take{background:#eaf1ff;border-radius:7px;padding:8px 12px;font-size:13.5px;line-height:1.45;margin:6px 0 12px;color:#191919}
@media(max-width:1100px){.c4{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:800px){.how{grid-template-columns:minmax(0,1fr)}.kp,.fm{padding:9px 11px}.kr{flex-wrap:wrap}}
.m2{color:#666;font-size:13px}
.badge{display:inline-block;border-radius:5px;padding:.1rem .5rem;font-size:.8rem;font-weight:650;margin-right:.5rem;white-space:nowrap}
.act{font-size:1.05rem;font-weight:650}.own{color:#666;font-size:.86rem}
.k{color:#666;font-size:.8rem;margin-bottom:.1rem}.t{font-size:.93rem;line-height:1.45}
.q{background:#fff;border:1px solid #d9e2ee;border-radius:6px;padding:.55rem .75rem;margin:.35rem 0;font-size:.93rem;line-height:1.5;unicode-bidi:plaintext;text-align:start}
.m{color:#666;font-size:.8rem;margin-bottom:.35rem}
</style>""")

# ---------- small components ----------
def svg_image(svg, label):
    return f'<img src="data:image/svg+xml;base64,{base64.b64encode(svg.encode()).decode()}" alt="{escape(label)}">'  # st.html removes inline SVG


def curve(values, colour, label):
    """Small trend line as SVG. None leaves a gap in the data."""
    pts = [(i, v) for i, v in enumerate(values) if pd.notna(v)]
    if len(pts) < 2:
        return ""
    top = max(v for _, v in pts) or 1
    q = [(4 + 76 * i / (len(values) - 1), 33 - 28 * v / top) for i, v in pts]
    line = f"M{q[0][0]:.1f},{q[0][1]:.1f}" + "".join(
        f"C{(a[0] + b[0]) / 2:.1f},{a[1]:.1f} {(a[0] + b[0]) / 2:.1f},{b[1]:.1f} {b[0]:.1f},{b[1]:.1f}" for a, b in zip(q, q[1:]))
    x, y = q[-1]
    return svg_image(f'<svg xmlns="http://www.w3.org/2000/svg" width="84" height="37" viewBox="0 0 84 37"><path d="{line}L{x:.1f},35L{q[0][0]:.1f},35Z" fill="{colour}" opacity=".16"/>'
            f'<path d="{line}" fill="none" stroke="{colour}" stroke-width="2"/><circle cx="{x:.1f}" cy="{y:.1f}" r="3" fill="#fff" stroke="{colour}" stroke-width="2"/></svg>', label)


def tiles(items):
    """KPI cards: (label, value, explanation, colour, tint, trend values, trend label)"""
    cards = ""
    for label, value, note, colour, tint, trend, caption in items:
        shown = ", ".join("–" if pd.isna(v) else f"{v:.0f}" for v in trend)
        cards += (f'<div class="kp" style="--c:{colour};--b:{tint}" title="{escape(caption)}: {shown}"><div class="kr"><div class="kt">{escape(label)}<b>{escape(str(value))}</b></div>'
                  f'<span class="kc">{curve(trend, colour, caption)}<small>{escape(caption)}</small></span></div><p>{escape(note)}</p></div>')
    st.html(f'<div class="cgrid c4">{cards}</div><div class="m2" style="margin-top:8px">Curves show new open items, or the negative share, over the latest 12 months or nine weeks. '
            'The last point is not a full month or week.</div>')


def trend(rows, end, freq, n):
    """Number of rows in each of the latest n months or weeks."""
    per = rows["date"].dt.to_period(freq)
    return per.value_counts().reindex(pd.period_range(end=end.to_period(freq), periods=n, freq=freq), fill_value=0)


def take(text):
    return f'<div class="take">{escape(text)}</div>'


def badge(level):
    icon, ink, fill = BADGE[level]
    return f'<span class="badge" style="color:{ink};background:{fill}">{icon} {level}</span>'


def quote(r):
    state = "no visible reply" if r.no_reply else plural(int(r.replies), "reply", "replies") if pd.notna(r.replies) else "replies unknown"
    link = f' · <a href="{escape(r.url)}" target="_blank" rel="noopener">Open on Facebook</a>' if str(r.url).startswith("https://") else ""
    st.html(f'<div class="q" dir="auto">{escape(r.text[:420])}{"…" if len(r.text) > 420 else ""}</div>'
            f'<div class="m">{escape(r.source)} · {r.date:%d %b %Y} · {state}{link}</div>')


def chart(fig, title, table=None, height=340, note=None):
    with st.container(border=True, key=f"panel-{title}"):
        st.subheader(title)
        if note:
            st.caption(note)
        fig.update_layout(height=height, margin=dict(l=0, r=16, t=8, b=0), paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          font=dict(family="system-ui, Segoe UI, sans-serif", size=13, color=MUTED), bargap=.3,
                          legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0, title_text="", traceorder="normal"),
                          hoverlabel=dict(bgcolor="#fff", font_color=INK))
        fig.update_xaxes(gridcolor="#e6ecf4", zerolinecolor="#b8c4d4", automargin=True)
        fig.update_yaxes(gridcolor="#e6ecf4", zerolinecolor="#b8c4d4", automargin=True)
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=f"chart-{title}")
        if table is not None:
            with st.expander("Show as table"):
                st.dataframe(table, hide_index=True, width="stretch")


def weekly(rows, split, names):
    """Stacked columns for the latest nine weeks. split: True/False per row; names: [(value, label, colour)]"""
    w = rows.groupby([rows["date"].dt.to_period("W").dt.start_time, split]).size().unstack(fill_value=0).reindex(columns=[n[0] for n in names], fill_value=0)
    w = w.reindex(pd.date_range(end=w.index.max(), periods=9, freq="7D"), fill_value=0)
    fig = go.Figure()
    for value, label, colour in names:
        fig.add_bar(x=w.index, y=w[value], name=label, marker=dict(color=colour, line=dict(color="#fff", width=1.5), cornerradius=3),
                    hovertemplate="Week of %{x|%d %b}<br>" + label + ": %{y}<extra></extra>")
    fig.add_scatter(x=w.index, y=w.sum(axis=1), text=w.sum(axis=1), mode="text", textposition="top center", showlegend=False, hoverinfo="skip")
    fig.update_layout(barmode="stack")
    fig.update_xaxes(showgrid=False, tickvals=w.index, tickformat="%d %b")
    fig.update_yaxes(range=[0, 1.15 * max(1, w.sum(axis=1).max())])
    return fig, w.set_axis([n[1] for n in names], axis=1).rename_axis("Week of").reset_index()


def tone(t, c):
    """Share of negative, neutral and positive comments per issue."""
    n = pd.crosstab(c["theme"], c["sentiment"]).reindex(index=t["theme"], columns=core.SENTIMENTS, fill_value=0)
    share = 100 * n.div(n.sum(axis=1), axis=0)
    fig = go.Figure()
    for label, colour in zip(core.SENTIMENTS, [RED, GREY, GREEN]):
        fig.add_bar(y=share.index, x=share[label], name=label, orientation="h", customdata=n[label], marker=dict(color=colour, line=dict(color="#fff", width=1.5), cornerradius=3),
                    hovertemplate="%{y}<br>" + label + ": %{x:.0f}% (%{customdata} comments)<extra></extra>")
    fig.update_layout(barmode="stack")
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont_color=INK)
    fig.update_xaxes(range=[0, 100], ticksuffix="%")
    return fig, n.rename_axis("Issue").reset_index()


def arrivals(rows):
    """Weekday by hour heatmap in Cairo time."""
    days = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]
    hours = ["0–4", "4–8", "8–12", "12–16", "16–20", "20–24"]
    m = pd.crosstab(rows["date"].dt.day_name(), rows["date"].dt.hour // 4).reindex(index=days, columns=range(6), fill_value=0)
    fig = go.Figure(go.Heatmap(z=m.values, x=hours, y=days, text=m.values, texttemplate="%{text}", showscale=False, xgap=3, ygap=3,
                               colorscale=[[0, "#eff5ff"], [1, "#5b8df0"]], hovertemplate="%{y}, %{x}: %{z}<extra></extra>"))
    fig.update_xaxes(type="category", side="top", showgrid=False)
    fig.update_yaxes(autorange="reversed", showgrid=False)
    return fig


def bars(t, y, series, text=None):
    """Horizontal stacked bars. series: [(column, label, colour)]"""
    fig = go.Figure()
    for col, label, colour in series:
        fig.add_bar(y=t[y], x=t[col], name=label, orientation="h", marker=dict(color=colour, line=dict(color="#f3f6fb", width=1.5), cornerradius=3),
                    text=t[text] if text and len(series) == 1 else None, textposition="outside", cliponaxis=False,
                    hovertemplate="%{y}<br>" + label + ": %{x}<extra></extra>")
    fig.update_layout(barmode="stack", showlegend=len(series) > 1)
    if text:
        fig.update_xaxes(range=[0, 1.18 * t[series[0][0]].max()])  # room for the labels
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont_color=INK)
    return fig


def plural(n, one, many=None):
    return f"{n:,} {one if n == 1 else many or one + 's'}"

# ---------- data ----------
@st.cache_data(show_spinner="Reading posts and comments")
def load(raw, name, stamp):
    read = pd.read_excel if name.endswith(".xlsx") else pd.read_csv
    return core.load(read(io.BytesIO(raw) if raw else name, dtype={"id": str}))


@st.cache_data(show_spinner=False)
def cached_file_sha256(path, size, modified_ns):
    return file_sha256(path)


def read_log():
    cols = ["id", "status", "owner", "note", "updated"]
    return pd.read_csv(LOG, dtype=str).fillna("") if LOG.exists() else pd.DataFrame(columns=cols, dtype=str)


def save_log(item, status, owner, note):
    log = read_log()
    row = pd.DataFrame([dict(id=item, status=status, owner=owner, note=note, updated=f"{datetime.now():%Y-%m-%d %H:%M}")])
    pd.concat([log[log["id"] != item], row], ignore_index=True).to_csv(LOG, index=False, encoding="utf-8-sig")


up = st.session_state.get("file")
try:
    if up:
        everything = load(up.getvalue(), up.name, 0)
    elif DATA.exists():
        everything = load(None, str(DATA), DATA.stat().st_mtime)
    else:
        st.title("CampusPulse")
        st.info("No data yet. Run the “Prepare the data” cell in the notebook, or upload a prepared CSV or Excel file.")
        st.file_uploader("Prepared file", type=["csv", "xlsx"], key="file")
        st.stop()
except Exception as e:
    st.error(f"Could not read the file. {e}")
    st.file_uploader("Choose another file", type=["csv", "xlsx"], key="file")
    st.stop()

playbook = pd.read_csv(PLAYBOOK) if PLAYBOOK.exists() else core.PLAYBOOK
log = read_log()
everything = everything.merge(log[["id", "status", "owner", "note"]], on="id", how="left")
everything["status"] = everything["status"].fillna("New")
everything[["owner", "note"]] = everything[["owner", "note"]].fillna("")
closed = everything["status"].isin(["Done", "Not relevant"])
everything["no_reply"] &= ~closed  # items the team has closed leave every open count
everything.loc[everything["status"] == "Not relevant", ["needs_answer", "is_question", "is_complaint"]] = False

# ---------- pages ----------
def go_to_desk(theme=None):
    st.session_state["desk_theme"] = theme or "All issues"
    st.session_state["desk_page"] = True


def action_centre():
    q = d[d["is_question"] & (d["type"] == "comment")]
    own, groups = q[q["source"] == OWN], d[(d["source"] != OWN) & d["no_reply"]]
    has_replies = d["replies"].notna().any()
    if len(own) and has_replies:
        st.html(f'<div class="lead">{own["no_reply"].sum()} of {plural(len(own), "question")} on the official page '
                f'{"has" if len(own) == 1 else "have"} no visible reply.</div>'
                '<div class="sub">Start with the cards marked Act now. Each one shows what was seen, one possible reading and a proposed follow-up.</div>')
    elif has_replies:
        asked = d[(d["source"] != OWN) & d["needs_answer"]]
        st.html(f'<div class="lead">{len(groups)} of {plural(len(asked), "question or complaint", "questions and complaints")} in the student groups '
                'have no visible reply.</div><div class="sub">Start with the cards marked Act now.</div>')
    else:
        st.html('<div class="lead">This file has no reply counts, so open items cannot be shown.</div>')
    acts = core.actions(d, playbook)
    c = d[(d["type"] == "comment") & ~d["is_ad"] & ~d["by_giu"] & d["sentiment"].notna()]
    neg = (c["sentiment"] == "Negative").mean() if len(c) else 0
    note = f"of {plural(len(c), 'comment')}."
    b = before[(before["type"] == "comment") & before["sentiment"].notna() & ~before["is_ad"]]
    if len(b) >= 30 and OWN in covered:
        now = c[c["source"].isin(covered)]
        if len(now) >= 30:
            diff = 100 * ((now["sentiment"] == "Negative").mean() - (b["sentiment"] == "Negative").mean())
            note += f" The official page is {'up' if diff >= 0 else 'down'} {abs(diff):.1f} points on the period before."
    need_own, need_groups = d[(d["source"] == OWN) & d["needs_answer"]], d[(d["source"] != OWN) & d["needs_answer"]]
    recent = scope[~scope["is_ad"]]
    end = recent["date"].max()
    now = acts.loc[acts["priority"] == "Act now", "theme"]
    said = recent[(recent["type"] == "comment") & ~recent["by_giu"] & recent["sentiment"].notna()]
    said_n = trend(said, end, "W", 9)
    said_neg = 100 * trend(said[said["sentiment"] == "Negative"], end, "W", 9) / said_n.where(said_n >= 10)  # weeks under 10 comments are too thin
    waiting = recent[recent["no_reply"]]
    tiles([("Open on GIU page", f"{need_own['no_reply'].sum():,}", f"of {plural(len(need_own), 'question or complaint', 'questions and complaints')} have no visible reply." if len(need_own)
            else "No official page questions in this selection.", "#2563eb", "#e3edff", trend(waiting[waiting["source"] == OWN], end, "M", 12), "New per month"),
           ("Open in groups", f"{len(groups):,}", f"of {len(need_groups):,}. Nobody has replied, not even other students." if len(need_groups)
            else "No student group questions in this selection.", "#0e7490", "#dcf3f8", trend(waiting[waiting["source"] != OWN], end, "W", 9), "New per week"),
           ("Negative comments", f"{neg:.0%}" if len(c) else "–", note, "#c81e2a", "#fde8ea", said_neg, "Share per week"),
           ("Issues to act on", len(now), f"of {plural(len(acts), 'issue')} have a trust or access risk, or unusually many negative comments.", "#14213d", "#e4e9f2",
            trend(waiting[waiting["theme"].isin(now)], end, "W", 9), "New per week")])

    left, right = st.columns([3, 1], vertical_alignment="bottom")
    left.header("Recommended actions")
    right.download_button("Download brief", brief(acts, own), "campuspulse_brief.html", "text/html", icon=":material/download:", width="stretch")
    if acts.empty:
        st.success("No issue has 3 or more open items in this selection.")
    show_all = len(acts) > 3 and st.session_state.get("all_actions", False)
    for i, a in acts.head(None if show_all else 3).iterrows():
        with st.container(border=True, key=f"card-{i}"):
            head, button = st.columns([4, 1], vertical_alignment="center")
            head.html(f'<div class="strip" style="background:{BADGE[a.priority][2]}">{badge(a.priority)}<span class="act">{escape(a.theme)}</span> '
                      f'<span class="own">&nbsp;Suggested owner: {escape(str(a.owner))}</span></div>')
            if button.button(f"Open {plural(a.open, 'item')}", key=f"go-{i}", width="stretch", type="primary" if a.priority == "Act now" else "secondary"):
                go_to_desk(a.theme)
                st.switch_page(DESK)
            share = f", {a.negative_share:.0%} of {plural(a.comments, 'comment')} negative" if a.comments >= 15 else ""
            for col, (k, t) in zip(st.columns(3), [
                    ("What the data shows", f"{plural(a.mentions, 'mention')}. {a.open} of {plural(a.asked, 'question or complaint', 'questions and complaints')} without a visible reply{share}."),
                    ("Possible reading", a.reading), ("Proposed follow-up", a.follow_up)]):
                col.html(f'<div class="k">{k}</div><div class="t">{escape(str(t))}</div>')
            with st.expander("See the evidence"):
                st.caption(f"Priority rule: {a.why.lower()}. Examples are the open items with the most likes, then the newest.")
                for r in core.examples(d, a.theme).itertuples():
                    quote(r)
    if len(acts) > 3:
        st.toggle(f"Show all {len(acts)} issues", key="all_actions")

    a, b = st.columns(2)
    asked = scope[scope["needs_answer"]]
    if len(asked):
        with a:
            fig, t = weekly(asked, asked["no_reply"], [(True, "No visible reply", RED), (False, "Replied or closed", GREEN)])
            chart(fig, "Questions and complaints in the latest nine weeks", t, 360, "Weeks start on Monday. Group records start in late September 2026.")
    felt = core.issues(d)
    felt = felt[felt["comments"] >= 8].head(10)
    if len(felt):
        with b:
            fig, t = tone(felt, c)
            chart(fig, "How people feel about each issue", t, 360, "Share of comments. Issues with 8 or more comments.")
    a, b = st.columns(2)
    with a:
        o = d[d["no_reply"] & (d["theme"] != core.UNSORTED)]
        t = pd.crosstab(o["theme"], o["source"].eq(OWN)).reindex(columns=[True, False], fill_value=0)
        t.columns = ["own", "groups"]
        t = t.assign(total=t.sum(axis=1)).sort_values("total", ascending=False).head(8).reset_index()
        chart(bars(t, "theme", [("own", "Official page", BLUE), ("groups", "Student groups", CYAN)]), "Where the open items are",
              t.rename(columns={"theme": "Issue", "own": "Official page", "groups": "Student groups", "total": "Total"}))
    with b:
        h = everything[(everything["source"] == OWN) & (everything["type"] == "comment") & everything["is_question"]]
        t = h.groupby(h["date"].dt.year)["no_reply"].agg(["size", "sum"]).reset_index()
        t.columns = ["year", "asked", "open"]
        t["answered"] = t["asked"] - t["open"]
        fig = go.Figure()
        for col, label, colour in [("open", "No visible reply", RED), ("answered", "Replied or closed", GREEN)]:
            fig.add_bar(x=t["year"].astype(str), y=t[col], name=label, marker=dict(color=colour, line=dict(color="#f3f6fb", width=1.5), cornerradius=3),
                        hovertemplate="%{x}<br>" + label + ": %{y}<extra></extra>")
        fig.update_layout(barmode="stack")
        fig.update_xaxes(showgrid=False, type="category")
        chart(fig, "Questions on the official page by year", t.rename(columns=str.capitalize),
              note=None)


def brief(acts, own):
    rows = "".join(f"<tr><td>{escape(a.priority)}</td><td><b>{escape(a.theme)}</b><br>{a.open} open of {a.asked}</td><td>{escape(str(a.reading))}</td>"
                   f"<td>{escape(str(a.follow_up))}</td><td>{escape(str(a.owner))}</td></tr>" for a in acts.itertuples())
    return (f"""<!doctype html><meta charset="utf-8"><title>CampusPulse brief</title><style>body{{font:15px/1.5 system-ui,sans-serif;max-width:960px;margin:32px auto;padding:0 16px;color:#191919}}
table{{border-collapse:collapse;width:100%}}td,th{{border-bottom:1px solid #d9e2ee;padding:10px 8px;text-align:left;vertical-align:top}}th{{color:#666;font-weight:600}}</style>
<h1>CampusPulse brief</h1><p>German International University (GIU)</p><p>{escape(period)}, records from {d.date.min():%d %b %Y} to {d.date.max():%d %b %Y}. Sources: {escape(', '.join(chosen))}.</p>
<p><b>{own.no_reply.sum()} of {plural(len(own), 'question')} on the official page without a visible reply.</b></p>
<table><tr><th>Priority</th><th>What the data shows</th><th>Possible reading</th><th>Proposed follow-up</th><th>Suggested owner</th></tr>{rows}</table>
<p>These are patterns in collected Facebook discussions. They do not represent all students or show causes. Check the source records before acting.</p>""").encode()


def response_desk():
    st.html('<div class="lead">Work through the open questions and complaints.</div>'
            '<div class="sub">Pick a row to read it, draft a reply and record who is handling it. The app never posts to Facebook.</div>')
    base = d[d["needs_answer"] | d["status"].ne("New")]
    states = [("To handle", int((base["no_reply"] & base["status"].eq("New")).sum()), RED), ("Assigned", int(base["status"].eq("Assigned").sum()), AMBER),
              ("Closed by the team", int(base["status"].isin(["Done", "Not relevant"]).sum()), GREEN)]
    states.append(("Already had a reply", len(base) - sum(s[1] for s in states), GREY))
    with st.container(border=True, key="panel-progress"):
        st.html('<div class="prog">' + "".join(f'<i style="background:{c};width:{100 * n / max(1, len(base)):.1f}%"></i>' for _, n, c in states if n) + '</div><div class="lg">'
                + "".join(f'<span><i style="background:{c}"></i>{k}: <b style="color:#231f20">{n:,}</b></span>' for k, n, c in states) + "</div>")
    options = ["All issues", *sorted(base["theme"].unique())]
    if st.session_state.get("desk_theme") not in options:
        st.session_state["desk_theme"] = "All issues"
    a, b, c = st.columns([2, 2, 2])
    theme = a.selectbox("Issue", options, key="desk_theme")
    kind = b.segmented_control("Type", ["All", "Questions", "Complaints"], default="All")
    state = c.segmented_control("Show", ["Open", "Assigned", "Closed", "Everything"], default="Open")
    t = base if theme == "All issues" else base[base["theme"] == theme]
    t = t[t["is_question"]] if kind == "Questions" else t[t["is_complaint"]] if kind == "Complaints" else t
    t = {"Open": t[t["no_reply"]], "Assigned": t[t["status"] == "Assigned"],
         "Closed": t[t["status"].isin(["Done", "Not relevant"])]}.get(state, t)
    t = t.assign(first=t["source"].eq(OWN) & t["theme"].isin(core.RISK), own=t["source"].eq(OWN)).sort_values(
        ["first", "own", "date"], ascending=False).reset_index(drop=True)
    if t.empty:
        return st.info("Nothing matches these filters.")
    left, right = st.columns([3, 2], gap="medium")
    with left:
        st.caption(f"{plural(len(t), 'item')}. Contact and scam reports on the official page first, then the rest of the page, then the groups.")
        view = pd.DataFrame({"Message": t["text"].str.replace(r"\s+", " ", regex=True), "Issue": t["theme"], "Where": t["source"],
                             "Date": t["date"].dt.date})
        picked = st.dataframe(view, hide_index=True, on_select="rerun", selection_mode="single-row", height=560, width="stretch",
                              column_config={"Message": st.column_config.TextColumn(width=190), "Issue": st.column_config.TextColumn(width=150), "Where": st.column_config.TextColumn(width=95), "Date": st.column_config.DateColumn(format="DD MMM YYYY", width=95)}).selection.rows
        safe = view.assign(Status=t["status"], Owner=t["owner"], Link=t["url"]).map(lambda v: "'" + v if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v)
        st.download_button("Download this list", safe.to_csv(index=False).encode("utf-8-sig"), "campuspulse_open_items.csv", icon=":material/download:")
    with right:
        r = t.iloc[picked[0] if picked and picked[0] < len(t) else 0]
        with st.container(border=True, key="card-item"):
            st.html(f'<span class="act">{escape(r.theme)}</span> <span class="own">&nbsp;{"Question" if r.is_question else "Complaint"}</span>')
            quote(r)
            parent = everything[(everything["post_id"] == r.post_id) & (everything["type"] == "post")]
            if r.type == "comment" and len(parent):
                with st.expander("The post it was written under"):
                    quote(parent.iloc[0])
            default = r.owner or next(iter(playbook.loc[playbook["theme"] == r.theme, "owner"]), "")
            with st.form(f"item-{r.id}", border=False):
                a, b = st.columns(2)
                status = a.selectbox("Status", STATUSES, STATUSES.index(r.status) if r.status in STATUSES else 0)
                owner = b.text_input("Owner", default)
                text = st.text_input("Note", r.note)
                if st.form_submit_button("Save", type="primary", width="stretch"):
                    save_log(r.id, status, owner, text)
                    st.rerun()
            st.markdown("**Reply draft**")
            st.caption("Fill in the blanks with confirmed facts before you post it.")
            st.code(core.reply_draft(r.theme), language=None, wrap_lines=True)
    asked = d[d["needs_answer"]]
    if len(asked):
        chart(arrivals(asked), "When questions and complaints arrive", height=300, note="Number of messages by day and hour, Cairo time. Use it to plan who covers replies.")


def issue_page():
    t = core.issues(d)
    if t.empty:
        return st.info("No issue matches these filters.")
    st.html(f'<div class="lead">“{escape(t.iloc[0].theme)}” has the most open items, with {t.iloc[0].open} of {t.iloc[0].asked}.</div>'
            '<div class="sub">Compare issues first, then choose one to see where it starts and what people wrote.</div>')
    st.dataframe(t.assign(negative_share=(100 * t["negative_share"]).round()), hide_index=True, width="stretch", height=38 + 35 * len(t), column_order=["theme", "open", "asked", "mentions", "negative_share"], column_config={
        "theme": "Issue", "open": st.column_config.ProgressColumn("Open items", format="%d", min_value=0, max_value=int(max(1, t["open"].max()))),
        "asked": "Questions and complaints", "mentions": "All mentions",
        "negative_share": st.column_config.NumberColumn("Negative comments", format="%d%%", help="Share of the issue's comments labelled negative by the sentiment model")})
    theme = st.selectbox("Look closer at", t["theme"], key="issue_theme")
    x, row = d[(d["theme"] == theme) & ~d["is_ad"] & ~d["by_giu"]], t[t["theme"] == theme].iloc[0]
    plan = playbook[playbook["theme"] == theme]
    with st.container(border=True, key="card-issue"):
        a, b = st.columns([4, 1], vertical_alignment="center")
        a.html(f'<div class="k">Proposed follow-up, {escape(str(plan.owner.iloc[0])) if len(plan) else "no owner set"}</div>'
               f'<div class="t">{escape(str(plan.follow_up.iloc[0])) if len(plan) else "Add one on the Data and method page."}</div>')
        if b.button(f"Open {plural(row.open, 'item')}", width="stretch", type="primary"):
            go_to_desk(theme)
            st.switch_page(DESK)
    a, b = st.columns(2, gap="medium")
    with a:
        c = x[(x["type"] == "comment") & x["sentiment"].notna()]
        s = pd.crosstab(c["source"], c["sentiment"]).reindex(columns=core.SENTIMENTS, fill_value=0).reset_index()
        if len(s):
            chart(bars(s, "source", [("Negative", "Negative", RED), ("Neutral", "Neutral", GREY), ("Positive", "Positive", GREEN)]),
                  "Comment sentiment by source", s.rename(columns={"source": "Source"}), 260)
        recent = scope[(scope["theme"] == theme) & ~scope["is_ad"] & ~scope["by_giu"]]
        if len(recent):
            fig, w = weekly(recent, recent["source"].eq(OWN), [(True, "Official page", BLUE), (False, "Student groups", CYAN)])
            chart(fig, "Mentions in the latest nine weeks", w, 280)
    with b:
        st.subheader("What people wrote")
        st.caption("Open items with the most likes, then the newest. They are illustrations, not a sample.")
        for r in core.examples(d, theme, 6).itertuples():
            quote(r)


VERDICT = {"Above usual": ("Do more, and measure", "#0b7a55"), "Around usual": ("Keep, no clear signal", "#2563eb"),
           "Below usual": ("Rework before repeating", "#c81e2a"), "Too few posts": ("Too few posts to judge", "#55657a")}
ICONS = {"Video": "▶", "Album": "❐", "Single image": "▣", "Text or link": "≡"}


def legend(items):
    return '<div class="lg">' + "".join(f'<span><i style="background:{c}"></i>{n}</span>' for n, c in items) + "</div>"


def panel(title, body, note):
    with st.container(border=True, key=f"panel-{title}"):
        st.subheader(title)
        st.caption(note)
        st.html(body)


def columns_html(t):
    """Columns coloured by signal, with the number of posts under each one."""
    top = max(1, t["median"].max())
    return '<div class="vc">' + "".join(
        f'<div title="{escape(str(r.name))}: median {r.median:.0f}, {plural(r.posts, "post")}">{r.median:.0f}<i style="height:{140 * r.median / top:.0f}px;background:{SIGNAL.get(r.signal, BLUE)}"></i>'
        f'<small>{escape(str(r.name)[:3] if "–" not in str(r.name) else str(r.name))}</small><small>{r.posts}</small></div>' for r in t.itertuples(index=False)) + "</div>"


def against_usual(t):
    """Bars left or right of a usual post, on a log scale so that half and double are equally far away."""
    reach = max(.3, np.abs(np.log2(t["index_"].clip(lower=.1))).max())
    out = '<div class="dv dvh"><span></span><div class="ax"><span>Weaker</span><span>Usual</span><span>Stronger</span></div><span></span></div>'
    for r in t.itertuples():
        step = np.log2(max(r.index_, .1))
        out += (f'<div class="dv"><span>{escape(r.name)}<br><span class="m2">{plural(r.posts, "post")}</span></span><div class="ax"><i style="background:{SIGNAL[r.signal]};'
                f'width:{max(48 * abs(step) / reach, .6):.1f}%;{"left" if step >= 0 else "right"}:50%"></i></div><b>{r.index_:.1f}×</b></div>')
    return out


def mix_html(p, contents, usual):
    m = p.groupby(["content", "format"])["interactions"].agg(["median", "size"])
    out = '<div class="hm"><div></div>' + "".join(f'<div class="h">{i}<br>{f}</div>' for f, i in ICONS.items())
    for content in contents:
        out += f'<div class="l">{escape(content)}</div>'
        for f in ICONS:
            if (content, f) not in m.index:
                out += '<div style="background:#f3f6fb;color:#666">–</div>'
                continue
            value, n = m.loc[(content, f)]
            z = min(1, value / (3 * usual or 1))
            style = "background:#eef2f7;color:#55657a" if n < 3 else f"background:color-mix(in srgb,#1d4ed8 {8 + 92 * z:.0f}%,#fff);color:{'#fff' if z > .65 else INK}"
            out += f'<div style="{style}"><b>{value:.0f}</b><small>{plural(int(n), "post")}</small></div>'
    return out + "</div>"


def content_page():
    p = core.official_posts(d)
    if len(p) < 8:
        return st.info("Fewer than 8 official posts match. Include the official page and choose a longer period.")
    p = p.assign(weekday=p["date"].dt.day_name(), hour=(p["date"].dt.hour // 4).map(lambda h: f"{4 * h}–{4 * h + 4}"))
    usual = p["interactions"].median()
    get = lambda by, order=None: (lambda t: t.set_index("name").loc[[o for o in order if o in set(t["name"])]].reset_index() if order else t)(
        core.content_table(p, by).rename(columns={by: "name", "index": "index_"}))
    formats, kinds = get("format"), get("content")
    kinds = kinds[kinds["name"] != "Condolences"]
    days = get("weekday", ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"])
    hours = get("hour", [f"{h}–{h + 4}" for h in range(0, 24, 4)])
    # A format can look strong only because of one subject, so test it again without its most common subject
    depends, extra = set(), {}
    for r in formats[formats["signal"] == "Above usual"].itertuples():
        x = p[p["format"] == r.name]
        subject = x["content"].value_counts().index[0]
        rest = x.loc[x["content"] != subject, "interactions"]
        if len(rest) < 8 or rest.median() / usual < 1.25:
            depends.add(r.name)
            extra[r.name] = (f" Without {subject.lower()}, the result is {rest.median() / usual:.1f}× ({plural(len(rest), 'post')})." if len(rest)
                             else f" All of them are about {subject.lower()}.")
    mix = p[~p["content"].isin(["Condolences", "Other"])].groupby(["content", "format"])["interactions"].agg(["median", "size"])
    mix = mix[mix["size"] >= 8].sort_values("median", ascending=False)
    lead = (f"The strongest mix is {mix.index[0][0].lower()} as {mix.index[0][1].lower()}, at {mix.iloc[0]['median'] / usual:.1f}× a usual post." if len(mix) and usual
            else f"The median official post gets {usual:.0f} interactions.")
    st.html(f'<div class="lead">{escape(lead)}</div><div class="sub">Based on {plural(len(p), "official post")}. '
            'Differences can come from the subject or the date, so treat them as ideas to test.</div>')
    st.html(f'<div class="how"><div><b>A usual post</b>Gets {usual:.0f} interactions, which are likes, comments and shares together. Half of the posts got more and half got less.</div>'
            '<div><b>The × number</b>Compares a group of posts with a usual post. 1.0× is the same and 2.0× is twice as many interactions.</div>'
            '<div><b>The colours</b>Green is 1.25× or more, red is 0.75× or less and blue is in between. Grey has fewer than 8 posts, too few to judge.</div></div>')
    st.header("Which format works")
    tint = {"#0b7a55": "#dff5ec", "#2563eb": "#e3edff", "#c81e2a": "#fde8ea", "#55657a": "#e9edf3"}
    widest = np.log10(max(1, p["interactions"].max()) + 1)
    place = lambda v: 6 + 228 * np.log10(v + 1) / widest
    cards = ""
    for r in formats.itertuples():
        chip, colour = ("Depends on the subject", "#2563eb") if r.name in depends else VERDICT[r.signal]
        x = p.loc[p["format"] == r.name, "interactions"]
        dots = "".join(f'<circle cx="{place(v):.1f}" cy="{7 + 26 * (i * 37 % 23) / 22:.1f}" r="3.6" fill="{colour}" opacity=".55"/>' for i, v in enumerate(x))
        strip = svg_image(f'<svg xmlns="http://www.w3.org/2000/svg" width="240" height="40" viewBox="0 0 240 40">{dots}<path d="M{place(usual):.1f},0V40" stroke="#191919" stroke-width="1.6" stroke-dasharray="4 3"/></svg>',
                          "Interactions of each post")
        cards += (f'<div class="fm" style="--c:{colour};--b:{tint[colour]}"><div class="ft"><span class="ic">{ICONS.get(r.name, "")}</span><b>{escape(r.name)}</b></div>'
                  f'<div class="fb">{r.index_:.1f}× <small>a usual post</small></div>{strip}<span class="fv">{chip}</span>'
                  f'<p>{(x > usual).sum()} of {plural(r.posts, "post")} did better than a usual post.{escape(extra.get(r.name, ""))}</p></div>')
    st.html(f'<div class="cgrid c4">{cards}</div><div class="m2" style="margin-top:8px">Each dot is one post, and dots further right got more interactions. The dashed line is a usual post.</div>')

    enough = kinds[kinds["signal"] != "Too few posts"]
    kinds_say = (f"{enough.iloc[0]['name']} does best, at {enough.iloc[0].index_:.1f}× a usual post. {enough.iloc[-1]['name']} is weakest, at {enough.iloc[-1].index_:.1f}×."
                 if len(enough) > 1 else "There are too few posts per subject to compare them.")
    mix_say = (f"For the next {mix.index[0][0].lower()} post, try {mix.index[0][1].lower()} first. Its median is {mix.iloc[0]['median']:.0f} interactions." if len(mix)
               else "No mix has 8 or more posts yet, so treat every cell as a hint.")

    def timing(t, unit, suffix=""):
        up = t[t["signal"] == "Above usual"].sort_values("median", ascending=False)
        if up.empty:
            return f"No {unit} clearly does better than usual, so timing matters less than the subject."
        return (f"{up.iloc[0]['name']}{suffix} does best, with a median of {up.iloc[0]['median']:.0f} from {up.iloc[0].posts} posts. "
                "The subject may explain this, so test it before you change the plan.")
    signals = legend([(k if k != "Too few posts" else "Fewer than 8 posts", c) for k, c in SIGNAL.items()])
    a, b = st.columns(2)
    with a:
        panel("Which content works", take(kinds_say) + signals + against_usual(kinds), "Bars to the right did better than a usual post. Bars to the left did worse.")
    with b:
        panel("Best mix of content and format", take(mix_say) + mix_html(p, kinds["name"], usual), "Each cell is the median interactions for one subject in one format. Darker blue is stronger. Grey cells have fewer than 3 posts.")
    a, b = st.columns(2)
    with a:
        top = p[p["content"] != "Condolences"].nlargest(5, "interactions")
        parts = [("Likes", BLUE, "likes"), ("Comments", CYAN, "replies"), ("Shares", AMBER, "shares")]
        body = take(f"These {len(top)} posts earned {top['interactions'].sum() / max(1, p['interactions'].sum()):.0%} of all interactions in this period. Use them as models for new posts.")
        body += legend([x[:2] for x in parts])
        for i, r in enumerate(top.itertuples(), 1):
            seg = "".join(f'<i title="{n}: {getattr(r, col):,.0f}" style="width:{80 * getattr(r, col) / max(1, top["interactions"].max()):.1f}%;background:{c}"></i>'
                          for n, c, col in parts if getattr(r, col) > 0)
            body += (f'<div class="tp"><span class="no">{i}</span><div class="tx" dir="auto">{escape(r.text[:300])}</div><div class="bx">{seg}<b>{r.interactions:,.0f}</b></div>'
                     f'<div class="mt">{escape(r.format)} · {escape(r.content)} · {r.date:%d %b %Y} · <a href="{escape(r.url)}" target="_blank" rel="noopener">Open on Facebook</a></div></div>')
        panel("Posts that got the most interactions", body, "Longer bars mean more interactions. Condolence posts are left out.")
    with b:
        panel("Best day to post", take(timing(days, "day")) + signals + columns_html(days), "Median interactions for posts on each day. The number of posts is under each column.")
        panel("Best time to post", take(timing(hours, "time", ":00")) + signals + columns_html(hours), "Median interactions by hour, Cairo time. The number of posts is under each column.")
    m = p.groupby(p["date"].dt.to_period("M"))["interactions"].agg(median="median", posts="size").tail(12).reset_index()
    full = m[m["posts"] >= 3]
    best = full.loc[full["median"].idxmax()] if len(full) else None
    say = take(f"{best['date'].strftime('%B')} was the strongest month, with a median of {best['median']:.0f} from {best.posts} posts.") if best is not None else ""
    panel("Results month by month", say + columns_html(m.assign(name=m["date"].dt.strftime("%b"), signal="")), "Median interactions, latest 12 months that have posts. The number of posts is under each column.")
    st.header("Posts to complete")
    st.caption("These posts still have unanswered questions under them. Add the missing detail to the post, then reply.")
    fix = p[p["open"] > 0].sort_values(["open", "date"], ascending=False).head(6)
    if fix.empty:
        st.success("No official post has open questions in this selection.")
    st.html('<div class="cgrid c3">' + "".join(
        f'<div class="fx"><div class="ct">{r.open}<small>open</small></div><div><div class="tx" dir="auto">{escape(r.text[:300])}</div><div class="m2">{r.open} of {r.asked} open · {r.date:%d %b %Y} · '
        f'<a href="{escape(r.url)}" target="_blank" rel="noopener">Open on Facebook</a></div></div></div>' for r in fix.itertuples()) + "</div>")
    with st.expander("Show the numbers as a table"):
        t = pd.concat([x.assign(Group=g) for g, x in [("Format", formats), ("Content", kinds), ("Weekday", days), ("Hour", hours)]])
        st.dataframe(t.assign(index_=t["index_"].round(1), signal=["Depends on the subject" if n in depends else VERDICT[v][0] for n, v in zip(t["name"], t["signal"])])[["Group", "name", "posts", "median", "index_", "signal"]].set_axis(
            ["Group", "Name", "Posts", "Median interactions", "Against usual", "Signal"], axis=1), hide_index=True, width="stretch")


def pick_topic(theme=None):
    st.session_state["topic"], st.session_state["query"] = theme, ""


def own_topic():
    st.session_state["topic"] = None


def popular():
    return core.issues(d).sort_values(["mentions", "theme"], ascending=[False, True]).head(8)


def search_page():
    theme, query = st.session_state.get("topic"), st.session_state.get("query", "").strip()
    t = core.issues(d)
    if theme:
        row = t[t["theme"] == theme]
        feel = "" if row.empty or not row.iloc[0].comments else f", {row.iloc[0].negative_share:.0%} of {plural(row.iloc[0].comments, 'comment')} negative"
        about = ("No records for this topic in this selection." if row.empty
                 else f"{plural(row.iloc[0].mentions, 'mention')}, {row.iloc[0].open} still open{feel}. Open items come first, then the newest."
                      + (" The first 20 are shown." if row.iloc[0].mentions > 20 else ""))
        st.html(f'<div class="lead">{escape(theme)}</div><div class="sub">{escape(about)}</div>')
    else:
        st.html('<div class="lead">Search by a popular topic, or write your own.</div>'
                '<div class="sub">Results show the original posts and comments. The search also finds close matches, but it does not write an answer.</div>')
    st.header("Ask the evidence (RAG)")
    st.caption("Ask in Arabic or English. Counts use the complete filtered records when supported; other numerical questions abstain rather than estimate from excerpts.")
    first_date, last_date = d["date"].min().date(), d["date"].max().date()
    with st.container(border=True, key="card-rag"):
        st.caption(f"Sources: {', '.join(chosen)} · Date range starts within the current {period} filter.")
        with st.form("rag-question", border=False):
            question = st.text_area("Question in Arabic or English", key="rag_question",
                                    placeholder="For example: How many comments? / كم عدد التعليقات؟", height=100)
            date_col, retrieval_col, generation_col = st.columns([2, 1, 1], vertical_alignment="bottom")
            evidence_dates = date_col.date_input("Evidence date range", value=(first_date, last_date),
                                                 min_value=first_date, max_value=last_date, key="rag_date_range")
            retrieval_label = retrieval_col.selectbox("Retrieval mode", ["Lexical", "Hybrid"], key="rag_retrieval_mode",
                                                       help="Hybrid requires the optional local BGE-M3 model and private semantic index.")
            generate = generation_col.checkbox("Local cited draft", key="rag_generate",
                                                help="Uses only the configured local model. The draft is not a verified conclusion.")
            submitted = st.form_submit_button("Ask the evidence service", type="primary", key="rag_submit")
        st.caption("Retrieved excerpts and record identifiers are intentionally hidden. Generated drafts remain subject to human review.")
        if submitted:
            if len(evidence_dates) != 2:
                st.error("Choose both a start date and an end date.")
            else:
                try:
                    if up:
                        snapshot_sha256 = hashlib.sha256(up.getvalue()).hexdigest()
                    else:
                        data_stat = DATA.stat()
                        snapshot_sha256 = cached_file_sha256(str(DATA), data_stat.st_size, data_stat.st_mtime_ns)
                    payload = build_snapshot_payload(question, chosen, evidence_dates[0], evidence_dates[1],
                                                     snapshot_sha256, retrieval_label.lower(), generate)
                    response = ask_snapshot(payload)
                except (OSError, RuntimeError, ValueError) as error:
                    st.error(str(error))
                else:
                    status, answer = response.get("status"), response.get("answer")
                    if not isinstance(answer, str):
                        st.error("Evidence service returned a response without a readable answer.")
                    elif status == "insufficient":
                        st.warning(safe_text(answer))
                    elif status in {"answered", "retrieved", "generated"}:
                        st.text(safe_text(answer))
                    else:
                        st.error("Evidence service returned an unrecognized response.")
                    if response.get("mode") == "structured-count":
                        st.caption("Structured calculation over all records matching the selected filters.")
                        counts = response.get("counts", {})
                        count_rows = []
                        if isinstance(counts, dict):
                            for source, values in counts.items():
                                if isinstance(values, dict):
                                    count_rows.append({"Source": safe_text(source),
                                                      **{safe_text(kind): int(value) for kind, value in values.items()}})
                                elif isinstance(values, (int, float)):
                                    count_rows.append({"Source": safe_text(source), "Records": int(values)})
                        if count_rows:
                            st.dataframe(pd.DataFrame(count_rows), hide_index=True, width="stretch")
                    if response.get("generation_note"):
                        st.caption(safe_text(response["generation_note"]))
                    citations = response.get("citations", [])
                    if isinstance(citations, list) and citations:
                        st.subheader("Numbered citations")
                        for number, citation in enumerate(citations, 1):
                            if not isinstance(citation, dict):
                                st.error("Evidence service returned a malformed citation.")
                                break
                            try:
                                published = datetime.fromisoformat(str(citation["date"]).replace("Z", "+00:00")).strftime("%d %b %Y")
                            except (KeyError, TypeError, ValueError):
                                published = "Date unavailable"
                            source = safe_text(citation.get("source", "Unknown source"))
                            kind = safe_text(citation.get("kind", "evidence"))
                            st.write(f"[{number}] {source} · {published} · {kind}")
    with st.container(border=True, key="card-search"):
        with st.form("own-topic", border=False):
            st.markdown("**Write your own topic**  \n:gray[:small[Type any word or question in English or Arabic, for example deposit, scholarship or مواعيد الباص.]]")
            a, b = st.columns([6, 1], vertical_alignment="bottom")
            a.text_input("Your topic", key="query", placeholder="Write a topic here", label_visibility="collapsed")
            b.form_submit_button("Search", type="primary", width="stretch", on_click=own_topic)
    if theme:
        a, b, _ = st.columns([1.4, 1.2, 2.4])
        a.button("Show all popular topics", on_click=pick_topic, width="stretch")
        if len(row) and row.iloc[0].open and b.button(f"Open {plural(row.iloc[0].open, 'item')}", type="primary", width="stretch"):
            go_to_desk(theme)
            st.switch_page(DESK)
        for r in d[(d["theme"] == theme) & ~d["is_ad"] & ~d["by_giu"]].sort_values(["no_reply", "date"], ascending=False).head(20).itertuples():
            quote(r)
    elif query:
        st.button("Show popular topics", on_click=pick_topic)
        hits = core.retrieve(d, query)
        if hits.empty:
            return st.info("No close match. Try other words or a longer period.")
        st.markdown(f"**{plural(len(hits), 'closest record')}.** {int(hits['no_reply'].sum())} still open. Main issue: {hits['theme'].mode()[0]}.")
        for r in hits.itertuples():
            quote(r)
    else:
        st.header("Popular topics")
        rows = list(popular().itertuples())
        for start in range(0, len(rows), 4):
            for col, r in zip(st.columns(4), rows[start:start + 4]):
                col.button(f"**{r.theme}**  \n:gray[:small[{plural(r.mentions, 'mention')}, {r.open} open]]", key=f"tc-{r.Index}", on_click=pick_topic, args=(r.theme,), width="stretch")


def data_page():
    st.html('<div class="lead">What this dashboard can and cannot tell you.</div>')
    st.markdown("""
- **Coverage.** These are collected Facebook records. They do not represent all students, and they do not show why people enrol.
- **No visible reply** means Facebook showed zero replies when the data was collected. A private message or a later reply would not show.
- **Replied** means anyone replied. The data does not show whether that reply came from the university.
- **Sentiment** is the model's label. It has not been checked against human labels yet, and it can misread jokes and name tags.
- **Issues** come from word patterns in English, Arabic and Franco-Arabic, then the topic model, then the parent post.
- **Adverts** in the groups, such as tutoring and rentals, are left out of issue counts.
- **Priority** is a fixed rule. Act now: a trust or access risk, or a negative share at least 1.5 times the average. Plan: 10 or more open items. Watch: 3 to 9.
- **Privacy.** Author names, phone numbers, student numbers and private emails are removed. Names typed inside a message can remain.
""")
    t = everything.groupby("source").agg(Posts=("type", lambda s: (s == "post").sum()), Comments=("type", lambda s: (s == "comment").sum()),
                                         Adverts=("is_ad", "sum"), First=("date", "min"), Last=("date", "max")).rename_axis("Source").reset_index()
    st.header("Coverage")
    st.dataframe(t, hide_index=True, width="stretch", column_config={c: st.column_config.DateColumn(format="DD MMM YYYY") for c in ["First", "Last"]})
    basis = everything.loc[~everything["is_ad"], "theme_basis"].value_counts(normalize=True)
    st.caption("How issues were assigned: " + ", ".join(f"{k.lower() if k != 'None' else 'not sorted'} {v:.0%}" for k, v in basis.items() if v >= .005) + ".")
    st.header("Owners and follow-ups")
    st.caption("These are starting suggestions. Change them to match the university's real offices.")
    edited = st.data_editor(playbook, hide_index=True, width="stretch", disabled=["theme"], key="playbook",
                            column_config={"theme": "Issue", "owner": "Owner", "follow_up": st.column_config.TextColumn("Proposed follow-up", width="large"),
                                           "reading": st.column_config.TextColumn("Possible reading", width="large")})
    if st.button("Save owners and follow-ups", type="primary"):
        edited.to_csv(PLAYBOOK, index=False, encoding="utf-8-sig")
        st.rerun()
    st.header("Use another file")
    st.file_uploader("CSV or Excel with type, source, date and text columns", type=["csv", "xlsx"], key="file")

# ---------- navigation and filters ----------
DESK = st.Page(response_desk, title="Response desk", icon=":material/forum:")
SEARCH = st.Page(
    search_page,
    title="Ask the evidence (RAG)",
    icon=":material/travel_explore:",
    url_path="rag_page",
    help="Ask questions over the local snapshot, filter sources and dates, and inspect numbered citations.",
)
PAGES = [st.Page(action_centre, title="Action centre", icon=":material/flag:", default=True), DESK,
         st.Page(issue_page, title="Issues", icon=":material/warning:"), st.Page(content_page, title="Content results", icon=":material/bar_chart:"),
         SEARCH, st.Page(data_page, title="Data and method", icon=":material/info:")]
nav = st.navigation(PAGES, position="hidden")
if LOGO.exists():
    st.html(f'<div class="brand"><img src="data:image/png;base64,{base64.b64encode(LOGO.read_bytes()).decode()}" alt="German International University (GIU)"></div>')

names = sorted(everything["source"].unique(), key=lambda s: (s != OWN, s))
chosen = st.session_state.setdefault("sources", names)
chosen = [n for n in names if n in chosen] or names
SOURCE_ICONS = {OWN: "campaign", "Community group": "groups", "Students group": "school"}


def switch_source(name):
    left = [n for n in names if (n in chosen) != (n == name)]
    st.session_state["sources"] = left or chosen  # at least one source stays on


one, *cols = st.columns([1.1, *[1.25] * len(names)], vertical_alignment="bottom")
period = one.selectbox("Period", list(core.PERIODS), index=2, key="period")
scope = everything[everything["source"].isin(chosen)]
d, before, covered = core.window(scope, core.PERIODS[period])
since = scope["date"].max() - pd.to_timedelta(core.PERIODS[period], unit="D") if core.PERIODS[period] else pd.Timestamp.min
counts = everything[~everything["is_ad"] & (everything["date"] > since)]["source"].value_counts()
for i, (col, name) in enumerate(zip(cols, names)):
    on = name in chosen
    col.button(f"**{name}** :material/{'check_circle' if on else 'radio_button_unchecked'}:  \n:gray[:small[{plural(int(counts.get(name, 0)), 'record')}]]", key=f"src-{'on' if on else 'off'}-{i}",
               icon=f":material/{SOURCE_ICONS.get(name, 'public')}:", on_click=switch_source, args=(name,), width="stretch", help="Click to include or leave out this source")

with st.sidebar:
    for page in PAGES:
        st.page_link(page)
        if page is SEARCH and nav == SEARCH and len(d):
            with st.container(key="topics"):
                st.button("Write your own topic", key="own", type="tertiary", icon=":material/edit:", on_click=pick_topic)
                st.caption("Popular topics")
                for r in popular().itertuples():
                    st.button(f"**{r.theme}** ({r.mentions:,})" if st.session_state.get("topic") == r.theme else f"{r.theme} ({r.mentions:,})",
                              key=f"nav-{r.Index}", type="tertiary", on_click=pick_topic, args=(r.theme,), width="stretch")
if d.empty:
    st.info("No records match these filters.")
else:
    nav.run()

