# Chokepoint Watch: dashboard plan

Live at <https://mlfinalregionaloilprices-zdrrpvzystzr72agwrn44f.streamlit.app/>. An interactive Streamlit app for our research question: **do slowdowns at the world's shipping chokepoints show up in the price gaps between regional oils, and which chokepoints matter most?** It is built on the three notebooks.

Run it locally from the repo root:

```bash
pip install -r requirements.txt
streamlit run app/streamlit_updated_app.py
```

## Users and questions

| User | Question | Where it's answered |
|---|---|---|
| Classmate or grader | What did you find? | The headline, the globe, "Which chokepoints matter" tab |
| Oil trader or analyst | A chokepoint just slowed down. Should I expect the gap to move? | Scenarios, the globe, the chokepoint card |
| Skeptic | Should I trust the model? | The model card, "How do we know?" tab |
| Anyone interested in China | What happened on China's oil routes? | Route overlay on the globe, "What about China?" tab |

## Layout (desktop, version 5: `app/streamlit_updated_app.py`)

```
┌──────────────────────────────────────────────────────────────────────────┐
│ 1 THE ANSWER: "Only the Strait of Hormuz clearly moves the Brent − WTI   │
│   gap", with the gap when Hormuz was more than half closed vs other weeks │
├──────────────────────────────────────────────────────────────────────────┤
│ 2 THE QUARTER: its name, how it was used (test, validation or fitting),  │
│   previous · pick a quarter · next                                        │
├──────────────────────────────────────────────────────────────────────────┤
│ 3 SCENARIOS: world events as buttons; a strip with one sentence and      │
│   three numbers (the chokepoint's traffic, the gap, the model's estimate) │
├──────────────────────────────────────────────┬───────────────────────────┤
│ 4 THE GLOBE: drag, zoom, click a chokepoint  │ 5 ONE CHOKEPOINT: traffic, │
│   the five that matter most, as buttons      │   importance, Lasso, what  │
│                                              │   closing it would do      │
├──────────────────────────────────────────────┴───────────────────────────┤
│ 6 BRENT AND WTI PRICES with the gap under them; click to pick a quarter  │
├──────────────────────────────────────────────────────────────────────────┤
│ 7 OUR MODEL VS THE ACTUAL GAP, and vs guessing the average; four tiles   │
├──────────────────────────────────────────────────────────────────────────┤
│ 8 TABS: Which chokepoints matter? · Is the gap unusually wide? ·          │
│   Do chokepoints move together? · What about China? · How do we know?     │
└──────────────────────────────────────────────────────────────────────────┘
```

Version 5 (Dec 5) is the team's "Analyst desk" layout rebuilt around three decisions. It moves **a quarter at a time**, because the model was tested on whole quarters and a single week says little. The small flat map became **a globe** that can be turned and zoomed. And the page uses one **dark theme**. It replaced version 4 (weekly, with a what-if slider for every strait), which is in the git history.

### Why this layout

Version 1 put every control in the sidebar, four number cards above the map, and the answer inside the first tab. Version 2 follows the points that four published dashboard guides agree on: Tableau's dashboard best practices, Microsoft Power BI's dashboard design tips, Esri's "Author effective dashboards" for ArcGIS, and Nielsen Norman Group's article on dashboards and preattentive processing.

| Guidance | Sources | What we changed |
|---|---|---|
| The most important view goes top-left and is the biggest | Tableau, Power BI, ArcGIS | The map moved up and got wider |
| Few views per screen; essentials without scrolling | Tableau, Power BI, ArcGIS, NN/g | Four cards became two numbers; five tabs became four |
| Summary first, detail on demand | Power BI, ArcGIS | The answer is the title; the chokepoint panel fills in when you select one |
| Keep related things together | ArcGIS, NN/g | Filter chips sit on the map; the week controls sit under it |
| Make the message obvious; give numbers context | Tableau, Power BI, ArcGIS | The title states the finding; the gap is shown against its usual value; each chokepoint gets a plain verdict |

None of the guides says where a time slider should go or when to use tabs. Putting the week controls under the map is our application of "keep related things together".

## Components

| # | Component | Streamlit element | Data and logic |
|---|---|---|---|
| 1 | **The answer** | `st.html` | The finding as the title. Under it: the average gap in the weeks Hormuz traffic was more than half below normal against the other weeks, and the top two importances |
| 2 | **The quarter** | 2 × `st.button`, `st.popover` + `st.select_slider` | 29 quarters, Q4 2019 to Q4 2026. The label says whether the notebook's one split used the quarter to test, validate or fit (`model.quarter_parts`) |
| 3 | **Scenarios** | `st.pills`, `st.html` | Latest quarter, the peak-gap week, Hormuz closure (week ending Mar 6, 2026), calm week (Jun 2025), Red Sea attacks (Feb 2024), Kerch Strait shut (Aug 2023), Russia invades Ukraine (Mar 2022), Ever Given blocks Suez (Mar 2021), COVID oil crash (Apr 2020). Each jumps to its quarter and selects its chokepoint. The strip shows that week's traffic at the chokepoint, the gap with its level (wider than usual means above the 2019–2025 90th percentile) and the model's out-of-fold estimate; with no scenario picked it shows the quarter's averages |
| 4 | **Globe** | a component without a build step (`app/globe/index.html`, d3 on a canvas) | Land from Natural Earth 1:110m (`app/globe/land.json`, made by `build_world_map.py`). 26 chokepoints colored by the quarter's average traffic vs normal, sized by tankers per week; a ring pulses on any more than half closed. The Brent–WTI route (wider when the gap is wider), China's oil route and labels can be switched on and off. Drag turns it, the wheel zooms, a click selects a chokepoint |
| 5 | **The five that matter most** | 5 × `st.button` | Top 5 by permutation importance of the random forest (Part C), in $ a barrel |
| 6 | **One chokepoint** | `st.html`, `st.selectbox` | The quarter's traffic and tankers per week; importance; how often Lasso keeps it in 300 resamples of quarters; correlation with the gap; and what closing it would do to the model's expected gap from that quarter's traffic (`model.closing_effects`) |
| 7 | **Prices** | `st.plotly_chart` (click to pick a quarter) | Weekly Brent and WTI with the gap under them, the chosen quarter shaded |
| 8 | **Our model vs the actual gap** | `st.plotly_chart`, `st.html` tiles | A small random forest (60 trees, depth ≤ 4; the modeling notebook Part F shows it matches the big forest, R² 0.32), each week predicted without its quarter, with a band of ± its typical miss and the "guess the average" baseline. Tiles: the quarter's model − actual; R² and typical miss; the typical miss when Hormuz was closed and open; how the quarter was used |
| 9 | **Tabs** | bar charts, tables, markdown, `st.selectbox`, 2 × `st.slider` | Which chokepoints matter (Part C); is the gap unusually wide (Part B: pick a classifier and a probability threshold; accuracy, wide weeks caught, false alarms, log loss, a confusion matrix, each week's predicted chance, all 7 candidates); do chokepoints move together (Parts D and E: PCA variance explained, k-means with a slider for k, silhouette score, cluster members, and how well the cluster averages predict the gap); China's routes (the quarter's traffic on each); how we know (out-of-fold results, all 19 candidates, the last-week's-gap benchmark, method, limitations, sources, CSV download) |

## Production concerns

- **Same models as the notebook.** `app/model.py` holds Streamlit-free functions that repeat the modeling notebook's splits and models.
- **Speed.** Model fitting, the bootstrap and permutation importance are cached (`st.cache_resource`), keyed on the data files' modification times, so changing the quarter only redraws.
- **Honesty.** The gap is shown against its usual level. The summary strip shows what the model expected next to the actual gap, and marks a miss larger than its typical miss in red. The model-vs-actual chart shows the misses (in the peak week the forest expected about $11 against an actual $30.56). The tiles show the typical miss next to R², and split it into the weeks after Hormuz closed and the rest, so it is clear where the gain comes from.
- **Failure handling.** Missing or malformed data files show a clear message with the fix, not a traceback.
- **Accessibility.** Slowdowns are stated in text and numbers, not only color: labeled chokepoints show their %, the others state it on hover. The four traffic colors (red, orange, white, blue) differ in lightness as well as hue. The globe has a text label, and the chokepoint picker and the top-5 buttons do everything a click on the globe does.

## Visual design

One dark theme (`.streamlit/config.toml`, the `T` tokens in `app/streamlit_updated_app.py` and the globe's CSS use the same values):

| Token | Value | Use |
|---|---|---|
| Background / card / tile | `#060B12` / `#0B1521` / `#122030` | Page / cards / number tiles |
| Text / muted | `#E3EBF3` / `#8B9EB2` | Body / captions |
| Accent | `#F0B44C` | The gap, the chosen quarter, selected items |
| Severe slowdown / slowdown | `#FF5D55` / `#FF9A3D` | Traffic more than 50% / 15% below normal |
| Normal / busier | `#CDD8E3` / `#4EA8FF` | Within 15% of normal / more than 15% above |
| Brent / WTI | `#4EA8FF` / `#FF9A6B` | Price lines |

Headings are Barlow Condensed, text IBM Plex Sans, numbers IBM Plex Mono.
