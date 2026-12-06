# AI-generated with Claude Code (Anthropic) from the team's prompts; tested as described in docs/AI_USAGE.md
"""Chokepoint Watch, version 5: the "Analyst desk" layout (Option A of the team's Claude Design board
"Brent–WTI Dashboard Redesign"). Do shipping slowdowns show up in the Brent–WTI price gap, and which chokepoints matter?

Run from the repo root:  streamlit run app/streamlit_updated_app.py
Plan and components: docs/DASHBOARD.md. Methods: notebooks/modeling.ipynb. Data and models: app/model.py.

The dashboard moves a quarter at a time, because the model was tested on whole quarters.
Layout, top to bottom:
  header        the quarter, with previous / pick a quarter / next
  scenarios     world events as buttons (each jumps to its quarter and turns the globe to its chokepoint), and a strip
                with one sentence and three numbers: the chokepoint's traffic, the gap, and what the model expected
  globe card    a globe you can turn and zoom (app/globe), chokepoints colored by the quarter's traffic (left);
                the dark card: one chokepoint (the one that matters most, unless you pick or click another) (right)
  prices card   Brent and WTI prices with the gap under them and the quarter shaded; click to pick a quarter
  model card    our model vs the actual gap and vs guessing the average, with the miss when Hormuz is closed and open
  tabs          which chokepoints matter, the wide-gap classifier, PCA and k-means, China's routes, how we know
"""
import html
from functools import partial
from datetime import date
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
import streamlit.components.v1 as components
from plotly.subplots import make_subplots

import model as M
import price_map as PM   # money/pct formatting, traffic colors, the map projection and the world outline

ASSETS = Path(__file__).resolve().parent / 'assets'  # logo and mark exported from the team's Figma file
GLOBE = components.declare_component('chokepoint_globe', path=str(Path(__file__).resolve().parent / 'globe'))

st.set_page_config(page_title='Chokepoint Watch', page_icon=str(ASSETS / 'mark.svg'), layout='wide',
                   initial_sidebar_state='collapsed')
st.logo(str(ASSETS / 'logo.svg'), size='large', icon_image=str(ASSETS / 'mark.svg'))

# Design tokens: the dark "night watch" look of the globe redesign (keep in sync with .streamlit/config.toml and app/globe)
T = {'page': '#060B12', 'card': '#0B1521', 'line': '#1E3042', 'grid': '#16263A', 'text': '#E3EBF3', 'muted': '#8B9EB2',
     'soft': '#B8C6D4', 'brent': '#4EA8FF', 'wti': '#FF9A6B', 'gap_fill': '#16263A', 'band': '#15304D', 'tile': '#122030',
     'amber': '#F0B44C', 'dark2': '#122030', 'dark_line': '#1E3042', 'on_dark': '#8B9EB2',
     'slow': '#FF5D55', 'good': '#4FD1A5', 'gray': '#5A6D82'}
FONT = "'IBM Plex Sans', system-ui, sans-serif"
DISPLAY = "'Barlow Condensed', 'Arial Narrow', system-ui, sans-serif"   # headings, as in the globe redesign
MONO = "'IBM Plex Mono', ui-monospace, monospace"
CHART_FONT = dict(family='IBM Plex Sans, system-ui, sans-serif', color=T['text'], size=12)
NO_BAR = {'displayModeBar': False}
HOVER = dict(bgcolor=T['tile'], bordercolor=T['line'], font=dict(color=T['text']))


def show(fig: go.Figure, where=st, **kwargs):
    """Draw a chart on the card's background, without Plotly's toolbar."""
    fig.update_layout(plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)', font=CHART_FONT, hoverlabel=HOVER)
    return where.plotly_chart(fig, config=NO_BAR, **kwargs)
STALE_AFTER_DAYS = 21
GAP = 'brent_wti_gap'
HORMUZ = 'Strait of Hormuz'
# world events -> their week, newest first ('Latest' and the peak-gap week are added once the data is loaded).
# The calm week has every major oil chokepoint within 15% of normal; the others are the week each event showed in the data.
HORMUZ_EVENT = 'Hormuz closure · Mar 2026'   # the first week its traffic was more than half below normal
EVENT_DATES = {HORMUZ_EVENT: '2026-03-06', 'Calm week · Jun 2025': '2025-06-06', 'Red Sea attacks · Feb 2024': '2024-02-16',
               'Kerch Strait shut · Aug 2023': '2023-08-18', 'Russia invades Ukraine · Mar 2022': '2022-03-04',
               'Ever Given blocks Suez · Mar 2021': '2021-03-26', 'COVID oil crash · Apr 2020': '2020-04-24'}
# the chokepoint each scenario is about (Hormuz for the rest); picking a scenario turns the globe to it
FOCUS = {'Red Sea attacks · Feb 2024': 'Bab el-Mandeb Strait', 'Kerch Strait shut · Aug 2023': 'Kerch Strait',
         'Russia invades Ukraine · Mar 2022': 'Kerch Strait', 'Ever Given blocks Suez · Mar 2021': 'Suez Canal',
         'COVID oil crash · Apr 2020': 'Suez Canal'}

st.html(f"""<style>
.block-container {{ padding: 4.5rem 1.5rem 3.5rem; max-width: 1408px; }}
/* cards with a soft border, as in the design */
[class*="st-key-card"] {{ background: {T['card']}; border: 1px solid {T['line']} !important; border-radius: 16px !important;
                          padding: 24px !important; }}
/* the chokepoint card */
.st-key-card-dark [data-testid="stWidgetLabel"] p {{ color: {T['on_dark']}; }}
/* the globe component's frame has rounded corners */
[class*="st-key-globe"] iframe, iframe[title*="chokepoint_globe"] {{ border-radius: 16px; }}
[class*="st-key-card"] [data-testid="stMetricValue"] {{ font-family: {MONO}; font-weight: 500; }}
</style>""")


def day(d) -> str:
    """Nov 6, 2026 (works on every operating system)."""
    return f'{d:%b} {d.day}, {d.year}'


def pct(x: float) -> str:
    """+12%, -5% or 0% (never -0% or +0%)."""
    return '0%' if round(x) == 0 else f'{x:+.0f}%'


def short_name(name: str) -> str:
    """Strait of Hormuz -> Hormuz, Kerch Strait -> Kerch (canals and capes keep their full name)."""
    return name.replace('Strait of ', '').replace(' Strait', '')


def usd(x: float) -> str:
    """Dollar amount for markdown text (an unescaped pair of $ would render as LaTeX)."""
    return f'\\${x:,.2f}'


def esc(text) -> str:
    return html.escape(str(text))


# ---------------------------------------------------------------- data + models (cached)
def _data_version() -> tuple:
    """Changes whenever a data file is rebuilt or model.py changes, which refreshes the caches below.
    model.py is included because a running server keeps its cache across a code update: without it the app would
    reuse data loaded by the old model.py."""
    files = sorted(M.DATA_DIR.glob('chokepoint*.csv')) + [M.RESULTS_DIR / 'experiments_07.csv', Path(M.__file__)]
    return tuple((p.name, p.stat().st_mtime_ns) for p in files)


@st.cache_resource(show_spinner=False)
def load(version: tuple) -> M.Data:
    return M.load_data()


@st.cache_resource(show_spinner='Fitting the models and ranking the chokepoints (first load only; up to two minutes on the hosted app)…')
def compute(version: tuple) -> dict:
    d = load(version)
    return {'importance': M.importance_table(d.weekly, d.chokepoints),   # the dark card and tab 1 (the modeling notebook, Part C)
            'forests': M.gap_forests(d),                                  # the model card (Part F)
            'oof': M.out_of_fold(d.weekly, d.chokepoints),                # tab 5: each model on quarters it never saw (Part A)
            'wide_prob': M.wide_gap_probabilities(d.weekly, d.chokepoints),   # tab 2 (Part B)
            'pca': M.pca_summary(d.weekly, d.chokepoints),                # tab 3 (Part D)
            'clusters': M.chokepoint_clusters(d.weekly, d.chokepoints)}   # tab 3 (Part E)


try:
    version = _data_version()
    data = load(version)
except (FileNotFoundError, ValueError, KeyError) as e:
    st.error(f'**The data files could not be loaded.** {e}\n\nRe-run `notebooks/get_data.ipynb`, '
             '`notebooks/modeling.ipynb` and `python build_chokepoint_locations.py`.', icon='🚫')
    st.stop()

weekly, info, chokepoints = data.weekly, data.info, data.chokepoints
weeks = list(weekly.index)
PEAK = f'Peak gap · {weekly[GAP].idxmax():%b %Y}'
EVENTS = {'Latest': weeks[-1], PEAK: weekly[GAP].idxmax(),
          **{label: min(weeks, key=lambda w: abs(w - pd.Timestamp(when))) for label, when in EVENT_DATES.items()}}

results = compute(version)
importance, forests = results['importance'], results['forests']
f = forests['brent_wti']
oof, wide_prob, pca, clusters = results['oof'], results['wide_prob'], results['pca'], results['clusters']
closed = weekly[HORMUZ] < -50          # last week's Hormuz traffic more than half below normal (the model table's rows)
TOP = importance.index[0]                                   # the chokepoint that matters most (Part C)
clear_winner = importance['permutation_rmse'].iloc[0] > 5 * importance['permutation_rmse'].iloc[1]

# quarters: the unit the model was tested on (whole quarters held out)
quarter_of_week = pd.Series(M.quarter_of(weekly.index), index=weekly.index)
quarters = list(dict.fromkeys(quarter_of_week))
q_label = lambda q: f'{q[:4]} {q[4:]}'                     # 2026Q2 -> 2026 Q2
TANKERS_PER_WEEK = data.tankers.loc[weekly.index, chokepoints].groupby(quarter_of_week).mean()
# how the notebook's one split used each quarter: part 1 tests, part 2 validates, the other three fit
USED_FOR = {q: ['Test', 'Validation', 'Fitting', 'Fitting', 'Fitting'][i]
            for i, (_, held) in enumerate(M.quarter_parts(weekly, chokepoints)) for q in set(quarter_of_week.iloc[held])}

# ---------------------------------------------------------------- state and callbacks
if 'quarter' not in st.session_state:
    st.session_state['quarter'] = quarters[-1]
if 'chokepoint' not in st.session_state:
    st.session_state['chokepoint'] = TOP
# a click on the globe arrives as {name, id}; a new id means a new click
click = st.session_state.get('globe')
if isinstance(click, dict) and click.get('id') != st.session_state.get('globe_click_id'):
    st.session_state['globe_click_id'] = click.get('id')
    if click.get('name') in chokepoints:
        st.session_state['chokepoint'] = click['name']


def clear_events():
    st.session_state['event'] = None


def jump_to_event():
    """Move to the chosen event's quarter. Unclicking the selected event goes back to the starting view (the latest quarter)."""
    choice = st.session_state.get('event')
    st.session_state['quarter'] = quarter_of_week[EVENTS[choice]] if choice is not None else quarters[-1]
    if choice is not None:
        st.session_state['chokepoint'] = FOCUS.get(choice, HORMUZ)


def pick_chokepoint(name: str):
    """The top-5 buttons under the globe."""
    st.session_state['chokepoint'] = name


def step_quarter(step: int):
    """The previous / next quarter buttons."""
    i = quarters.index(st.session_state['quarter']) + step
    st.session_state['quarter'] = quarters[min(max(i, 0), len(quarters) - 1)]
    clear_events()


def on_price_click(key: str):
    """Clicking the price chart picks that week's quarter."""
    points = (st.session_state.get(key) or {}).get('selection', {}).get('points', [])
    if points and points[0].get('x') is not None:
        when = min(weeks, key=lambda w: abs(w - pd.Timestamp(points[0]['x'])))
        st.session_state['quarter'] = quarter_of_week[when]
        clear_events()


with st.sidebar:
    st.caption('Do shipping slowdowns show up in oil price gaps, and which chokepoints matter most?')
    st.divider()
    latest = weeks[-1].date()
    st.caption(f'**Data:** IMF PortWatch (ship traffic), FRED / EIA (daily Brent and WTI). '
               f'Latest full week ends {day(latest)}.')
    st.caption('**Methods:** the three notebooks in the project repository.')
    st.caption('Educational project for DS 6021. Not financial advice.')

quarter = st.session_state['quarter']
quarter_i = quarters.index(quarter)
q_weeks = weekly.index[quarter_of_week == quarter]
traffic_now = data.traffic.loc[q_weeks].mean()    # the quarter's average tanker traffic vs normal (%), per chokepoint
tankers_now = TANKERS_PER_WEEK.loc[quarter]       # the quarter's tankers per week, per chokepoint
chokepoint = st.session_state['chokepoint']
shut = data.traffic[HORMUZ] < -50   # Hormuz traffic that same week more than half below normal, over every week with traffic
usual = {'brent_wti': data.gap[~shut].mean()}   # the usual gap: its average in the other weeks, as on the slides
ranges = PM.normal_ranges(data)


def quarter_story() -> str:
    """One plain sentence on what the chosen quarter shows, written from the data."""
    gap, hormuz = weekly.loc[q_weeks, GAP].mean(), traffic_now[HORMUZ]
    slow = traffic_now[traffic_now < -15].sort_values()
    level = ('wider than usual' if gap > ranges['brent_wti'][1] else
             'narrower than usual' if gap < ranges['brent_wti'][0] else 'in its normal range')
    slowest = f' Slowest on average: {slow.index[0]} ({pct(slow.iloc[0])}).' if len(slow) else ''
    return (f'In {q_label(quarter)} Hormuz traffic averaged {pct(hormuz)} vs normal. The Brent–WTI gap averaged '
            f'{PM.money(gap)}, {level} (usual {PM.money(usual["brent_wti"])}). {len(slow)} of {len(chokepoints)} '
            f'chokepoints averaged more than 15% below normal.{slowest}')


def week_story(when) -> str:
    """One plain sentence on what an event's week shows, written from the data."""
    traffic_now, row = data.traffic.loc[when], weekly.loc[when]   # that week's, not the quarter's
    gap, hormuz = row[GAP], traffic_now[HORMUZ]
    slow = traffic_now[traffic_now < -15].sort_values()
    money = PM.money
    if when == EVENTS[PEAK]:
        return f'The widest Brent–WTI gap in the data: {money(gap)}, with Hormuz {abs(round(hormuz))}% below normal.'
    if when == EVENTS[HORMUZ_EVENT]:
        later = weekly.loc[when + pd.Timedelta(days=1):when + pd.Timedelta(weeks=12), GAP]
        return (f'The first week of the closure: Hormuz {abs(round(hormuz))}% below normal, while Brent–WTI was still '
                f'{money(gap)}; {(later.idxmax() - when).days // 7} weeks later it reached {money(later.max())}.')
    if when == EVENTS['Red Sea attacks · Feb 2024']:
        return (f'Ships avoided the Red Sea (Bab el-Mandeb {pct(traffic_now["Bab el-Mandeb Strait"])}) and went round Africa '
                f'(Cape {pct(traffic_now["Cape of Good Hope"])}). The Brent–WTI gap stayed near normal: {money(gap)}.')
    if when == EVENTS['Kerch Strait shut · Aug 2023']:
        return (f'Kerch Strait tanker traffic fell to zero ({pct(traffic_now["Kerch Strait"])}) during the Black Sea war. '
                f'The Brent–WTI gap barely moved: {money(gap)}.')
    if when == EVENTS['Russia invades Ukraine · Mar 2022']:
        return (f'A week after Russia invaded Ukraine (Feb 24, 2022): Kerch Strait traffic {pct(traffic_now["Kerch Strait"])} '
                f'and Brent at {money(row["brent"])}. The Brent–WTI gap rose to {money(gap)}, but Hormuz traffic was normal.')
    if when == EVENTS['Ever Given blocks Suez · Mar 2021']:
        return (f'The Ever Given blocked the Suez Canal for six days (Mar 23–29, 2021). Suez tanker traffic '
                f'{pct(traffic_now["Suez Canal"])} that week, yet the Brent–WTI gap stayed at {money(gap)}.')
    if when == EVENTS['COVID oil crash · Apr 2020']:
        return (f'Oil demand collapsed and WTI fell below zero on Apr 20, 2020. Traffic at most chokepoints was normal or above '
                f'(Suez {pct(traffic_now["Suez Canal"])}), yet the Brent–WTI gap shrank to {money(gap)}: gaps also move for '
                'reasons traffic can’t show.')
    lead = (f'Hormuz is {abs(round(hormuz))}% below normal. ' if hormuz < -50 else '')
    level = ('wider than usual' if gap > ranges['brent_wti'][1] else
             'narrower than usual' if gap < ranges['brent_wti'][0] else 'in its normal range')
    slowest = f' Slowest chokepoint: {slow.index[0]} ({pct(slow.iloc[0])}).' if len(slow) else ''
    return (f'{lead}The Brent–WTI gap is {money(gap)}, {level} (usual {money(usual["brent_wti"])}). '
            f'{len(slow)} of {len(chokepoints)} chokepoints are more than 15% below normal.{slowest}')


# ---------------------------------------------------------------- 1. header: the quarter, and how to change it
stale = (date.today() - latest).days > STALE_AFTER_DAYS
chip = (f'<span title="{"Re-run the get_data notebook to refresh the data." if stale else "The data is up to date."}" '
        f'style="font-size:12px;font-weight:600;letter-spacing:0;text-transform:none;padding:2px 8px;border-radius:999px;'
        f'background:{"#3A2A10" if stale else "#0F2E26"};color:{T["amber"] if stale else T["good"]}">'
        f'Data through {day(latest)}</span>')
headline = (f'Only the {TOP} clearly moves the Brent − WTI gap' if clear_winner else
            'No single chokepoint clearly moves the Brent − WTI gap')
st.html(f'<div style="display:flex;flex-direction:column;gap:8px;font-family:{FONT}">'
        f'<p style="margin:0;display:flex;flex-wrap:wrap;align-items:center;gap:10px;font-size:13px;font-weight:600;'
        f'letter-spacing:0.08em;text-transform:uppercase;color:{T["muted"]}">Do shipping slowdowns show up in the oil price '
        f'gap? {chip}</p>'
        f'<h1 style="margin:0;padding:0;font:600 46px/1.05 {DISPLAY};letter-spacing:0.01em;color:{T["text"]}">'
        f'{esc(headline)}</h1>'
        f'<p style="margin:0;max-width:980px;font-size:15px;line-height:22px;color:{T["soft"]}">The gap averaged '
        f'<b style="color:{T["amber"]}">{PM.money(data.gap[shut].mean())}</b> in the {int(shut.sum())} weeks when '
        f'{esc(short_name(HORMUZ))} traffic was more than half below normal ({PM.pct(data.traffic.loc[shut, HORMUZ].mean())} on average), against '
        f'{PM.money(data.gap[~shut].mean())} '
        f'in the other {int((~shut).sum())}. Shuffling {esc(short_name(TOP))} traffic costs the model '
        f'{PM.money(importance["permutation_rmse"].iloc[0])} a barrel; no other chokepoint costs more than '
        f'{PM.money(importance["permutation_rmse"].iloc[1])}.</p></div>')
with st.container(horizontal=True, vertical_alignment='bottom', gap='medium', key='header'):
    st.html(f'<div style="display:flex;flex-direction:column;gap:2px;font-family:{FONT}">'
            f'<p style="margin:0;font:500 11px {MONO};letter-spacing:0.1em;text-transform:uppercase;color:{T["muted"]}">'
            f'Showing quarter · used for {USED_FOR[quarter].lower()}</p>'
            f'<h2 style="margin:0;padding:0;font:600 38px/1 {DISPLAY};letter-spacing:0.02em;color:{T["amber"]}">'
            f'{q_label(quarter)}</h2></div>')
    with st.container(horizontal=True, width='content', gap='small', vertical_alignment='center', key='quarter-nav'):
        st.button('Previous quarter', icon=':material/chevron_left:', key='prev-quarter', on_click=step_quarter, args=(-1,),
                  disabled=quarter_i == 0, help='Previous quarter')
        start = q_weeks[0] - pd.Timedelta(days=4)   # weeks end on Friday; prices are for Monday to Friday
        with st.popover(f'{start:%b} {start.day} – {day(q_weeks[-1])} · {len(q_weeks)} weeks', help='Pick any quarter'):
            st.select_slider('Quarter', options=quarters, key='quarter', format_func=q_label, on_change=clear_events)
            st.caption('Or click the price chart, or use the world-event buttons.')
        st.button('Next quarter', icon=':material/chevron_right:', icon_position='right', key='next-quarter',
                  on_click=step_quarter, args=(1,), disabled=quarter_i == len(quarters) - 1, help='Next quarter')


def scenario_label(key: str) -> str:
    """Red Sea attacks · Feb 2024 -> Red Sea attacks · 2024 Q1 (the dashboard moves by quarter)."""
    return 'Latest quarter' if key == 'Latest' else f'{key.split(" · ")[0]} · {q_label(quarter_of_week[EVENTS[key]])}'


def summary_strip() -> str:
    """One sentence and three numbers: a scenario's week when one is picked, otherwise the chosen quarter."""
    event = st.session_state.get('event')
    if event not in (None, 'Latest'):
        when, focus, scope = EVENTS[event], FOCUS.get(event, HORMUZ), 'that week'
        eyebrow, title, text = f'Scenario · week ending {day(when)}', event.split(' · ')[0], week_story(when)
        tv, gap, model = data.traffic.loc[when, focus], weekly.loc[when, GAP], f['oof'][when]
    else:
        focus, scope = HORMUZ, 'quarter average'
        eyebrow, title, text = f'Quarter summary · {len(q_weeks)} weeks', 'What this quarter shows', quarter_story()
        tv, gap, model = traffic_now[focus], weekly.loc[q_weeks, GAP].mean(), f['oof'][q_weeks].mean()
    lo, hi = ranges['brent_wti']
    level, level_color = (('wider than usual', T['amber']) if gap > hi else
                          ('narrower than usual', T['brent']) if gap < lo else ('in its normal range', T['muted']))
    status = M.status_of(tv)
    status_color = {'Normal': T['good'], 'Busier': T['brent'], 'Slowdown': T['amber'], 'Severe slowdown': T['slow']}[status]
    miss = abs(model - gap)
    fact = lambda label, value, note, color: (
        f'<div style="padding:12px 14px;border-radius:10px;background:{T["tile"]};min-width:0">'
        f'<p style="margin:0;font-size:12px;color:{T["muted"]}">{label}</p>'
        f'<p style="margin:4px 0 0;font:500 24px {MONO};color:{T["text"]}">{value}</p>'
        f'<p style="margin:4px 0 0;font-size:12px;font-weight:600;color:{color}">{note}</p></div>')
    return (
        f'<div style="display:flex;flex-wrap:wrap;gap:16px 24px;align-items:center;padding:18px 20px;border-radius:16px;'
        f'background:{T["card"]};border:1px solid {T["line"]};font-family:{FONT}">'
        f'<div style="flex:1 1 360px;min-width:0"><p style="margin:0;font:500 11px {MONO};letter-spacing:0.1em;'
        f'text-transform:uppercase;color:{T["muted"]}">{esc(eyebrow)}</p>'
        f'<p style="margin:4px 0 6px;font:600 26px/1.1 {DISPLAY};color:{T["text"]}">{esc(title)}</p>'
        f'<p style="margin:0;font-size:14.5px;line-height:21px;color:{T["soft"]}">{esc(text)}</p></div>'
        f'<div style="flex:1 1 420px;display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px">'
        + fact(f'{esc(short_name(focus))} traffic, {scope}', PM.pct(tv), status, status_color)
        + fact(f'Brent − WTI gap, {scope}', PM.money(gap), level, level_color)
        + fact('Model expected', PM.money(model), f'missed by {PM.money(miss)}',
               T['muted'] if miss <= f['rmse'] else T['slow'])
        + '</div></div>')


st.pills('Scenarios: what happened to the gap when a chokepoint was disrupted?', list(EVENTS), key='event',
         format_func=scenario_label, on_change=jump_to_event)
st.html(summary_strip())


# ---------------------------------------------------------------- 2. globe (left) and one chokepoint (right); 3. quarters + prices
def shade_quarter(fig: go.Figure, **where):
    """Shade the chosen quarter (its first Monday to its last Friday)."""
    fig.add_vrect(x0=q_weeks[0] - pd.Timedelta(days=4), x1=q_weeks[-1], fillcolor=T['amber'], opacity=0.22,
                  line_width=0, layer='below', **where)


def price_figure() -> go.Figure:
    """Brent and WTI each week, with the gap between them in a strip underneath."""
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.07, row_heights=[0.74, 0.26])
    for col, name, color in [('brent', 'Brent', T['brent']), ('wti', 'WTI', T['wti'])]:
        fig.add_scatter(x=weekly.index, y=weekly[col], name=name, line=dict(color=color, width=2),
                        hovertemplate='$%{y:.2f}', row=1, col=1)
    fig.add_scatter(x=weekly.index, y=weekly[GAP], name='Gap (Brent − WTI)', fill='tozeroy', fillcolor=T['gap_fill'],
                    line=dict(color=T['soft'], width=1.6), hovertemplate='$%{y:.2f}', row=2, col=1)
    # see-through markers: a click only reports points, and a line alone has none (the markers must be drawn, so not opacity 0)
    fig.update_traces(mode='lines+markers', marker=dict(size=8, color='rgba(0,0,0,0)'),
                      selected=dict(marker=dict(opacity=1)), unselected=dict(marker=dict(opacity=1)))
    shade_quarter(fig, row='all', col=1)
    fig.add_annotation(x=q_weeks[len(q_weeks) // 2], y=1.0, xref='x', yref='paper', yanchor='bottom', showarrow=False,
                       borderpad=3, text=q_label(quarter), bgcolor=T['amber'], font=dict(color=T['page'], size=11))
    last_b, last_w = weekly['brent'].iloc[-1], weekly['wti'].iloc[-1]
    for name, value, color, shift in [('Brent', last_b, T['brent'], 7), ('WTI', last_w, T['wti'], -7)]:
        fig.add_annotation(x=1.0, xref='paper', xanchor='left', y=value, yref='y', yshift=shift, showarrow=False,
                           text=f'<b>{name}</b>', font=dict(color=color, size=12))
    fig.add_annotation(x=0, xref='paper', xanchor='left', y=1.0, yref='y2 domain', yanchor='bottom', showarrow=False,
                       text='<b>Gap (Brent − WTI)</b>', font=dict(color=T['soft'], size=11))
    fig.update_layout(height=380, margin=dict(l=0, r=46, t=22, b=0), font=CHART_FONT, showlegend=False,
                      hovermode='x unified', hoverlabel=HOVER, dragmode=False, clickmode='event+select',
                      plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)')
    fig.update_yaxes(tickprefix='$', gridcolor=T['grid'], zeroline=False)
    fig.update_yaxes(nticks=3, row=2, col=1)
    fig.update_xaxes(showgrid=False)
    return fig


def globe_args() -> dict:
    """What the globe component draws for the chosen quarter."""
    return dict(
        quarter=q_label(quarter), selected=chokepoint,
        points=[{'name': c, 'lat': float(info.loc[c, 'lat']), 'lon': float(info.loc[c, 'lon']),
                 'traffic': round(float(traffic_now[c]), 1), 'tankers': round(float(tankers_now[c]), 1),
                 'rank': int(importance.loc[c, 'rank'])} for c in chokepoints],
        max_tankers=float(TANKERS_PER_WEEK.max().max()),
        gap=float(weekly.loc[q_weeks, GAP].mean()), brent=float(weekly.loc[q_weeks, 'brent'].mean()),
        wti=float(weekly.loc[q_weeks, 'wti'].mean()),
        hubs={k: list(v) for k, v in M.PRICE_HUBS.items()}, route=[list(p) for p in M.PRICE_ROUTES['Brent-WTI']],
        china_route=[list(p) for p in M.CHINA_ROUTE_PATH])


def tile(label: str, value: str, note: str = '', size: int = 22) -> str:
    """A light number tile, as in the design."""
    return (f'<div style="padding:12px;border-radius:10px;background:{T["tile"]};min-width:0">'
            f'<p style="margin:0;font-size:12px;color:{T["muted"]}">{label}</p>'
            f'<p style="margin:4px 0 0;font:500 {size}px {MONO};color:{T["text"]}">{value}</p>'
            + (f'<p style="margin:4px 0 0;font-size:12px;color:{T["muted"]}">{note}</p>' if note else '') + '</div>')


def chokepoint_card(name: str) -> str:
    """The dark card: one chokepoint's traffic this quarter and how much it matters for the gap (the modeling notebook, Part C)."""
    facts, imp = info.loc[name], importance.loc[name]
    rank = int(imp['rank'])
    verdict = ('matters most' if rank == 1 and clear_winner else
               'small effect' if imp['lasso_kept_pct'] >= 50 else 'little or no effect')
    tv, n_tankers = traffic_now[name], tankers_now[name]
    perm, top_perm = max(imp['permutation_rmse'], 0), importance['permutation_rmse'].iloc[0]
    effect = close_effect[name]
    what_if = ('Already more than half closed this quarter, so closing it adds little: ' if tv <= -50 else
               'If it closed, the model expects the gap to move by ')
    status = M.status_of(tv)
    status_text, status_color = {'Normal': ('Within normal range', T['good']), 'Busier': ('Busier than normal', T['brent']),
                                 'Slowdown': ('Slowdown', T['amber']), 'Severe slowdown': ('Severe slowdown', T['slow'])}[status]
    tags = [facts['region'], facts['passage_type']]
    tags += ['EIA oil chokepoint'] if facts['eia_oil_chokepoint'] == 'Yes' else []
    tags += ['On China’s oil routes'] if facts['china_oil_route'] == 'Yes' else []
    kept, corr = imp['lasso_kept_pct'], imp['corr_with_gap']
    small = f'font-size:12px;color:{T["on_dark"]}'
    dark_tile = lambda label, value, note, color: (
        f'<div style="padding:14px;border-radius:12px;background:{T["dark2"]};min-width:0">'
        f'<p style="margin:0;{small}">{label}</p><p style="margin:6px 0 0;font:500 30px {MONO};color:#FFFFFF">{value}</p>'
        f'<p style="margin:6px 0 0;font-size:12px;color:{color}">{note}</p></div>')
    return (
        f'<div style="display:flex;flex-direction:column;gap:20px;color:#FFFFFF;font-family:{FONT}">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;gap:12px">'
        f'<h2 style="margin:0;padding:0;font-size:13px;font-weight:600;letter-spacing:0.08em;text-transform:uppercase;'
        f'color:{T["on_dark"]}">Chokepoint · {verdict}</h2>'
        f'<span title="Rank by how much worse the random forest gets when this chokepoint’s traffic is shuffled" '
        f'style="font:500 13px {MONO};background:{T["amber"]};color:{T["page"]};padding:4px 10px;border-radius:999px;'
        f'white-space:nowrap">#{rank} of {len(chokepoints)}</span></div>'
        f'<div style="display:flex;flex-direction:column;gap:10px">'
        f'<p style="margin:0;font:600 34px/1.05 {DISPLAY}">{esc(name)}</p>'
        f'<div style="display:flex;flex-wrap:wrap;gap:6px">'
        + ''.join(f'<span style="font-size:12px;padding:4px 10px;border-radius:999px;border:1px solid {T["line"]};color:{T["soft"]}">'
                  f'{esc(t)}</span>' for t in tags)
        + '</div></div>'
        f'<div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px">'
        + dark_tile('Traffic vs normal', PM.pct(tv), status_text, status_color)
        + dark_tile('Tankers per week', f'{n_tankers:.0f}', f'{q_label(quarter)} average', T['on_dark'])
        + '</div>'
        f'<div style="display:flex;flex-direction:column;gap:16px;border-top:1px solid {T["dark_line"]}">'
        f'<div style="display:flex;flex-direction:column;gap:8px;padding-top:12px">'
        f'<div style="display:flex;justify-content:space-between;gap:8px;font-size:13px"><span style="color:{T["on_dark"]}">'
        f'Importance</span><span style="font-family:{MONO}">{PM.money(perm)} a barrel</span></div>'
        f'<div style="height:8px;border-radius:4px;background:{T["dark_line"]}"><div style="width:'
        f'{max(perm / top_perm * 100, 1):.0f}%;height:8px;border-radius:4px;background:{T["amber"]}"></div></div>'
        f'<p style="margin:0;{small}">How much the model’s typical miss grows when this chokepoint’s traffic is shuffled.</p>'
        f'</div>'
        f'<div style="display:flex;flex-direction:column;gap:8px">'
        f'<div style="display:flex;justify-content:space-between;gap:8px;font-size:13px"><span style="color:{T["on_dark"]}">'
        f'Kept by Lasso</span><span style="font-family:{MONO}">{kept:.0f}% of 300 resamples</span></div>'
        f'<div style="height:8px;border-radius:4px;background:{T["dark_line"]}"><div style="width:{max(kept, 1):.0f}%;height:8px;'
        f'border-radius:4px;background:{T["amber"]}"></div></div>'
        f'<p style="margin:0;{small}">Lasso drops chokepoints that don’t help predict the gap. This is how often it kept '
        f'this one when whole quarters were resampled.</p></div>'
        f'<div style="display:flex;flex-direction:column;gap:8px">'
        f'<div style="display:flex;justify-content:space-between;gap:8px;font-size:13px"><span style="color:{T["on_dark"]}">'
        f'Correlation with Brent–WTI gap</span><span style="font-family:{MONO}">{PM.r2_text(corr)}</span></div>'
        f'<div style="position:relative;height:8px;border-radius:4px;background:{T["dark_line"]}">'
        f'<div style="position:absolute;left:{50 + min(corr, 0) * 50:.1f}%;width:{abs(corr) * 50:.1f}%;height:8px;'
        f'border-radius:{"4px 0 0 4px" if corr < 0 else "0 4px 4px 0"};background:{T["brent"]}"></div>'
        f'<div style="position:absolute;left:50%;top:-4px;width:2px;height:16px;background:{T["on_dark"]}"></div></div>'
        f'<div style="display:flex;justify-content:space-between;font:400 11px {MONO};color:{T["muted"]}">'
        f'<span>−1</span><span>0</span><span>+1</span></div></div>'
        f'<p style="margin:0;padding:12px 14px;border-radius:12px;background:{T["dark2"]};font-size:13px;line-height:19px;'
        f'color:{T["soft"]}">{what_if}<b style="font-family:{MONO};color:{T["amber"]}">{PM.money(effect, True)}</b>'
        f'{" (next to nothing)" if abs(effect) < 0.5 else ""}.</p></div></div>')


def card_title(title: str, note: str) -> str:
    return (f'<div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px;align-items:baseline;'
            f'font-family:{FONT}"><h2 style="margin:0;padding:0;font-size:18px;font-weight:600;color:{T["text"]}">'
            f'{title}</h2><p style="margin:0;font-size:13px;color:{T["muted"]}">{note}</p></div>')


# what closing each chokepoint would do to the model's expected gap, starting from this quarter's (last week's) traffic
close_effect = M.closing_effects(forests, weekly.loc[q_weeks, chokepoints].mean())['brent_wti']
globe_col, dark_col = st.columns([2.6, 1], gap='medium')
with globe_col:
    GLOBE(**globe_args(), key='globe', default=None)
    st.caption('**The five that matter most for the gap** · importance in $ a barrel · click one to see it')
    with st.container(horizontal=True, gap='small', key='top5'):
        for i, name in enumerate(importance.index[:5], start=1):
            st.button(f'{i} · {short_name(name)} · {usd(importance.loc[name, "permutation_rmse"])}', key=f'top-{i}',
                      on_click=pick_chokepoint, args=(name,), type='primary' if name == chokepoint else 'secondary')

with dark_col, st.container(border=True, key='card-dark', height='stretch'):
    st.html(chokepoint_card(chokepoint))
    st.selectbox('Pick a chokepoint (or click one on the globe)', sorted(chokepoints), key='chokepoint')

# ---------------------------------------------------------------- 3. prices: click to pick a quarter
with st.container(border=True, key='card-prices'):
    st.html(card_title('Brent and WTI prices · click to pick a quarter', '$/bbl · weekly'))
    price_key = f'prices-{quarter}'   # a new chart for each quarter, so clicking always registers
    st.plotly_chart(price_figure(), key=price_key, on_select=partial(on_price_click, price_key),
                    selection_mode='points', config=NO_BAR)
    st.caption(f'Weekly average of daily spot prices (EIA, via FRED). The shaded band is {q_label(quarter)}. '
               'The dashboard moves a quarter at a time because the model was tested on whole quarters.')

# ---------------------------------------------------------------- 4. our model vs the actual gap
with st.container(border=True, key='card-model'):
    legend_line = lambda style, text: (f'<span style="display:flex;align-items:center;gap:6px"><span style="{style}"></span>'
                                       f'{text}</span>')
    st.html(f'<div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px;align-items:baseline;'
            f'font-family:{FONT}"><h2 style="margin:0;padding:0;font-size:18px;font-weight:600;color:{T["text"]}">'
            f'Our model vs the actual gap</h2><div style="display:flex;flex-wrap:wrap;gap:16px;font-size:13px;color:{T["soft"]}">'
            + legend_line(f'width:20px;height:3px;background:{T["text"]}', 'Actual gap')
            + legend_line(f'width:20px;height:0;border-top:3px dashed {T["brent"]}', 'Model')
            + legend_line(f'width:20px;height:0;border-top:2px dotted {T["gray"]}', 'Guessing the average')
            + legend_line(f'width:14px;height:10px;background:{T["band"]}', f'Model range (± its typical miss, {PM.money(f["rmse"])})')
            + '</div></div>')
    baseline = oof['Baseline (average gap)']
    fit = go.Figure()
    fit.add_scatter(x=f['oof'].index, y=f['oof'] + f['rmse'], mode='lines', line=dict(width=0), hoverinfo='skip')
    fit.add_scatter(x=f['oof'].index, y=f['oof'] - f['rmse'], mode='lines', line=dict(width=0), fill='tonexty',
                    fillcolor=T['band'], hoverinfo='skip')
    fit.add_scatter(x=baseline.index, y=baseline, name='Guessing the average', line=dict(color=T['gray'], width=1.4, dash='dot'),
                    hovertemplate='$%{y:.2f}')
    fit.add_scatter(x=f['oof'].index, y=f['oof'], name='Model', line=dict(color=T['brent'], width=2.2, dash='dash'),
                    hovertemplate='$%{y:.2f}')
    fit.add_scatter(x=f['actual'].index, y=f['actual'], name='Actual gap', line=dict(color=T['text'], width=2.2),
                    hovertemplate='$%{y:.2f}')
    shade_quarter(fit)
    fit.add_hline(y=0, line=dict(color=T['gray'], width=1))
    fit.update_layout(height=280, margin=dict(l=0, r=0, t=6, b=0), showlegend=False, hovermode='x unified',
                      yaxis=dict(tickprefix='$', gridcolor=T['grid'], zeroline=False), xaxis=dict(showgrid=False))
    show(fit)
    q_model, q_actual = f['oof'][q_weeks].mean(), f['actual'][q_weeks].mean()
    verdict = ('Traffic explains a good part of the gap.' if f['r2'] >= 0.5 else
               'Traffic explains part of the gap.' if f['r2'] >= 0.2 else 'No better than guessing the average.')
    rmse = lambda rows, pred: M.score(f['actual'][rows], pred[rows])['rmse']
    used = USED_FOR[quarter]
    st.html(f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px;font-family:{FONT}">'
            + tile(f'{q_label(quarter)} average · model − actual', PM.money(q_model - q_actual, True),
                   f'model {PM.money(q_model)} · actual {PM.money(q_actual)}', size=24)
            + tile('Fit over all quarters', f'R² {PM.r2_text(f["r2"])}',
                   f'{verdict} Typical miss {PM.money(f["rmse"])} vs {PM.money(f["baseline_rmse"])} guessing the average.',
                   size=24)
            + tile('Typical miss · Hormuz closed / open', f'{PM.money(rmse(closed, f["oof"]))} / {PM.money(rmse(~closed, f["oof"]))}',
                   f'Guessing the average: {PM.money(rmse(closed, baseline))} / {PM.money(rmse(~closed, baseline))}. Almost all '
                   f'the gain is in the {int(closed.sum())} weeks the model sees as closed (it uses the week before, so one fewer than '
                   f'the {int(shut.sum())} closed weeks).', size=24)
            + tile(f'How {q_label(quarter)} was used', f'{used} quarter',
                   {'Test': 'Held back for the one final test.', 'Validation': 'Used to choose between models.',
                    'Fitting': 'Used to fit the candidate models.'}[used]
                   + ' On this chart every quarter is predicted by a model that never saw it.', size=24)
            + '</div>')
    st.caption(f'Each point is predicted by a small random forest (60 trees, depth ≤ 4) that never saw that week’s quarter, '
               f'from last week’s traffic at all {len(chokepoints)} chokepoints · {len(f["actual"])} weeks.')

# ---------------------------------------------------------------- 5. five tabs, named as questions
tabs_card = st.container(border=True, key='card-tabs')
matter_tab, wide_tab, together_tab, china_tab, how_tab = tabs_card.tabs([
    'Which chokepoints matter?', 'Is the gap unusually wide?', 'Do chokepoints move together?', 'What about China?',
    'How do we know?'])
log = data.experiments
chart_title = lambda text: dict(text=text, font=dict(size=14))
legend_below = dict(orientation='h', yanchor='top', y=-0.14, x=0, font=dict(size=11))

with matter_tab:   # the modeling notebook, Part C
    st.markdown(f'**{importance.index[0]} is the chokepoint that matters.** Shuffling its traffic makes the random forest '
                f'{usd(importance["permutation_rmse"].iloc[0])} a barrel less accurate; the next one ({importance.index[1]}) '
                f'costs {usd(importance["permutation_rmse"].iloc[1])}.')
    a, b = st.columns(2)
    by_perm = importance.head(10)[::-1]
    fig_perm = go.Figure(go.Bar(x=by_perm['permutation_rmse'], y=by_perm.index, orientation='h', marker_color=T['amber'],
                                hovertemplate='%{y}: +$%{x:.2f} error when shuffled<extra></extra>'))
    fig_perm.update_layout(height=340, margin=dict(l=0, r=10, t=30, b=0), xaxis=dict(tickprefix='$', gridcolor=T['grid']),
                           title=chart_title('Extra error when a chokepoint’s traffic is shuffled ($ per barrel)'))
    show(fig_perm, a)
    by_kept = importance.sort_values('lasso_kept_pct', ascending=False).head(10)[::-1]
    fig_kept = go.Figure(go.Bar(x=by_kept['lasso_kept_pct'], y=by_kept.index, orientation='h', marker_color=T['brent'],
                                hovertemplate='%{y}: kept in %{x:.0f}% of resamples<extra></extra>'))
    fig_kept.update_layout(height=340, margin=dict(l=0, r=10, t=30, b=0),
                           xaxis=dict(ticksuffix='%', range=[0, 100], gridcolor=T['grid']),
                           title=chart_title('How often Lasso keeps each chokepoint (300 resamples of quarters)'))
    show(fig_kept, b)
    st.markdown('**Using only some chokepoints** (error on quarters the model never saw; lower is better)')
    st.dataframe(log[log['Part'].str.startswith('C:')][['Model', 'How many', 'Random forest RMSE', 'Lasso RMSE']]
                 .rename(columns={'Model': 'Chokepoints used', 'How many': 'Count'}).set_index('Chokepoints used'),
                 column_config={'Count': st.column_config.NumberColumn(format='%d'),
                                'Random forest RMSE': st.column_config.NumberColumn(format='$%.2f'),
                                'Lasso RMSE': st.column_config.NumberColumn(format='$%.2f')})
    st.caption('Without Hormuz, Lasso is no better than predicting the average gap every week (the last row).')

with wide_tab:   # classification (the modeling notebook, Part B)
    is_wide = weekly['gap_is_wide']
    st.markdown(f'**Can tanker traffic warn of an unusually wide gap?** A week is “wide” when the gap is above '
                f'{usd(weekly.loc[is_wide == 0, GAP].max())}, the 75th percentile of 2019–2025: {int(is_wide.sum())} of '
                f'{len(weekly)} weeks. Each week’s probability comes from a classifier that never saw that week’s quarter.')
    pick_col, slide_col = st.columns([1, 2])
    classifier = pick_col.selectbox('Classifier', [name for name in wide_prob.columns if not name.startswith('Baseline')],
                                    key='classifier', help='The notebook selected the random forest on validation log loss.')
    threshold = slide_col.slider('Flag a week as wide when its probability is above', 0.10, 0.90, 0.50, 0.05,
                                 key='wide_threshold')
    alarm = M.alarm_scores(is_wide, wide_prob[classifier], threshold)
    never = M.alarm_scores(is_wide, wide_prob['Baseline (class frequencies)'])   # the baseline never flags a week
    cols = st.columns(4)
    plain = dict(delta_color='off', delta_arrow='off', border=True)
    cols[0].metric('Accuracy', f'{alarm["accuracy"]:.0%}', f'baseline {never["accuracy"]:.0%}', **plain)
    cols[1].metric('Wide weeks caught', f'{alarm["recall"]:.0%}', f'{alarm["tp"]} of {alarm["tp"] + alarm["fn"]}', **plain)
    cols[2].metric('False alarms', f'{alarm["fp"]}', f'of {alarm["fp"] + alarm["tn"]} normal weeks', **plain)
    cols[3].metric('Log loss', f'{alarm["log_loss"]:.3f}', f'baseline {never["log_loss"]:.3f}', **plain)
    a, b = st.columns([1, 2])
    counts = [[alarm['tn'], alarm['fp']], [alarm['fn'], alarm['tp']]]
    matrix = go.Figure(go.Heatmap(z=counts, x=['Predicted normal', 'Predicted wide'], y=['Actually normal', 'Actually wide'],
                                  text=counts, texttemplate='%{text}', textfont=dict(size=18, color=T['text']), showscale=False,
                                  colorscale=[[0, T['tile']], [1, T['amber']]], zmin=0, zmax=len(weekly) * 1.6, hoverinfo='skip'))
    matrix.update_layout(height=300, margin=dict(l=0, r=10, t=30, b=0), yaxis=dict(autorange='reversed'),
                         title=chart_title('Weeks by what was predicted and what happened'))
    show(matrix, a)
    chance = go.Figure()
    chance.add_scatter(x=wide_prob.index, y=wide_prob[classifier], name='Predicted chance of a wide gap',
                       line=dict(color=T['brent'], width=1.5), hovertemplate='%{y:.0%}')
    chance.add_scatter(x=wide_prob.index[is_wide == 1], y=wide_prob.loc[is_wide == 1, classifier], mode='markers',
                       name='Weeks that were wide', marker=dict(color=T['amber'], size=5), hovertemplate='%{y:.0%}')
    chance.add_hline(y=threshold, line_dash='dash', line_color=T['text'], line_width=1)
    shade_quarter(chance)
    chance.update_layout(height=300, margin=dict(l=0, r=0, t=30, b=0), hovermode='x unified', legend=legend_below,
                         title=chart_title('Predicted chance each week; dots above the dashed line were caught'),
                         yaxis=dict(tickformat='.0%', range=[0, 1], gridcolor=T['grid']), xaxis=dict(showgrid=False))
    show(chance, b)
    st.caption(f'**A weak alarm.** Many wide weeks had nothing to do with shipping: 2022 alone had '
               f'{int(is_wide.loc["2022"].sum())}. Lowering the threshold catches more wide weeks but raises more false alarms.')
    st.markdown('**The baseline and the 6 classifiers from the modeling notebook** (chosen on validation log loss; lower is better)')
    st.dataframe(log[log['Part'] == 'B: classification (validation)']
                 [['Model', 'Validation accuracy', 'Validation macro F1', 'Validation log loss']]
                 .assign(**{'Validation accuracy': lambda t: t['Validation accuracy'] * 100})
                 .sort_values('Validation log loss').set_index('Model'),
                 column_config={'Validation accuracy': st.column_config.NumberColumn(format='%.0f%%'),
                                'Validation macro F1': st.column_config.NumberColumn(format='%.2f'),
                                'Validation log loss': st.column_config.NumberColumn(format='%.3f')})

with together_tab:   # unsupervised learning (the modeling notebook, Parts D and E)
    st.markdown('**Do chokepoints slow down together?** If they did, a few shared patterns could stand in for all '
                f'{len(chokepoints)}. They mostly don’t: each chokepoint moves on its own.')
    pca_col, kmeans_col = st.columns(2)
    with pca_col:
        st.markdown('**PCA** · shared patterns in the weekly traffic')
        m1, m2 = st.columns(2)
        m1.metric('Components for 80% of the variance', f'{pca["n_for_80"]} of {len(chokepoints)}', border=True)
        m2.metric('The first component explains', f'{pca["share"][0]:.1f}%', border=True)
        numbers = list(range(1, len(chokepoints) + 1))
        scree = go.Figure(go.Bar(x=numbers, y=pca['share'], name='Each component', marker_color=T['gray'],
                                 hovertemplate='PC%{x}: %{y:.1f}%<extra></extra>'))
        scree.add_scatter(x=numbers, y=pca['cumulative'], name='Cumulative', line=dict(color=T['amber'], width=1.8),
                          hovertemplate='First %{x}: %{y:.0f}%<extra></extra>')
        scree.add_hline(y=80, line_dash='dash', line_color=T['text'], line_width=1)
        scree.update_layout(height=300, margin=dict(l=0, r=0, t=10, b=0), legend=dict(legend_below, y=-0.22),
                            xaxis=dict(title='component'), yaxis=dict(ticksuffix='%', gridcolor=T['grid']))
        show(scree)
        leaders = pca['loadings']['PC1'].abs().nlargest(5).index
        closest = pca['corr_with_gap'].abs().idxmax()
        st.caption(f'Largest weights in the first component: {", ".join(short_name(n) for n in leaders)}. The component '
                   f'most related to the gap is {closest} (correlation {pca["corr_with_gap"][closest]:+.2f}). Because the signal '
                   'sits in one chokepoint and not in a shared pattern, regression on components does worse than Lasso.')
    with kmeans_col:
        st.markdown('**k-means** · groups of chokepoints whose traffic rises and falls together')
        k = st.slider('Number of clusters (k)', min(clusters), max(clusters), 4, key='k')
        group = clusters[k]
        m1, m2 = st.columns(2)
        m1.metric('Silhouette score', f'{group["silhouette"]:.2f}', 'near 0 means loose groups', delta_color='off',
                  delta_arrow='off', border=True)
        m2.metric('R² from the cluster averages', f'{group["r2"]:.2f}',
                  f'{M.score(weekly[GAP], oof["Lasso"])["r2"]:.2f} with Lasso on all {len(chokepoints)}', delta_color='off',
                  delta_arrow='off', border=True)
        by_k = go.Figure(go.Scatter(x=list(clusters), y=[clusters[n]['silhouette'] for n in clusters], mode='lines+markers',
                                    line=dict(color=T['gray'], width=1.8), hovertemplate='k = %{x}: %{y:.3f}<extra></extra>',
                                    marker=dict(size=[14 if n == k else 7 for n in clusters],
                                                color=[T['amber'] if n == k else T['gray'] for n in clusters])))
        by_k.update_layout(height=220, margin=dict(l=0, r=0, t=10, b=0), xaxis=dict(title='k', dtick=1),
                           yaxis=dict(title='silhouette', range=[0, 0.25], gridcolor=T['grid']))
        show(by_k)
        silhouettes = [clusters[n]['silhouette'] for n in clusters]
        st.caption(f'No k gives clean groups: the silhouette score stays between {min(silhouettes):.2f} and '
                   f'{max(silhouettes):.2f}, far from 1.')
    of, traffic = group['cluster_of'], group['traffic']
    members = pd.DataFrame({'Chokepoints': of.groupby(of).apply(lambda names: ', '.join(short_name(n) for n in names.index)),
                            'Traffic vs normal, 2024': traffic.loc['2024'].mean().map(pct),
                            'Traffic vs normal, since Mar 2026': traffic.loc['2026-03':].mean().map(pct),
                            'Correlation with the gap': traffic.corrwith(weekly[GAP]).map('{:+.2f}'.format)})
    members.index = [f'Cluster {n + 1}' for n in members.index]
    st.table(members)   # a table, not a dataframe, so the long lists of chokepoints wrap and stay readable
    st.caption(f'Hormuz sits in cluster {of[HORMUZ] + 1} with {int((of == of[HORMUZ]).sum()) - 1} other chokepoints. '
               'Averaging it with them washes out its signal, so clustering describes the traffic but does not predict the gap.')

with china_tab:
    st.markdown('**China’s oil routes.** China is the world’s largest crude importer, and much of its oil comes '
                'through Hormuz, then Malacca (or Lombok, Makassar and Sunda), then the Taiwan or Luzon straits and Bohai. '
                'Turn on “China\'s oil route” on the globe to see the path.')
    st.markdown(f'**China’s route chokepoints, {q_label(quarter)} average**')
    china_now = traffic_now[[c for c in chokepoints if info.loc[c, 'china_oil_route'] == 'Yes']].sort_values()
    bars = go.Figure(go.Bar(x=china_now.values, y=china_now.index, orientation='h',
                            marker_color=[T['slow'] if v < 0 else T['brent'] for v in china_now.values],
                            text=[pct(v) for v in china_now.values], textposition='outside', cliponaxis=False,
                            hovertemplate='%{y}: %{x:+.0f}% vs normal<extra></extra>'))
    bars.update_layout(height=280, margin=dict(l=0, r=30, t=6, b=0),
                       xaxis=dict(ticksuffix='%', gridcolor=T['grid'], title='tankers vs normal'))
    show(bars)
    closure = data.traffic.loc['2026-03-01':, china_now.index].mean()
    st.caption(f'On average since Hormuz closed (March 2026): Malacca {pct(closure["Malacca Strait"])}, Bohai '
               f'{pct(closure["Bohai Strait"])}, Luzon {pct(closure["Luzon Strait"])}, Makassar '
               f'{pct(closure["Makassar Strait"])}. China’s routes rerouted rather than stopped.')

with how_tab:   # the modeling notebook, Part A, then method and data
    scores = {name: M.score(weekly[GAP], oof[name]) for name in oof.columns}
    st.markdown('**How well do the models predict quarters they never saw?** Each week is predicted by a model trained '
                'without that week’s quarter.')
    cols = st.columns(4)
    for col, name in zip(cols, ['Baseline (average gap)', 'Random forest', 'Tree (depth 2)', 'Lasso']):
        col.metric(name, f'R² {scores[name]["r2"]:.2f}', f'RMSE ${scores[name]["rmse"]:.2f}', delta_color='off',
                   delta_arrow='off', border=True)
    st.markdown('**The baseline and all 18 settings of the 7 model types** (chosen on the validation set; lower RMSE is better)')
    st.dataframe(log[log['Part'] == 'A: regression (validation)'][['Model', 'Fitting RMSE', 'Validation RMSE', 'Validation R2']]
                 .sort_values('Validation RMSE').set_index('Model'), height=280,
                 column_config={'Fitting RMSE': st.column_config.NumberColumn(format='$%.2f'),
                                'Validation RMSE': st.column_config.NumberColumn(format='$%.2f'),
                                'Validation R2': st.column_config.NumberColumn('Validation R²', format='%.2f')})
    final_test = log[log['Part'] == 'A: regression (final test)'].set_index('Model')['Test RMSE']
    st.caption(f'The one final test set happened to hold spring 2026, when the gap swung wildly while Hormuz stayed closed. '
               f'There the selected model scored {usd(final_test.iloc[0])} vs {usd(final_test.iloc[1])} for the baseline: '
               'no gain. That is why we also report the check across all five quarter-groups above.')
    benchmark = log[log['Part'] == 'A: benchmark without traffic (5-fold)'].set_index('Model')
    if "Last week's gap (no traffic)" in benchmark.index:
        momentum = benchmark.loc["Last week's gap (no traffic)"]
        st.caption(f'**For scale:** simply using last week’s gap scores R² {momentum["Out-of-fold R2"]:.2f} (typical miss '
                   f'{usd(momentum["Out-of-fold RMSE"])}), better than any traffic model, because the gap moves slowly. Traffic '
                   'answers our question, whether slowdowns show up in the gap; it isn’t the best way to forecast it.')
    st.divider()
    st.markdown(f"""
**The data.**
- **Ship traffic:** daily tanker counts at 28 chokepoints from IMF PortWatch (satellite ship-tracking), 2019 to now. We
  use the 26 with at least 10 tankers a week.
- **Traffic vs normal:** each week's tankers compared with that chokepoint's average over the previous 52 weeks, in %.
- **Price gap:** weekly average of daily Brent minus WTI (EIA spot prices, from FRED).

**The models.** Each week's gap is predicted from **last week's** traffic at the 26 chokepoints, with a random forest,
a decision tree and Lasso. Weeks are split so that whole quarters stay together: neighboring weeks are too similar to
put on both sides of a split. Details and all experiments: `notebooks/modeling.ipynb`.

**Limitations**
- The result rests on one event (the 2026 Hormuz closure, {int(shut.sum())} weeks).
- Traffic flags a crisis but not its size: the gap also depends on U.S. exports, inventories and sanctions.
- The globe shows each quarter's own traffic; the model uses the week before. The route lines are illustrative.
- Educational project, not financial advice.

**Sources.** IMF PortWatch (portwatch.imf.org); FRED series `DCOILBRENTEU`, `DCOILWTICO`; land outlines from Natural Earth.
Column definitions: `docs/DATA_DICTIONARY.md`.
""")
    export = weekly[[GAP]].join(oof).join(data.traffic.add_suffix(' (traffic vs normal %)'))
    st.download_button('Download the weekly data and predictions (CSV)', export.to_csv().encode(),
                       file_name='chokepoints_weekly_with_predictions.csv', mime='text/csv', icon=':material/download:')
