"""Til Draft Do Us Part: live custom playoff scoreboard and bracket (Streamlit)."""

import html
import time

import streamlit as st

from scoring import evaluate_bracket, lineups_from_league, nfl_week_today

# =============================================================================
# EDIT THIS: your league and bracket. Use ESPN team names.
#   id:      a short name for the game, used by later rounds
#   bracket: "champ", "consolation" or "toilet"
#   weeks:   NFL week(s) the game is scored over, e.g. [16, 17] for a two-week final
#   a / b:   a team name, or "W:<id>" / "L:<id>" for the winner / loser of an earlier game
# =============================================================================
LEAGUE_ID = 46350718   # the number after leagueId= in your ESPN league URL (0 = demo mode)
YEAR = 2026
BRACKET = [
    dict(id="SF1", bracket="champ", label="Semifinal 1", weeks=[15], a="Kyle's Deluxe Team", b="Colin\u2019s Horse Johnson"),
    dict(id="SF2", bracket="champ", label="Semifinal 2", weeks=[15], a="Big Hammer", b="Ball and Chained"),
    dict(id="CON1", bracket="consolation", label="Consolation 1", weeks=[15], a="Justin Tugger", b="Stitch's Sticky Sausage"),
    dict(id="CON2", bracket="consolation", label="Consolation 2", weeks=[15], a="Game of Throws", b="Maye i Chase your Jefferson"),
    dict(id="FINAL", bracket="champ", label="Championship", weeks=[16, 17], a="W:SF1", b="W:SF2"),
    dict(id="THIRD", bracket="champ", label="3rd Place", weeks=[16, 17], a="L:SF1", b="L:SF2"),
    dict(id="FIFTH", bracket="consolation", label="5th Place", weeks=[16, 17], a="W:CON1", b="W:CON2"),
    dict(id="LOSERS", bracket="consolation", label="Losers' Game", weeks=[16], a="L:CON1", b="L:CON2"),
    dict(id="TOILET", bracket="toilet", label="Toilet Bowl", weeks=[17], a="L:LOSERS", b="Nate$uk"),
]
# Teams sitting out until a later game: shown as an "on bye" card in every earlier round.
WAITING = {"Nate$uk": "Awaiting the Losers' Game loser \U0001F6BD"}
REFRESH_SECONDS = 60
# =============================================================================

ACCENT = {"champ": "var(--gold)", "consolation": "var(--slate)", "toilet": "var(--red)"}
TITLES = {"champ": "CHAMPIONSHIP BRACKET", "consolation": "CONSOLATION BRACKET", "toilet": "TOILET BOWL"}
THEMES = {
    "dark": dict(bg="#121314", card="#1e1f22", card2="#2a2c30", line="#3a3c41", text="#f5f6f7", muted="#9a9da3",
                 green="#2fbf5b", track="#3a3c41", bar="rgba(47,191,91,.22)", pill="#2f6fe4",
                 gold="#f5b83d", slate="#8fa3bf", red="#ff5a4e", hero="linear-gradient(135deg,#0d1b2a,#121314 60%,#2a0f12)"),
    "light": dict(bg="#eef0f3", card="#ffffff", card2="#f4f5f7", line="#dcdee2", text="#1c1d20", muted="#686c73",
                  green="#1a9e47", track="#dcdee2", bar="rgba(26,158,71,.16)", pill="#1d6fe0",
                  gold="#c98a07", slate="#5b6f8c", red="#d93a2e", hero="linear-gradient(135deg,#1d3557,#25324a 60%,#6b1f25)"),
}

st.set_page_config(page_title="Til Draft Do Us Part", page_icon="💍", layout="centered")


def choose(label, options, default, key):
    """Segmented buttons on newer Streamlit, plain radio buttons on older versions."""
    if hasattr(st, "segmented_control"):
        return st.segmented_control(label, options, default=default, key=key, label_visibility="collapsed") or default
    return st.radio(label, options, index=options.index(default), key=key, horizontal=True, label_visibility="collapsed")

# ---- theme (kept in the URL so it sticks on refresh) ----
theme = st.query_params.get("theme", "dark")
theme = theme if theme in THEMES else "dark"
T = THEMES[theme]
css_vars = ";".join(f"--{k}:{v}" for k, v in T.items())

st.markdown(
    f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Roboto+Condensed:wght@400;700;800;900&family=Roboto:wght@400;500;700&display=swap');
:root {{{css_vars}}}
.stApp {{background:var(--bg); color:var(--text);}}
.stApp {{font-family:Roboto, -apple-system, 'Segoe UI', sans-serif;}}
.stMarkdown, .stMarkdown p, [data-testid="stExpander"] summary p, .stApp label p {{font-family:Roboto, -apple-system, 'Segoe UI', sans-serif;}}
.block-container {{padding-top:2.2rem; max-width:760px;}}
header[data-testid="stHeader"] {{background:transparent;}}
[data-testid="stCaptionContainer"], .stCaption {{color:var(--muted) !important;}}
[data-testid="stExpander"] details {{background:var(--card); border:1px solid var(--line); border-radius:10px;}}
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary p {{color:var(--text) !important;}}
[data-testid="stExpander"] svg {{fill:var(--muted); color:var(--muted);}}
[data-testid="stWidgetLabel"] p {{color:var(--muted) !important;}}
button[data-variant="segmented_control"] {{background:var(--card) !important; color:var(--text) !important; border-color:var(--line) !important;}}
button[data-variant="segmented_control"] p {{color:var(--text) !important;}}
button[data-variant="segmented_control"][aria-checked="true"] {{background:var(--green) !important; border-color:var(--green) !important;}}
button[data-variant="segmented_control"][aria-checked="true"] p {{color:#fff !important; font-weight:700;}}
[data-testid="stCheckbox"] label > div:first-of-type {{background:var(--track) !important;}}
[data-testid="stCheckbox"] label:has(input:checked) > div:first-of-type {{background:var(--green) !important;}}
[data-testid="stAlertContainer"] {{background:var(--card2) !important;}}
[data-testid="stAlertContainer"] p {{color:var(--text) !important;}}
[data-testid="stToggle"] p {{color:var(--text) !important;}}

.hero {{background:var(--hero); border-radius:16px; padding:1.3rem 1rem 1.1rem; text-align:center; margin-bottom:.9rem;
        box-shadow:0 6px 24px rgba(0,0,0,.25);}}
.hero .rings {{font-size:1.6rem; line-height:1;}}
.hero .ttl {{font-family:'Roboto Condensed',sans-serif; font-weight:900; font-size:clamp(1.45rem, 6.6vw, 2.4rem); letter-spacing:.03em; color:#fff; white-space:nowrap;
            line-height:1.05; margin:.35rem 0 .3rem;}}
.hero .vow {{color:#d8dde6; font-size:.86rem; font-style:italic;}}
.hero .yr {{color:#f5b83d; font-family:'Roboto Condensed',sans-serif; font-weight:800; letter-spacing:.18em; font-size:.78rem; margin-top:.55rem;}}

.sec {{font-family:'Roboto Condensed',sans-serif; font-weight:800; font-size:1.02rem; margin:1.3rem 0 .45rem; letter-spacing:.05em;}}
.card {{background:var(--card); border-radius:12px; padding:.7rem .85rem .75rem; margin-bottom:.35rem; border-top:4px solid;
        box-shadow:0 1px 3px rgba(0,0,0,.12);}}
.top {{display:flex; justify-content:center; align-items:center; gap:.45rem; margin-bottom:.35rem;}}
.lbl {{color:var(--muted); font-size:.7rem; font-weight:700; text-transform:uppercase; letter-spacing:.05em;}}
.chip {{font-size:.62rem; font-weight:800; padding:.08rem .4rem; border-radius:4px; letter-spacing:.05em;}}
.chip.live {{background:rgba(255,90,78,.15); color:var(--red);}}
.chip.final {{background:var(--card2); color:var(--muted);}}
.chip.upcoming {{background:var(--card2); color:var(--muted);}}
.mh {{display:grid; grid-template-columns:1fr 1fr; gap:.6rem;}}
.side {{min-width:0;}} .side.r {{text-align:right;}}
.big {{font-family:'Roboto Condensed',sans-serif; font-size:2.35rem; font-weight:900; line-height:1; font-variant-numeric:tabular-nums;}}
.big.lead {{color:var(--text);}} .big.trail {{color:var(--muted);}}
.pj {{color:var(--muted); font-size:.78rem; margin:.1rem 0 .35rem;}}
.tn {{color:var(--text); font-weight:700; font-size:.98rem; line-height:1.15; overflow-wrap:anywhere;}}
.ow {{color:var(--muted); font-size:.78rem;}}
.wk {{color:var(--muted); font-size:.7rem; margin-top:.15rem;}}
.wprow {{display:grid; grid-template-columns:2.6rem 1fr auto 1fr 2.6rem; align-items:center; gap:.4rem; margin-top:.65rem;}}
.wprow .pct {{font-size:.8rem; font-weight:700; color:var(--text); font-variant-numeric:tabular-nums;}}
.wprow .pct.r {{text-align:right;}}
.trk {{height:7px; border-radius:4px; background:var(--track); overflow:hidden; display:flex;}}
.trk.r {{justify-content:flex-end;}}
.trk .fill {{height:100%; background:var(--green); border-radius:4px;}}
.pill {{background:var(--pill); color:#fff; font-size:.68rem; font-weight:700; padding:.2rem .55rem; border-radius:999px; white-space:nowrap;}}
.bye {{color:var(--red); font-weight:800; font-size:.85rem; margin-top:.25rem; letter-spacing:.05em;}}

.lu {{font-size:.82rem;}}
.luh {{color:var(--muted); font-size:.7rem; text-align:center; margin:.1rem 0 .35rem;}}
.lr {{display:grid; grid-template-columns:1fr 2.5rem 1fr; gap:.25rem; margin:.18rem 0;}}
.pc {{position:relative; background:var(--card2); border-radius:6px; overflow:hidden; min-height:2.35rem;
      display:flex; align-items:center; justify-content:space-between; padding:0 .45rem; gap:.4rem;}}
.pc .bar {{position:absolute; top:0; bottom:0; background:var(--bar);}}
.pc.l .bar {{left:0;}} .pc.r .bar {{right:0;}}
.pc > .t {{position:relative; min-width:0;}}
.pn {{color:var(--text); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; display:block;}}
.ps {{color:var(--muted); font-size:.68rem;}}
.pp {{position:relative; color:var(--text); font-family:'Roboto Condensed',sans-serif; font-weight:800; font-size:.95rem;
      font-variant-numeric:tabular-nums; white-space:nowrap;}}
.pc.r {{flex-direction:row-reverse;}} .pc.r .t {{text-align:right;}}
.slot {{display:flex; align-items:center; justify-content:center; color:var(--muted); font-weight:700; font-size:.68rem;}}
.empty {{background:transparent;}}
.bn {{display:grid; grid-template-columns:1fr 1fr; gap:.8rem; margin-top:.8rem;}}
.bn .h {{color:var(--muted); font-weight:800; font-size:.68rem; letter-spacing:.06em; margin-bottom:.2rem;}}
.bn .col.r .h {{text-align:right;}}
.bn .pc {{margin:.18rem 0;}}

.br {{position:relative; height:206px; margin-bottom:.4rem;}}
.bx {{position:absolute; background:var(--card); border-radius:8px; height:68px; box-sizing:border-box; padding:.3rem .5rem;
      border-left:4px solid; box-shadow:0 1px 3px rgba(0,0,0,.12);}}
.bx .bl {{color:var(--muted); font-size:.6rem; font-weight:800; letter-spacing:.05em; text-transform:uppercase;
          white-space:nowrap; overflow:hidden; text-overflow:ellipsis;}}
.bt {{display:flex; justify-content:space-between; gap:.3rem; font-size:.78rem; line-height:1.45;}}
.bt .n {{white-space:nowrap; overflow:hidden; text-overflow:ellipsis; color:var(--text);}}
.bt .s {{font-family:'Roboto Condensed',sans-serif; font-weight:800; font-variant-numeric:tabular-nums; color:var(--text);}}
.bt.win .n {{font-weight:800;}} .bt.win .s {{color:var(--green);}}
.bt.lose .n, .bt.lose .s {{color:var(--muted);}}
.bt.tbd .n {{color:var(--muted); font-style:italic;}}
.con {{position:absolute; border:2px solid var(--line); border-left:none;}}
.note {{position:absolute; color:var(--muted); font-size:.62rem; font-style:italic;}}
.tb {{background:var(--card); border-radius:10px; border:2px solid var(--red); padding:.6rem .8rem; max-width:420px; margin:0 auto;}}
.tb .bt {{font-size:.88rem;}}
.tbn {{text-align:center; color:var(--red); font-size:.75rem; font-weight:700; margin-top:.35rem;}}
</style>""",
    unsafe_allow_html=True,
)


# ---- data -------------------------------------------------------------------

def creds():
    """Public league: just LEAGUE_ID. Private league: optional [espn] secrets with cookies."""
    try:
        s = st.secrets["espn"]
        return int(s.get("league_id", LEAGUE_ID)), s.get("espn_s2"), s.get("swid")
    except Exception:
        return (LEAGUE_ID, None, None) if LEAGUE_ID else None


def now_et():
    """Current time in US Eastern (standard time), same on any server."""
    from datetime import datetime, timedelta, timezone
    return (datetime.now(timezone.utc) - timedelta(hours=5)).strftime("%I:%M:%S %p").lstrip("0")


ALL_WEEKS = sorted({w for m in BRACKET for w in m["weeks"]})


@st.cache_data(ttl=REFRESH_SECONDS, show_spinner=False)
def fetch_all():
    """(current NFL week, {week: lineups}, fetched-at time) for every bracket week ESPN has data for."""
    c = creds()
    if c is None:
        week, data = demo_data()
        return week, data, now_et()
    from espn_api.football import League

    league_id, s2, swid = c
    league = League(league_id=league_id, year=YEAR, espn_s2=s2, swid=swid)
    # ESPN caps current_week at the league's own schedule, so also use the real calendar week.
    current = max(league.current_week, nfl_week_today())
    lbw = {}
    for w in ALL_WEEKS:
        if w <= current:
            try:
                lbw[w] = lineups_from_league(league, w)
            except Exception:
                if w == current:
                    raise
    return current, lbw, now_et()


def demo_data():
    import random
    random.seed(int(time.time() // REFRESH_SECONDS))
    names = {t for m in BRACKET for t in (m["a"], m.get("b")) if t and t[:2] not in ("W:", "L:")}
    slots = ["QB", "RB", "RB", "WR", "WR", "TE", "RB/WR/TE", "D/ST", "K", "BE", "BE", "BE", "BE"]
    week = ALL_WEEKS[0]
    return week, {week: {n: {"owner": "Demo Owner", "players": [
        {"slot": s, "name": f"Player {i + 1}", "pts": round(random.uniform(0, 25), 2),
         "proj": round(random.uniform(5, 18), 1), "played": random.choice([0, .5, 1]), "starter": s != "BE"}
        for i, s in enumerate(slots)]} for n in names}}


# ---- formatting helpers -----------------------------------------------------

def esc(text):
    """Escape for HTML, and stop Streamlit treating $ as math (e.g. "Nate$uk")."""
    return html.escape(str(text)).replace("$", "&#36;")


def fmt(x):
    """23.76 -> 23.76, 7 -> 7.0 (like ESPN)."""
    if x is None:
        return "–"
    s = f"{x:.2f}".rstrip("0")
    return s + "0" if s.endswith(".") else s


def weeks_label(weeks):
    return f"Week {weeks[0]}" if len(weeks) == 1 else f"Weeks {weeks[0]}–{weeks[-1]}"


def slot_label(slot):
    return {"RB/WR/TE": "FLEX", "WR/TE": "FLEX", "RB/WR": "FLEX", "BE": "BN"}.get(slot, slot)


# ---- scoreboard view --------------------------------------------------------

def side_block(name, owner, score, proj, by_week, leading, right):
    cls = "side r" if right else "side"
    big = "big lead" if leading else "big trail"
    owner_html = f'<div class="ow">{esc(owner)}</div>' if owner else ""
    wk_html = ""
    if len(by_week) > 1:
        wk_html = '<div class="wk">' + " · ".join(f"Wk {w}: {fmt(v)}" for w, v in sorted(by_week.items())) + "</div>"
    return (f'<div class="{cls}"><div class="{big}">{fmt(score)}</div><div class="pj">Proj {fmt(proj)}</div>'
            f'<div class="tn">{esc(name)}</div>{owner_html}{wk_html}</div>')


def win_row(wp):
    if wp is None:
        return ""
    a, b = wp * 100, (1 - wp) * 100
    return (f'<div class="wprow"><span class="pct">{a:.0f}%</span>'
            f'<div class="trk"><div class="fill" style="width:{a:.1f}%"></div></div>'
            f'<span class="pill">Win Prob</span>'
            f'<div class="trk r"><div class="fill" style="width:{b:.1f}%"></div></div>'
            f'<span class="pct r">{b:.0f}%</span></div>')


def status_chip(status):
    text = {"live": "● LIVE", "final": "FINAL", "upcoming": "UPCOMING"}.get(status)
    return f'<span class="chip {status}">{text}</span>' if text else ""


def matchup_card(m):
    color = ACCENT.get(m["bracket"], "var(--line)")
    return (f'<div class="card" style="border-top-color:{color}">'
            f'<div class="top"><span class="lbl">{esc(m["label"])} · {weeks_label(m["weeks"])}</span>{status_chip(m["status"])}</div>'
            f'<div class="mh">'
            f'{side_block(m["a"], m["owner_a"], m["sa"], m["pa"], m["by_week_a"], m["leader"] != m["b"], False)}'
            f'{side_block(m["b"], m["owner_b"], m["sb"], m["pb"], m["by_week_b"], m["leader"] != m["a"], True)}'
            f'</div>{win_row(m["win_a"])}</div>')


def pending_card(m):
    color = ACCENT.get(m["bracket"], "var(--line)")
    return (f'<div class="card" style="border-top-color:{color}">'
            f'<div class="top"><span class="lbl">{esc(m["label"])} · {weeks_label(m["weeks"])}</span></div>'
            f'<div class="mh"><div class="side"><div class="tn">{esc(m["slot_a"])}</div></div>'
            f'<div class="side r"><div class="tn">{esc(m["slot_b"])}</div></div></div></div>')


def bye_card(name, owner, label):
    owner_html = f'<div class="ow">{esc(owner)}</div>' if owner else ""
    return (f'<div class="card" style="border-top-color:var(--red);text-align:center">'
            f'<div class="lbl">{esc(label)}</div><div class="tn" style="margin-top:.35rem">{esc(name)}</div>'
            f'{owner_html}<div class="bye">ON BYE</div></div>')


def player_cell(p, scale, right):
    if p is None:
        return '<div class="pc empty"></div>'
    side = "r" if right else "l"
    width = 0 if scale <= 0 else max(0.0, min(100.0, 100 * p["pts"] / scale))
    status = "Final" if p["played"] >= 1 else ("Live" if p["played"] > 0 else f"Proj {fmt(p['proj'])}")
    return (f'<div class="pc {side}"><div class="bar" style="width:{width:.1f}%"></div>'
            f'<div class="t"><span class="pn">{esc(p["name"])}</span><span class="ps">{status}</span></div>'
            f'<span class="pp">{fmt(p["pts"])}</span></div>')


def lineup_html(m):
    everyone = m["starters_a"] + m["starters_b"] + m["bench_a"] + m["bench_b"]
    scale = max([25.0] + [p["pts"] for p in everyone])
    left, right = m["starters_a"], m["starters_b"]
    out = '<div class="lu">'
    if len(m["weeks"]) > 1 and m["display_week"]:
        out += f'<div class="luh">Week {m["display_week"]} lineups</div>'
    for i in range(max(len(left), len(right))):
        pl = left[i] if i < len(left) else None
        pr = right[i] if i < len(right) else None
        out += (f'<div class="lr">{player_cell(pl, scale, False)}<div class="slot">{esc(slot_label((pl or pr)["slot"]))}</div>'
                f'{player_cell(pr, scale, True)}</div>')
    if m["bench_a"] or m["bench_b"]:
        out += '<div class="bn">'
        for players, right, name in ((m["bench_a"], False, m["a"]), (m["bench_b"], True, m["b"])):
            out += f'<div class="col{" r" if right else ""}"><div class="h">BENCH</div>'
            out += "".join(player_cell(p, scale, right) for p in players) + "</div>"
        out += "</div>"
    return out + "</div>"


def scoreboard(results, current, lbw):
    weeks_all = ALL_WEEKS
    default = current if current in weeks_all else max([w for w in weeks_all if w <= current], default=weeks_all[0])
    labels = {f"Week {w}": w for w in weeks_all}
    pick = choose("Week", list(labels), f"Week {default}", "round")
    week = labels[pick]

    playing = set()
    current_bracket = None
    for m in BRACKET:
        if week not in m["weeks"]:
            continue
        r = results[m["id"]]
        playing.update(n for n in (r["a"], r["b"]) if n)
        if r["bracket"] != current_bracket:
            st.markdown(f'<div class="sec" style="color:{ACCENT[r["bracket"]]}">{TITLES[r["bracket"]]}</div>',
                        unsafe_allow_html=True)
            current_bracket = r["bracket"]
        if r["status"] == "pending":
            st.markdown(pending_card(r), unsafe_allow_html=True)
        else:
            st.markdown(matchup_card(r), unsafe_allow_html=True)
            with st.expander("Lineups"):
                st.markdown(lineup_html(r), unsafe_allow_html=True)
        if r["missing"]:
            st.caption("⚠️ Team name not found in ESPN: " + ", ".join(r["missing"]).replace("$", "\\$"))

    waiting = [(n, why) for n, why in WAITING.items() if n not in playing
               and not any(week > w for m in BRACKET if n in (m["a"], m.get("b")) for w in m["weeks"])]
    if waiting:
        if current_bracket != "toilet":
            st.markdown(f'<div class="sec" style="color:var(--red)">{TITLES["toilet"]}</div>', unsafe_allow_html=True)
        for n, why in waiting:
            owner = ""
            for wk in [week]:
                for team, data in (lbw.get(wk) or {}).items():
                    if team == n:
                        owner = data["owner"]
            st.markdown(bye_card(n, owner, why), unsafe_allow_html=True)


# ---- bracket view -----------------------------------------------------------

def team_line(r, key):
    name, slot, score = r[key], r["slot_" + key], r["s" + key]
    if name is None:
        return f'<div class="bt tbd"><span class="n">{esc(slot)}</span><span class="s"></span></div>'
    cls = "win" if r["winner"] == name else ("lose" if r["winner"] else "")
    shown = "" if r["status"] in ("pending", "upcoming") else fmt(score)
    return f'<div class="bt {cls}"><span class="n">{esc(name)}</span><span class="s">{shown}</span></div>'


def box(r, top, left, width, color):
    chip = {"live": " · LIVE", "final": " · FINAL"}.get(r["status"], "")
    return (f'<div class="bx" style="top:{top}px;left:{left};width:{width};border-left-color:{color}">'
            f'<div class="bl">{esc(r["label"])} · {weeks_label(r["weeks"])}{chip}</div>'
            f'{team_line(r, "a")}{team_line(r, "b")}</div>')


def bracket_section(title, color, r1, r2, top_final, low_final, note, top_note=""):
    h, gap, cw = 68, 22, 14
    mid1, mid2 = h / 2, h + gap + h / 2
    final_top = (mid1 + mid2) / 2 - h / 2
    out = f'<div class="sec" style="color:{color}">{title}</div><div class="br">'
    out += box(r1, 0, "0", f"calc(50% - {cw}px)", color)
    out += box(r2, h + gap, "0", f"calc(50% - {cw}px)", color)
    out += f'<div class="con" style="top:{mid1}px;height:{mid2 - mid1}px;left:calc(50% - {cw}px);width:{cw}px"></div>'
    if top_final is not None:
        out += box(top_final, final_top, "50%", "50%", color)
        out += box(low_final, final_top + h + 34, "50%", "50%", "var(--line)")
        out += f'<div class="note" style="top:{final_top + h + 16}px;left:calc(50% + 4px)">{note}</div>'
        return out + "</div>"
    out += box(low_final, final_top, "50%", "50%", color)
    out += f'<div class="note" style="top:{final_top - 18}px;left:calc(50% + 4px)">{note}</div>'
    out += f'<div class="note" style="top:{final_top + h + 6}px;left:calc(50% + 4px)">{top_note}</div>'
    return out + "</div>"


def bracket_view(results):
    R = results
    st.markdown(bracket_section("CHAMPIONSHIP BRACKET", "var(--gold)", R["SF1"], R["SF2"], R["FINAL"], R["THIRD"],
                                "Semifinal losers ↓"), unsafe_allow_html=True)
    st.markdown(bracket_section("CONSOLATION BRACKET", "var(--slate)", R["CON1"], R["CON2"], R.get("FIFTH"), R["LOSERS"],
                                "Round 1 losers ↓ · winner takes 7th"), unsafe_allow_html=True)
    t = R["TOILET"]
    chip = {"live": " · LIVE", "final": " · FINAL"}.get(t["status"], "")
    st.markdown(
        f'<div class="sec" style="color:var(--red)">TOILET BOWL \U0001F6BD</div>'
        f'<div class="tb"><div class="bl lbl" style="text-align:center">{weeks_label(t["weeks"])}{chip}</div>'
        f'{team_line(t, "a")}{team_line(t, "b")}'
        f'<div class="tbn">Loser gets the presentation and the spanking</div></div>',
        unsafe_allow_html=True,
    )


# ---- page -------------------------------------------------------------------

st.markdown(
    '<div class="hero"><div class="rings">💍🏈💍</div><div class="ttl">TIL DRAFT DO US PART</div>'
    '<div class="vow">For better or for worse, in PPR and in standard,<br>'
    'through injuries and bye weeks, &rsquo;til the draft do us part.</div>'
    '<div class="yr">2026 PLAYOFFS</div></div>',
    unsafe_allow_html=True,
)
c1, c2 = st.columns([3, 1.3])
with c1:
    view = choose("View", ["Scoreboard", "Bracket"], "Scoreboard", "view")
with c2:
    dark = st.toggle("Dark mode", value=(theme == "dark"), key="dark")
    if dark != (theme == "dark"):
        st.query_params["theme"] = "dark" if dark else "light"
        st.rerun()
if creds() is None:
    st.info("Demo mode: set LEAGUE_ID in app.py to show real scores.")

@st.fragment(run_every=REFRESH_SECONDS)
def board():
    try:
        current, lbw, fetched = fetch_all()
    except Exception as e:
        st.error(f"Couldn't reach ESPN right now. Try again in a minute. ({type(e).__name__})")
        return
    results = evaluate_bracket(BRACKET, lbw, current)
    if view == "Bracket":
        bracket_view(results)
    else:
        scoreboard(results, current, lbw)
    st.caption(f"ESPN data as of {fetched} ET · refreshes every {REFRESH_SECONDS}s · "
               "projections and win % update live as games are played")
    if st.button("Refresh now", key="refresh"):
        fetch_all.clear()
        st.rerun(scope="fragment")


board()
