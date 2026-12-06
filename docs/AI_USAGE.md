# A Note About Using Generative AI

*DS 6021 Final Project: Chokepoints and regional oil price gaps*
*Group 10: Divya Arvapalli, John Saxman, Cole Sherwin, Enya Tran*

We used generative AI (Claude) as a building and editing partner. It helped most with data collection and data cleaning, and it built the dashboard.

This page is our disclosure for the course's Generative AI requirement. It answers the four items in the rubric:


## 1. Where we used AI

| Area | What AI did | How we kept control | Where to look |
|---|---|---|---|
| **Data collection: APIs and web URLs** | Helped write the code that downloads our sources. For IMF PortWatch, a query to its public ArcGIS service, one chokepoint and one year per request because the service returns at most 1,000 rows, retried up to 40 times because it sometimes answers "Invalid URL" to a valid request. For the map, the same style of request for each chokepoint's latitude and longitude, with timeouts and error handling. | We chose what to collect and wrote down why in the data sources page. Downloads are saved untouched to `data/raw/` and reused, so everyone works from the same raw files. | `notebooks/get_data.ipynb` Steps 2 and 3, `build_chokepoint_locations.py` |

| **Data cleaning, and its syntax** | Helped with the pandas syntax and debugging for: weekly totals, each chokepoint's 52-week "normal" and the percent above or below it, shifting traffic by one week, dropping the partial last week, the two tiny chokepoints and the negative-price day. | Data integrity issues like last week's traffic are paired with this week's gap. This is so a model uses what was already known. The −\$36.98 WTI day is dropped because storage ran out, not because of shipping (a real value in the data and scenario). Checks are in Section 5. | `notebooks/get_data.ipynb` Steps 4 to 8, `docs/DATA_DICTIONARY.md` "Cleaning" |

| **The dashboard** | Claude Code wrote all of the Chokepoint Watch app from our prompts: `app/streamlit_updated_app.py` (the current dashboard), `app/globe/index.html` (its globe), `app/model.py` and `app/price_map.py` (number formatting and the earlier flat map), plus `build_world_map.py` and `tests/test_dashboard.py`. The layout came from our own Claude Design board and Figma file and was refined over several rounds (`docs/DASHBOARD.md`). | We decided what the dashboard shows: the answer first, a quarter at a time, real-world scenarios, a globe of the chokepoints, model versus actual, and a tab for each modeling part. We also decided what it must be honest about: it shows the model's prediction next to the actual gap, including the big misses, and says how much of the fit comes from the Hormuz closure. `app/model.py` repeats the notebook's models rather than inventing new ones. Each component is documented in `docs/DASHBOARD.md`. | `app/`, `docs/DASHBOARD.md` |

| **Connecting the project back to the class** | Helped us draft the wording that ties each step to what we learned in the course: whole quarters held out together, as Lab 8 kept each person's data together; choosing a model on validation weeks and testing once; L1 and L2 logistic regression as in Lab 8; checking each linear model's assumptions; PCA and k-means; and tracking every experiment in a log. | The methods come from the course and its labs. The code runs them on our data, and every model comparison is written to `results/experiments_07.csv`; the rest is recorded in the notebook. | `notebooks/modeling.ipynb` text cells, README "How we did it" |

| **PowerPoint design** | Helped design the slides: layout, visual hierarchy, and how to fit each required slide (title with group and members, executive summary, data, exploration, modeling, demo, conclusions) into 10 slides without walls of text. | Slides with figures cite, in their footers, the notebook, data source or results file the numbers come from. Exported as a PDF. | `docs/How Major Chokepoints Impact Oil Markets.pdf` |

| **Keeping our vocabulary in sync** | Helped us use one set of terms across the notebooks, README, docs, dashboard and slides, so the same idea has the same name everywhere: "fitting, validation and test" weeks, "out-of-fold", "typical miss" (the RMSE, in dollars a barrel), "traffic vs normal", "the gap", "whole quarters". | Terms are defined once, in the README and the data dictionary, and reused. | whole repository | 

| **Sorting our data sources** | Helped organize everything we pull from into one page so the team had the same picture: who collects each source, what we take, where it is saved, how raw files become clean tables, how we checked them, and known issues. | The tables we typed in by hand (`chokepoint_info.csv`: region, passage type, EIA oil-chokepoint flag, China-route flag) are labeled as ours, and the China-route flag is called our own judgment. | `docs/DATA_SOURCES.md` |

| **Structuring the data dictionary** | Helped structure and format it: one table per file, and for each column its type (date, numeric or categorical) and meaning, plus the cleaning steps, citations and limitations. | See the check in Section 5: every column in `chokepoints_long.csv` is documented, and nothing documented is missing from the file. | `docs/DATA_DICTIONARY.md` |
| **Debugging, error handling, formatting and writing** | Helped debug and add error handling in the notebooks and scripts, tidy code formatting, tighten wording, build the README and `requirements.txt`, write the notebooks' text cells, and write this document. | The numbers these documents quote come from the notebooks and the results file. | notebooks, README, `requirements.txt`, `docs/AI_USAGE.md` |

## 2. Tools

| Tool | Used for |
|---|---|
| **Claude Code** | The dashboard code in `app/`, and help with the scripts and notebooks. Named in the header of each file it generated. |

| **Claude Design** | The dashboard layout boards: "Map + price gaps (combined)" for the earlier weekly version, then the "Analyst desk" option of "Brent–WTI Dashboard Redesign", which the current layout started from (`docs/DASHBOARD.md`). |

| **Claude (Slides)** | The slide deck, built as a Claude Slides deck and exported to PDF. |


## 3. Using AI as a tool

- **The thinking is ours.** The research question, which chokepoints to track, how to split the data, which models to try and how to compare them, and what the results mean were decided by the team. The course's methods are applied to our data, not generated for us.

- **We report results that do not flatter our model.** The best traffic model explains about a third of the weekly gap (out-of-fold R² 0.32). On the single held-out test set it only tied the baseline (RMSE \$4.90 vs \$4.91). Last week's gap alone beats every traffic model (R² 0.79). The Hormuz closure carries nearly all of the result.

- **Data engineering** Calling a web service page by page, retrying flaky requests, and building a Streamlit app are beyond the scope of the course, and they are where Claude helped most. The rubric names app building as a good use of a building partner.

- **Dashboard** `docs/DASHBOARD.md` lists every component and the data and logic behind it, and `app/model.py` has no Streamlit code so its models can be tested alone.

- **Annotation** Used to annotate data, relate back to course, and promote understanding between group members.

## 4. AI-generated code is flagged

Every file below says so in the repository. Python files have a comment in the first lines, and each notebook has a note in its first cell.

| File | AI role | Flag |
|---|---|---|
| `app/streamlit_updated_app.py` | Generated by Claude Code from our prompts | Header: "AI-generated with Claude Code (Anthropic) from the team's prompts; tested as described in docs/AI_USAGE.md" |
| `app/globe/index.html` | Generated by Claude Code from our prompts | Comment at the top of the file |
| `tests/test_dashboard.py` | Generated by Claude Code | Same header |
| `app/model.py` | Generated by Claude Code | Same header |
| `app/price_map.py` | Generated by Claude Code | Same header |
| `build_chokepoint_locations.py` | AI-assisted: error handling (timeouts, requests) | Header comment |
| `build_world_map.py` | AI-assisted | Header comment |
| `notebooks/get_data.ipynb` | AI-assisted: debugging, error handling, text cells, and the syntax of the API calls and cleaning | First cell |
| `notebooks/exploratory_analysis.ipynb` | AI-assisted: error handling, debugging, text cells | First cell |
| `notebooks/modeling.ipynb` | AI-assisted: error handling, structure, text cells | First cell |

The analysis in the notebooks (the splits, the models, the experiment log) is our work with AI assistance on syntax and structure. The dashboard is AI-generated.

## 5. How we tested the AI-generated code

**Data collection**

- The PortWatch download is complete. `data/raw/portwatch_chokepoints_daily.csv` has 80,332 rows: 28 chokepoints × 2,869 days (Jan 1, 2019 to Nov 8, 2026), with no duplicate chokepoint-day. We re-counted this on Dec 4, 2026, and it matches `docs/DATA_SOURCES.md`.
- The retry loop exists because we hit the service's spurious "Invalid URL" answers while running the code. It gives up after 40 tries and stops with an error instead of saving partial data.
- `build_chokepoint_locations.py` asserts that every chokepoint in our data has a location and that latitudes and longitudes are in valid ranges.
- Downloads happen only if the raw file is missing, so reruns give the same results.

**Cleaning**

- `get_data.ipynb` asserts that the weekly table has no blank cells and a unique week index. We re-checked the saved tables: `chokepoints_weekly.csv` (369 weeks) and `chokepoints_long.csv` (9,620 rows, 26 chokepoints × 370 weeks) have no blanks and no duplicate week-chokepoint rows.
- Re-running `get_data.ipynb` on a clean copy rebuilds both tables with the same values (recorded in `docs/DATA_SOURCES.md`).
- The judgment calls in the cleaning are named with their reasons so they can be checked: the −\$36.98 WTI day, and the two chokepoints with fewer than 10 tankers a week.
- `docs/DATA_DICTIONARY.md` was checked against the file. The set of 17 columns in `chokepoints_long.csv` matches the dictionary exactly, with 8 categorical and 7 numeric variables plus the week and a 0/1 flag.

**Modeling and the dashboard**

- `modeling.ipynb` asserts that the fitting, validation and test sets share no quarters, so no week can leak into its own test.
- `app/model.py` is written to repeat the notebook's methods. On Dec 4, 2026, with Claude's help, we re-ran it and compared its out-of-fold results with the notebook's log (`results/experiments_07.csv`):

| Model | Dashboard code (`app/model.py`), R² | Notebook log, R² |
|---|---|---|
| Baseline (average gap) | −0.008 | −0.008 |
| Random forest | 0.319 | 0.317 |
| Lasso | 0.234 | 0.234 |
| Decision tree (depth 2) | 0.323 | 0.323 |

  The random forest differs by 0.002, within what a library version can change. (The cross-check ran on scikit-learn 1.9.1.)
- The smaller random forest behind the dashboard's model card and its "if it closed" figures matches the larger one: both score out-of-fold R² 0.32 (notebook Part F).
- Tables in the dashboard that show model results read `results/experiments_07.csv` directly, so they cannot drift from the notebook. Numbers quoted in captions, the README and the slides were updated by hand, and `docs/DATA_SOURCES.md` has a refresh checklist for this.
- Bad inputs fail clearly: `load_data` stops with a message naming the missing column or chokepoint and the fix, instead of a traceback.
- On Dec 5 and 6, 2026, with Claude's help, the app was run locally and on the published link: each scenario button was clicked, quarters were stepped through, chokepoints were clicked on the globe, the tabs were opened, and the numbers shown were compared with the slides and the notebook's log.

- `tests/test_dashboard.py` (written by Claude Code, Dec 5, 2026) loads the dashboard without a browser. It opens all 29 quarters and checks each one's title and average gap against a separate calculation, opens all 26 chokepoints and every scenario, sends a click from the globe, and moves every control in the tabs. It fails on any error. Run it with `python tests/test_dashboard.py`.

**What these checks do not cover.** The automated test does not look at the page, so layout, colors and the globe's drawing were checked by running the app in a browser.

## 6. `CLAUDE.md` and Claude Skills

This repository does not contain a project-specific `CLAUDE.md` or any custom Claude Skills, and none are defined elsewhere for this project.

## 7. Prompt versioning

A log of the prompts that shaped the AI-built parts, in order. Each row is one round: what we asked, what came back, and what we kept or changed. The prompts are summarized, not quoted.

**Dashboard, version 5** (Claude Code). Versions 1 to 4 are not logged here; those design rounds are described in `docs/DASHBOARD.md`.

| Version | Date | What we asked | What came back | What we did with it | Commit |
|---|---|---|---|---|---|
| 5.0 | Dec 5 | Redesign the dashboard: the week selector matters little because the models are tested by quarter, the map is too small, and a globe you can turn would be better | A quarter picker, a globe, and a bar chart of the gap by quarter | Kept the globe and the quarters | `7185fb1` |
| 5.1 | Dec 5 | The bar chart is hard to understand; people need to get it at one glance. Keep the two line charts | The bar chart was removed and the price chart became the way to pick a quarter | Kept | `7185fb1` |
| 5.2 | Dec 5 | Apply the dark theme of the globe mock-up to the whole page, and redesign the scenarios | One dark theme; scenario buttons by quarter with a one-sentence, three-number summary | Kept | `7185fb1` |
| 5.3 | Dec 5 | Do a full test | A test that loads every quarter, chokepoint and scenario. It found that clicking the price chart had never registered | Fixed the bug and kept the test (`tests/test_dashboard.py`) | `7185fb1` |
| 5.4 | Dec 5 | Review the page for data science users and add what is missing | The headline finding, a baseline line and the closed/open miss on the model card, importance in dollars, a top-5 list, and five evidence tabs | Kept all five | `7185fb1` |
| 5.5 | Dec 6 | Search for disconnects between the slides, the docs and the dashboard | Ten mismatches, such as −94% against −92%, a usual gap of \$3.99 against \$4.06, and 35 against 36 closed weeks | Corrected the slides and the dashboard's wording | `9194e52`, `b409c1f` |

**Slides** (Claude Slides)

| Version | Date | What we asked | What came back | What we did with it |
|---|---|---|---|---|
| S1 | Nov 30 | Redesign our PowerPoint so the story is easy to follow in 10 slides | A 10-slide deck: cover, summary, data, two exploration slides, which chokepoints matter, testing, results, demo, conclusions | Kept the structure |
| S2 | Nov 30 to Dec 3 | Limit it to Brent − WTI, and show where each model number comes from | Every number traced to the notebook and the experiment log; "19 models" reworded to "7 types of model (18 settings)" | Kept |
| S3 | Dec 3 to 6 | Check the deck against the rubric | The PCA and k-means rows reworded; a suggestion to merge two slides | Kept the rewording and declined the merge. The team then edited slides 1, 3 and 9 by hand |
