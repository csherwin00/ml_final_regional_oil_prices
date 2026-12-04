# AI-generated with Claude Code (Anthropic) from the team's prompts; tested as described in docs/AI_USAGE.md
"""Chokepoint Watch, version 5: the "Analyst desk" layout (Option A of the team's Claude Design board
"Brent–WTI Dashboard Redesign"). Do shipping slowdowns show up in the Brent–WTI price gap, and which chokepoints matter?

Run from the repo root:  streamlit run app/streamlit_app.py
Plan and components: docs/DASHBOARD.md. Methods: notebooks/modeling.ipynb. Data and models: app/model.py.

Layout, top to bottom:
  header        Week ending <date>, with previous week / pick a week / next week, and the world-event buttons
  prices card   Brent and WTI prices with the gap under them (left); the route map and tanker totals (right)
  dark card     one chokepoint (the one that matters most, unless you pick another): traffic, tankers, Lasso, correlation
  model card    our model vs the actual gap, with the model's typical miss as a band
"""
import base64
import html
from functools import partial
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

import model as M
import price_map as PM   # money/pct formatting, traffic colors, the map projection and the world outline

ASSETS = Path(__file__).resolve().parent / 'assets'  # logo and mark exported from the team's Figma file

st.set_page_config(page_title='Chokepoint Watch', page_icon=str(ASSETS / 'mark.svg'), layout='wide',
                   initial_sidebar_state='collapsed')
st.logo(str(ASSETS / 'logo.svg'), size='large', icon_image=str(ASSETS / 'mark.svg'))

# Design tokens from Option A (keep in sync with .streamlit/config.toml)
T = {'page': '#F4F4F1', 'line': '#E2E3DE', 'grid': '#ECEDE9', 'text': '#16181D', 'muted': '#5B6170', 'soft': '#3F444F',
     'brent': '#1D4ED8', 'wti': '#C2410C', 'gap_fill': '#E7E8E3', 'band': '#DCE6FB', 'tile': '#F7F7F5', 'sea': '#EEF1F4',
     'route': '#7C8594', 'amber': '#F5B642', 'dark2': '#22252D', 'dark_line': '#2E323B', 'on_dark': '#C9CCD3',
     'slow': '#B42318', 'good': '#067647', 'gray': '#B8BDC7'}
FONT = "'IBM Plex Sans', system-ui, sans-serif"
MONO = "'IBM Plex Mono', ui-monospace, monospace"
CHART_FONT = dict(family='IBM Plex Sans, system-ui, sans-serif', color=T['text'], size=12)
NO_BAR = {'displayModeBar': False}


def show(fig: go.Figure, where=st, **kwargs):
    """Draw a chart on the card's white background, without Plotly's toolbar."""
    fig.update_layout(plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)')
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

st.html(f"""<style>
.block-container {{ padding: 4.5rem 1.5rem 3.5rem; max-width: 1408px; }}
/* white cards with a soft border, as in the design */
[class*="st-key-card"] {{ background: #FFFFFF; border: 1px solid {T['line']} !important; border-radius: 16px !important;
                          padding: 24px !important; }}
/* the dark chokepoint card */
.st-key-card-dark {{ background: {T['text']} !important; border-color: {T['text']} !important; }}
.st-key-card-dark [data-testid="stWidgetLabel"] p {{ color: {T['on_dark']}; }}
/* the route map sits on a sea-colored, rounded panel */
[class*="st-key-route_map"] {{ background: {T['sea']}; border-radius: 12px; overflow: hidden; }}
[class*="st-key-card"] [data-testid="stMetricValue"] {{ font-family: {MONO}; font-weight: 500; }}
</style>""")


def day(d) -> str:
    """Nov 6, 2026 (works on every operating system)."""
    return f'{d:%b} {d.day}, {d.year}'


def pct(x: float) -> str:
    """+12%, -5% or 0% (never -0% or +0%)."""
    return '0%' if round(x) == 0 else f'{x:+.0f}%'


def short(name: str) -> str:
    """Strait of Hormuz -> Hormuz, Malacca Strait -> Malacca (canals, capes and passages keep their full name)."""
    return name.replace('Strait of ', '').replace(' Strait', '')


def esc(text) -> str:
    return html.escape(str(text))


# ---------------------------------------------------------------- data + models (cached)
def _data_version() -> tuple:
    """Changes whenever a data file is rebuilt, which refreshes the caches below."""
    files = sorted(M.DATA_DIR.glob('chokepoint*.csv')) + [M.RESULTS_DIR / 'experiments_07.csv']
    return tuple((p.name, p.stat().st_mtime_ns) for p in files)


@st.cache_resource(show_spinner=False)
def load(version: tuple) -> M.Data:
    return M.load_data()


@st.cache_resource(show_spinner='Fitting the model and ranking the chokepoints (first load only)…')
def compute(version: tuple) -> dict:
    d = load(version)
    return {'importance': M.importance_table(d.weekly, d.chokepoints),   # the dark card (the modeling notebook, Part C)
            'forests': M.gap_forests(d)}                                  # the model card (the modeling notebook, Part F)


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
TOP = importance.index[0]                                   # the chokepoint that matters most (Part C)
clear_winner = importance['permutation_rmse'].iloc[0] > 5 * importance['permutation_rmse'].iloc[1]

# ---------------------------------------------------------------- state and callbacks
if 'week' not in st.session_state:
    st.session_state['week'] = weeks[-1]
if 'chokepoint' not in st.session_state:
    st.session_state['chokepoint'] = TOP


def nearest_week(when) -> pd.Timestamp:
    return min(weeks, key=lambda w: abs(w - pd.Timestamp(when)))


def clear_events():
    st.session_state['event'] = None


def jump_to_event():
    """Move the week to the chosen event. Unclicking the selected event goes back to the starting view (the latest week)."""
    choice = st.session_state.get('event')
    st.session_state['week'] = EVENTS[choice] if choice is not None else weeks[-1]


def step_week(step: int):
    """The previous / next week buttons."""
    i = weeks.index(st.session_state['week']) + step
    st.session_state['week'] = weeks[min(max(i, 0), len(weeks) - 1)]
    clear_events()


def on_price_click(key: str):
    """Clicking the price chart picks that week."""
    points = (st.session_state.get(key) or {}).get('selection', {}).get('points', [])
    if points and points[0].get('x') is not None:
        st.session_state['week'] = nearest_week(points[0]['x'])
        clear_events()


def on_map_click(key: str):
    """Clicking a chokepoint on the map shows it in the dark card."""
    for point in (st.session_state.get(key) or {}).get('selection', {}).get('points', []):
        name = point.get('customdata')
        name = name[0] if isinstance(name, (list, tuple)) else name
        if name in chokepoints:
            st.session_state['chokepoint'] = name
            return


with st.sidebar:
    st.caption('Do shipping slowdowns show up in oil price gaps, and which chokepoints matter most?')
    st.divider()
    latest = weeks[-1].date()
    st.caption(f'**Data:** IMF PortWatch (ship traffic), FRED / EIA (daily Brent and WTI). '
               f'Latest full week ends {day(latest)}.')
    st.caption('**Methods:** the three notebooks in the project repository.')
    st.caption('Educational project for DS 6021. Not financial advice.')

week = st.session_state['week']
week_i = weeks.index(week)
row = weekly.loc[week]
traffic_now = data.traffic.loc[week]          # this week's tanker traffic vs normal (%), per chokepoint
chokepoint = st.session_state['chokepoint']
usual, ranges = PM.usual_gaps(data), PM.normal_ranges(data)


def week_story(when) -> str:
    """One plain sentence on what the chosen week shows, written from the data."""
    gap, hormuz = weekly.loc[when, GAP], traffic_now[HORMUZ]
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


# ---------------------------------------------------------------- 1. header: the week, and how to change it
stale = (date.today() - latest).days > STALE_AFTER_DAYS
chip = (f'<span title="{"Re-run the get_data notebook to refresh the data." if stale else "The data is up to date."}" '
        f'style="font-size:12px;font-weight:600;letter-spacing:0;text-transform:none;padding:2px 8px;border-radius:999px;'
        f'background:{"#FEF0C7" if stale else "#E7F6EC"};color:{"#93370D" if stale else T["good"]}">'
        f'Data through {day(latest)}</span>')
with st.container(horizontal=True, vertical_alignment='bottom', gap='medium', key='header'):
    st.html(f'<div style="display:flex;flex-direction:column;gap:6px;font-family:{FONT}">'
            f'<p style="margin:0;display:flex;flex-wrap:wrap;align-items:center;gap:10px;font-size:13px;font-weight:600;'
            f'letter-spacing:0.08em;text-transform:uppercase;color:{T["muted"]}">Brent–WTI spread monitor {chip}</p>'
            f'<h1 style="margin:0;padding:0;font-size:36px;line-height:1.1;font-weight:700;color:{T["text"]}">'
            f'Week ending {day(week)}</h1></div>')
    with st.container(horizontal=True, width='content', gap='small', vertical_alignment='center', key='week-nav'):
        st.button('Previous week', icon=':material/chevron_left:', key='prev-week', on_click=step_week, args=(-1,),
                  disabled=week_i == 0, help='Previous week')
        start = week - pd.Timedelta(days=4)   # weeks end on Friday; prices are for Monday to Friday
        with st.popover(f'{start:%b} {start.day} – {week:%b} {week.day}, {week.year}', help='Pick any week'):
            st.select_slider('Week ending', options=weeks, key='week', format_func=day, on_change=clear_events)
            st.caption('Or click the price chart, or use the world-event buttons.')
        st.button('Next week', icon=':material/chevron_right:', icon_position='right', key='next-week', on_click=step_week,
                  args=(1,), disabled=week_i == len(weeks) - 1, help='Next week')

st.pills('Jump to a world event', list(EVENTS), key='event', on_change=jump_to_event)
st.html(f'<p style="margin:0;font-size:15px;line-height:22px;color:{T["soft"]};font-family:{FONT}">{esc(week_story(week))}</p>')


# ---------------------------------------------------------------- 2. prices + route map (left) and one chokepoint (right)
def price_figure(when) -> go.Figure:
    """Brent and WTI each week, with the gap between them in a strip underneath."""
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.07, row_heights=[0.74, 0.26])
    for col, name, color in [('brent', 'Brent', T['brent']), ('wti', 'WTI', T['wti'])]:
        fig.add_scatter(x=weekly.index, y=weekly[col], name=name, line=dict(color=color, width=2),
                        hovertemplate='$%{y:.2f}', row=1, col=1)
    fig.add_scatter(x=weekly.index, y=weekly[GAP], name='Gap (Brent − WTI)', fill='tozeroy', fillcolor=T['gap_fill'],
                    line=dict(color=T['soft'], width=1.6), hovertemplate='$%{y:.2f}', row=2, col=1)
    fig.update_traces(selected=dict(marker=dict(opacity=1)), unselected=dict(marker=dict(opacity=1)))
    fig.add_vline(x=when, line=dict(color=T['text'], width=1.2, dash='dot'), row='all', col=1)
    fig.add_annotation(x=when, y=1.0, xref='x', yref='paper', yanchor='bottom', showarrow=False, borderpad=3,
                       text=f'{when:%b} {when.day}', bgcolor=T['text'], font=dict(color='#FFFFFF', size=11))
    last_b, last_w = weekly['brent'].iloc[-1], weekly['wti'].iloc[-1]
    for name, value, color, shift in [('Brent', last_b, T['brent'], 7), ('WTI', last_w, T['wti'], -7)]:
        fig.add_annotation(x=1.0, xref='paper', xanchor='left', y=value, yref='y', yshift=shift, showarrow=False,
                           text=f'<b>{name}</b>', font=dict(color=color, size=12))
    fig.add_annotation(x=0, xref='paper', xanchor='left', y=1.0, yref='y2 domain', yanchor='bottom', showarrow=False,
                       text='<b>Gap (Brent − WTI)</b>', font=dict(color=T['soft'], size=11))
    fig.update_layout(height=380, margin=dict(l=0, r=46, t=22, b=0), font=CHART_FONT, showlegend=False,
                      hovermode='x unified', dragmode=False, clickmode='event+select',
                      plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)')
    fig.update_yaxes(tickprefix='$', gridcolor=T['grid'], zeroline=False)
    fig.update_yaxes(nticks=3, row=2, col=1)
    fig.update_xaxes(showgrid=False)
    return fig


def gx(lon):
    return PM.X(lon)


def gy(lat):
    return PM.H - PM.Y(lat)    # the map's y axis points up


LAND = 'data:image/svg+xml;base64,' + base64.b64encode(PM.LAND.read_text().replace('#EAF0F7', T['sea']).encode()).decode()


def map_figure(when, selected: str) -> go.Figure:
    """WTI and Brent at their hubs, the sea route between them, and the 26 chokepoints colored by this week's traffic."""
    fig = go.Figure()
    fig.add_layout_image(source=LAND, xref='x', yref='y', x=0, y=PM.H, sizex=PM.W, sizey=PM.H, sizing='stretch',
                         layer='below')
    lat, lon = zip(*M.PRICE_ROUTES['Brent-WTI'])
    fig.add_scatter(x=[gx(v) for v in lon], y=[gy(v) for v in lat], mode='lines', hoverinfo='skip',
                    line=dict(color=T['route'], width=2, dash='dash', shape='spline'))
    traffic, tankers, normal = data.traffic.loc[when], data.tankers.loc[when], data.normal.loc[when]
    size_base = data.normal.loc[:'2025-12-31', chokepoints].mean()
    sizes = [7 + 9 * np.sqrt(size_base[c] / size_base.max()) for c in chokepoints]
    status = [M.status_of(traffic[c]) for c in chokepoints]
    fig.add_scatter(x=[gx(info.loc[c, 'lon']) for c in chokepoints], y=[gy(info.loc[c, 'lat']) for c in chokepoints],
                    mode='markers', customdata=chokepoints,
                    marker=dict(size=sizes, color=[PM.LOOK[s][0] for s in status],
                                line=dict(color=[PM.LOOK[s][1] for s in status], width=1.5)),
                    text=[f'<b>{c}</b><br>{PM.pct(traffic[c])} vs normal ({s.lower()})<br>{tankers[c]:.0f} tankers '
                          f'(normal {normal[c]:.0f})' for c, s in zip(chokepoints, status)],
                    hovertemplate='%{text}<extra></extra>',
                    selected=dict(marker=dict(opacity=1)), unselected=dict(marker=dict(opacity=1)))
    i = chokepoints.index(selected)
    fig.add_scatter(x=[gx(info.loc[selected, 'lon'])], y=[gy(info.loc[selected, 'lat'])], mode='markers', hoverinfo='skip',
                    marker=dict(size=sizes[i] + 10, color='rgba(0,0,0,0)', line=dict(color=T['text'], width=2.5)))
    p = M.prices_for_week(data, when)
    hubs = [('WTI hub', M.PRICE_HUBS['WTI'], T['wti'], p['wti'], 'bottom right'),
            ('Brent hub', M.PRICE_HUBS['Brent'], T['brent'], p['brent'], 'bottom center')]
    fig.add_scatter(x=[gx(h[1][1]) for h in hubs], y=[gy(h[1][0]) for h in hubs], mode='markers+text',
                    text=[f'<b>{h[0]}</b>' for h in hubs], textposition=[h[4] for h in hubs],
                    textfont=dict(size=12, color=T['text']),
                    marker=dict(size=14, color=[h[2] for h in hubs], line=dict(color='#FFFFFF', width=2)),
                    customdata=[f'{h[0].split()[0]} {PM.money(h[3])} a barrel' for h in hubs],
                    hovertemplate='%{customdata}<extra></extra>')
    fig.update_xaxes(range=[gx(-104), gx(146)], visible=False, fixedrange=True)
    fig.update_yaxes(range=[gy(-38), gy(64)], visible=False, fixedrange=True, scaleanchor='x', scaleratio=1)
    fig.update_layout(height=270, margin=dict(l=0, r=0, t=0, b=0), font=CHART_FONT, showlegend=False, dragmode=False,
                      clickmode='event+select', hovermode='closest', plot_bgcolor=T['sea'], paper_bgcolor=T['sea'])
    return fig


def tile(label: str, value: str, note: str = '', size: int = 22) -> str:
    """A light number tile, as in the design."""
    return (f'<div style="padding:12px;border-radius:10px;background:{T["tile"]};min-width:0">'
            f'<p style="margin:0;font-size:12px;color:{T["muted"]}">{label}</p>'
            f'<p style="margin:4px 0 0;font:500 {size}px {MONO};color:{T["text"]}">{value}</p>'
            + (f'<p style="margin:4px 0 0;font-size:12px;color:{T["muted"]}">{note}</p>' if note else '') + '</div>')


def chokepoint_card(name: str) -> str:
    """The dark card: one chokepoint's traffic this week and how much it matters for the gap (the modeling notebook, Part C)."""
    facts, imp = info.loc[name], importance.loc[name]
    rank = int(imp['rank'])
    verdict = ('matters most' if rank == 1 and clear_winner else
               'small effect' if imp['lasso_kept_pct'] >= 50 else 'little or no effect')
    tv, n_tankers = traffic_now[name], data.tankers.loc[week, name]
    status = M.status_of(tv)
    status_text, status_color = {'Normal': ('Within normal range', '#9BE3B8'), 'Busier': ('Busier than normal', '#A9C4FF'),
                                 'Slowdown': ('Slowdown', T['amber']), 'Severe slowdown': ('Severe slowdown', '#FDA29B')}[status]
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
        f'style="font:500 13px {MONO};background:{T["amber"]};color:{T["text"]};padding:4px 10px;border-radius:999px;'
        f'white-space:nowrap">#{rank} of {len(chokepoints)}</span></div>'
        f'<div style="display:flex;flex-direction:column;gap:10px">'
        f'<p style="margin:0;font-size:28px;font-weight:700;line-height:1.15">{esc(name)}</p>'
        f'<div style="display:flex;flex-wrap:wrap;gap:6px">'
        + ''.join(f'<span style="font-size:12px;padding:4px 10px;border-radius:999px;border:1px solid #3A3E48;color:#E4E6EA">'
                  f'{esc(t)}</span>' for t in tags)
        + '</div></div>'
        f'<div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px">'
        + dark_tile('Traffic vs normal', PM.pct(tv), status_text, status_color)
        + dark_tile('Tankers this week', f'{n_tankers:.0f}', f'Week ending {week:%b} {week.day}', T['on_dark'])
        + '</div>'
        f'<div style="display:flex;flex-direction:column;gap:16px;border-top:1px solid {T["dark_line"]}">'
        f'<div style="display:flex;flex-direction:column;gap:8px;padding-top:12px">'
        f'<div style="display:flex;justify-content:space-between;gap:8px;font-size:13px"><span style="color:{T["on_dark"]}">'
        f'Kept by Lasso</span><span style="font-family:{MONO}">{kept:.0f}% of 300 resamples</span></div>'
        f'<div style="height:8px;border-radius:4px;background:{T["dark_line"]}"><div style="width:{max(kept, 1):.0f}%;height:8px;'
        f'border-radius:4px;background:{T["amber"]}"></div></div></div>'
        f'<div style="display:flex;flex-direction:column;gap:8px">'
        f'<div style="display:flex;justify-content:space-between;gap:8px;font-size:13px"><span style="color:{T["on_dark"]}">'
        f'Correlation with Brent–WTI gap</span><span style="font-family:{MONO}">{PM.r2_text(corr)}</span></div>'
        f'<div style="position:relative;height:8px;border-radius:4px;background:{T["dark_line"]}">'
        f'<div style="position:absolute;left:{50 + min(corr, 0) * 50:.1f}%;width:{abs(corr) * 50:.1f}%;height:8px;'
        f'border-radius:{"4px 0 0 4px" if corr < 0 else "0 4px 4px 0"};background:#7FA7FF"></div>'
        f'<div style="position:absolute;left:50%;top:-4px;width:2px;height:16px;background:{T["on_dark"]}"></div></div>'
        f'<div style="display:flex;justify-content:space-between;font:400 11px {MONO};color:#A9ADB6">'
        f'<span>−1</span><span>0</span><span>+1</span></div></div></div></div>')


prices_col, dark_col = st.columns([2.6, 1], gap='medium')
with prices_col, st.container(border=True, key='card-prices', height='stretch'):
    st.html(f'<div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px;align-items:baseline;'
            f'font-family:{FONT}"><h2 style="margin:0;padding:0;font-size:18px;font-weight:600;color:{T["text"]}">'
            f'Brent and WTI prices, the route between them, and tanker traffic</h2>'
            f'<p style="margin:0;font-size:13px;color:{T["muted"]}">$/bbl · weekly</p></div>')
    chart_col, map_col = st.columns([1.15, 1], gap='medium')
    with chart_col:
        price_key = f'prices-{week:%Y%m%d}'   # a new chart for each week, so clicking always registers
        st.plotly_chart(price_figure(week), key=price_key, on_select=partial(on_price_click, price_key),
                        selection_mode='points', config=NO_BAR)
        st.caption('Weekly average of daily spot prices (EIA, via FRED). Click the chart to pick a week.')
    with map_col:
        map_key = f'route_map-{short(chokepoint)}'
        st.plotly_chart(map_figure(week, chokepoint), key=map_key, on_select=partial(on_map_click, map_key),
                        selection_mode='points', config=NO_BAR)
        all_tankers, all_normal = data.tankers.loc[week].sum(), data.normal.loc[week].sum()
        st.html(f'<div style="display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;font-family:{FONT}">'
                + tile(f'Tankers, all {len(chokepoints)} chokepoints', f'{all_tankers:,.0f}')
                + tile('vs normal', PM.pct((all_tankers / all_normal - 1) * 100)) + '</div>')
        dot = lambda s: (f'<span style="display:inline-block;width:10px;height:10px;box-sizing:border-box;border-radius:50%;'
                         f'background:{PM.LOOK[s][0]};border:1.5px solid {PM.LOOK[s][1]};vertical-align:-1px;margin-right:4px">'
                         f'</span>')
        st.html(f'<div style="display:flex;flex-wrap:wrap;gap:4px 12px;font-size:12px;color:{T["muted"]};font-family:{FONT}">'
                f'<span>{dot("Severe slowdown")}below −50%</span><span>{dot("Slowdown")}−50% to −15%</span>'
                f'<span>{dot("Normal")}±15%</span><span>{dot("Busier")}above +15%</span>'
                f'<span>Dashed line: the sea route between the hubs (illustrative). Click a dot to see its details in the dark card.</span>'
                f'</div>')

with dark_col, st.container(border=True, key='card-dark', height='stretch'):
    st.html(chokepoint_card(chokepoint))
    st.selectbox('Pick a chokepoint (or click one on the map)', sorted(chokepoints), key='chokepoint')

# ---------------------------------------------------------------- 3. our model vs the actual gap
f = forests['brent_wti']
with st.container(border=True, key='card-model'):
    legend_line = lambda style, text: (f'<span style="display:flex;align-items:center;gap:6px"><span style="{style}"></span>'
                                       f'{text}</span>')
    st.html(f'<div style="display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px;align-items:baseline;'
            f'font-family:{FONT}"><h2 style="margin:0;padding:0;font-size:18px;font-weight:600;color:{T["text"]}">'
            f'Our model vs the actual gap</h2><div style="display:flex;flex-wrap:wrap;gap:16px;font-size:13px;color:{T["soft"]}">'
            + legend_line(f'width:20px;height:3px;background:{T["text"]}', 'Actual gap')
            + legend_line(f'width:20px;height:0;border-top:3px dashed {T["brent"]}', 'Model')
            + legend_line(f'width:14px;height:10px;background:{T["band"]}', f'Model range (± its typical miss, {PM.money(f["rmse"])})')
            + '</div></div>')
    fit_col, side_col = st.columns([3.2, 1], gap='medium')
    with fit_col:
        fit = go.Figure()
        fit.add_scatter(x=f['oof'].index, y=f['oof'] + f['rmse'], mode='lines', line=dict(width=0), hoverinfo='skip')
        fit.add_scatter(x=f['oof'].index, y=f['oof'] - f['rmse'], mode='lines', line=dict(width=0), fill='tonexty',
                        fillcolor=T['band'], hoverinfo='skip')
        fit.add_scatter(x=f['oof'].index, y=f['oof'], name='Model', line=dict(color=T['brent'], width=2.2, dash='dash'),
                        hovertemplate='$%{y:.2f}')
        fit.add_scatter(x=f['actual'].index, y=f['actual'], name='Actual gap', line=dict(color=T['text'], width=2.2),
                        hovertemplate='$%{y:.2f}')
        fit.add_vline(x=week, line=dict(color=T['text'], width=1.2, dash='dot'))
        fit.add_hline(y=0, line=dict(color=T['gray'], width=1))
        fit.update_layout(height=250, margin=dict(l=0, r=0, t=6, b=0), font=CHART_FONT, showlegend=False,
                          hovermode='x unified', plot_bgcolor='rgba(0,0,0,0)', paper_bgcolor='rgba(0,0,0,0)',
                          yaxis=dict(tickprefix='$', gridcolor=T['grid'], zeroline=False), xaxis=dict(showgrid=False))
        show(fit)
    with side_col:
        miss = f['oof'][week] - f['actual'][week]
        verdict = ('Traffic explains a good part of the gap.' if f['r2'] >= 0.5 else
                   'Traffic explains part of the gap.' if f['r2'] >= 0.2 else 'No better than guessing the average.')
        st.html(f'<div style="display:flex;flex-direction:column;gap:12px;font-family:{FONT}">'
                + tile('This week · model − actual', PM.money(miss, True),
                       f'model {PM.money(f["oof"][week])} · actual {PM.money(f["actual"][week])}', size=24)
                + tile('Fit over the period', f'R² {PM.r2_text(f["r2"])}',
                       f'{verdict} Typical miss {PM.money(f["rmse"])} vs {PM.money(f["baseline_rmse"])} guessing the average.',
                       size=24) + '</div>')
    st.caption(f'Each point is predicted by a small random forest (60 trees, depth ≤ 4) that never saw that week’s quarter, '
               f'from last week’s traffic at all {len(chokepoints)} chokepoints · {len(f["actual"])} weeks.')