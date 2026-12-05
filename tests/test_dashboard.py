# AI-generated with Claude Code (Anthropic) from the team's prompts; tested as described in docs/AI_USAGE.md
"""Headless test of the Chokepoint Watch dashboard (app/streamlit_updated_app.py) with Streamlit's AppTest.

Loads every quarter, chokepoint and scenario and moves every control, and fails on any error or wrong number.
Run from the repo root (about 40 seconds):  python tests/test_dashboard.py     (or: pytest tests)
"""
import sys
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / 'app'))
import model as M  # noqa: E402

SCENARIO_WEEKS = {'Hormuz closure · Mar 2026': '2026-03-06', 'Calm week · Jun 2025': '2025-06-06',
                  'Red Sea attacks · Feb 2024': '2024-02-16', 'Kerch Strait shut · Aug 2023': '2023-08-18',
                  'Russia invades Ukraine · Mar 2022': '2022-03-04', 'Ever Given blocks Suez · Mar 2021': '2021-03-26',
                  'COVID oil crash · Apr 2020': '2020-04-24'}


def page_text(at) -> str:
    return ' '.join(str(e.proto.body) for e in at.get('html')) + ' ' + ' '.join(str(e.value) for e in at.markdown)


def rerun(at, what: str):
    at.run()
    assert not at.exception, f'{what}: {[e.value for e in at.exception]}'


def test_dashboard():
    data = M.load_data()
    weekly = data.weekly
    quarter_of_week = pd.Series(M.quarter_of(weekly.index), index=weekly.index)
    quarters = list(dict.fromkeys(quarter_of_week))

    at = AppTest.from_file(str(REPO / 'app' / 'streamlit_updated_app.py'), default_timeout=900)
    rerun(at, 'first load')
    assert at.session_state['quarter'] == quarters[-1] and at.session_state['chokepoint'] == 'Strait of Hormuz'
    assert 'Only the Strait of Hormuz clearly moves' in page_text(at)

    for q in quarters:   # every quarter shows its own title and its average gap, computed here independently
        at.select_slider(key='quarter').set_value(q)
        rerun(at, q)
        gap = weekly.loc[quarter_of_week == q, 'brent_wti_gap'].mean()
        assert f'{q[:4]} {q[4:]}' in page_text(at) and f'${gap:.2f}' in page_text(at), q

    at.select_slider(key='quarter').set_value(quarters[0])
    rerun(at, 'first quarter')
    assert at.button(key='prev-quarter').disabled
    at.button(key='next-quarter').click()
    rerun(at, 'next quarter')
    assert at.session_state['quarter'] == quarters[1]

    for name in data.chokepoints:   # every chokepoint in the card
        at.selectbox(key='chokepoint').set_value(name)
        rerun(at, name)
        assert name in page_text(at)

    at.session_state['globe'] = {'name': 'Kerch Strait', 'id': 1}   # what a click on the globe sends
    rerun(at, 'globe click')
    assert at.session_state['chokepoint'] == 'Kerch Strait'
    at.session_state['globe'] = {'name': 'Not a chokepoint', 'id': 2}
    rerun(at, 'bad globe click')
    assert at.session_state['chokepoint'] == 'Kerch Strait'

    for label, when in SCENARIO_WEEKS.items():   # every scenario's strip
        week = min(weekly.index, key=lambda w: abs(w - pd.Timestamp(when)))
        at.session_state['event'], at.session_state['quarter'] = label, quarter_of_week[week]
        rerun(at, label)
        assert 'Scenario · week ending' in page_text(at) and label.split(' · ')[0] in page_text(at), label

    at.button(key='top-1').click()   # the top-5 buttons and the tabs' controls
    rerun(at, 'top-1')
    assert at.session_state['chokepoint'] == 'Strait of Hormuz'
    for name in at.selectbox(key='classifier').options:
        at.selectbox(key='classifier').set_value(name)
        rerun(at, name)
    for threshold in (0.10, 0.50, 0.90):
        at.slider(key='wide_threshold').set_value(threshold)
        rerun(at, f'threshold {threshold}')
    for k in range(2, 9):
        at.slider(key='k').set_value(k)
        rerun(at, f'k = {k}')
    assert len(at.tabs) == 5


if __name__ == '__main__':
    test_dashboard()
    print('dashboard test passed')
