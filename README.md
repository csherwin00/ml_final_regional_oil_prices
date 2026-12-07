# Do slowdowns at the world’s shipping chokepoints show up in the price gaps between regional oils, and which chokepoints matter most?

*DS 6021 Final Project: Oil Price Prediction*

**Course:** DS 6021: Introduction to Predictive Modeling  
**Due:** Sunday, December 6, 2026 (11:59 PM)  
**Presentation:** December 7, 2026  
**Team:** Group 10: Divya Arvapalli, John Saxman, Cole Sherwin, Enya Tran  
**Live dashboard:** [Chokepoint Watch](https://mlfinalregionaloilprices-zdrrpvzystzr72agwrn44f.streamlit.app/)

## The short version

**The idea.** Oil travels the world on ships called tankers. To get anywhere, tankers have to squeeze through a few narrow spots in the ocean. These are called **chokepoints**. The Strait of Hormuz and the Suez Canal are two of them. If a chokepoint is blocked, oil gets stuck on one side of it.

**What we compare.** Oil does not cost the same everywhere. **Brent** is oil from the North Sea, near Europe. **WTI** is oil from the United States. The **gap** is the Brent price minus the WTI price. Most weeks it is about \$4 a barrel.

**Our question.** When fewer tankers get through a chokepoint, does the gap change? And which chokepoint matters most?

**What we found.**

1. **One chokepoint matters: the Strait of Hormuz.** When it closed in 2026, the gap grew from about \$4 to about \$11, and it reached \$30.56 in its biggest week.
2. **The other 25 barely matter.** In 2024 ships stopped using the Red Sea and sailed around Africa instead. The gap did not move.
3. **Tanker counts show that something is wrong, not how bad it is.** While Hormuz was closed, the gap swung between about \$1 and \$21, even though almost no tankers were getting through the whole time.
4. **Last week's gap is the best guess for this week's gap.** It beats every model built on tanker counts.

**How we did it.**

1. We counted the tankers passing each chokepoint, every week since 2019.
2. We compared each week with what is normal for that chokepoint. "40% below normal" means it had 40% fewer tankers than its average over the past year.
3. We worked out the Brent minus WTI gap for the same weeks.
4. We asked many kinds of models to guess the gap from last week's tanker traffic, and we tested them only on weeks they had never seen.
5. We checked which chokepoints the models actually relied on.

### Why it matters
Oil refiners, traders, shipping companies and countries that import oil all pay this gap. Knowing which chokepoint really moves it, and which slowdowns do not, tells them what to worry about and what to ignore.

## What we have: the data

Everything is free and public. The project uses two things:

| What | Where it comes from | How often | Raw file in `data/raw/` |
|---|---|---|---|
| How many tankers pass each of 28 chokepoints | **IMF PortWatch**, which tracks ships by satellite | Every day, Jan 2019 to Nov 2026 | `portwatch_chokepoints_daily.csv` |
| The price of Brent and WTI oil | **U.S. Energy Information Administration (EIA)**, downloaded from FRED (series `DCOILBRENTEU` and `DCOILWTICO`) | Every trading day | `fred_DCOILBRENTEU.csv`, `fred_DCOILWTICO.csv` |

Two small helper tables go with them:

- **Where each chokepoint is** (latitude and longitude, from IMF PortWatch), for the dashboard's map.
- **Facts about each chokepoint**, typed in by the team: its region, its type (strait, canal, cape or passage), whether the EIA lists it as a major oil chokepoint.

### How the raw data becomes clean data

`notebooks/get_data.ipynb` does all of this:

1. **Add up the tankers by week** for each chokepoint.
2. **Compare with normal.** Normal is that chokepoint's average over the previous 52 weeks. The result is a percent: 0% is normal, −50% is half the usual tankers.
3. **Drop two tiny chokepoints** (Bering and Magellan, fewer than 10 tankers a week). That leaves **26**.
4. **Build the gap:** the week's average of daily Brent minus WTI.
5. **Drop one strange day:** April 20, 2020, when WTI was −\$36.98 because storage ran out, not because of shipping.
6. **Use last week's traffic** to explain this week's gap, so a model only uses what was already known.

### The clean tables (`data/processed/`)

| File | What one row is | Size | Use |
|---|---|---|---|
| **`chokepoints_long.csv`** (the master dataset) | One chokepoint in one week | 9,620 rows × 17 columns, Oct 2019 to Nov 2026 | Everything in one place: tankers, normal tankers, % vs normal, Brent, WTI, the gap, and 7 categorical variables (chokepoint, region, passage type, EIA oil chokepoint, traffic status, season, gap level). Used for the EDA |
| `chokepoints_weekly.csv` | One week | 369 weeks × 30 columns | The same data turned sideways for the models: the gap, a wide/normal flag, and last week's traffic at each of the 26 chokepoints |
| `chokepoint_info.csv` | One chokepoint | 28 rows | The facts the team typed in |
| `chokepoint_locations.csv` | One chokepoint | 28 rows | Latitude and longitude for the map |

Every column is explained in [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md). Where each number comes from and how we checked it is in [docs/DATA_SOURCES.md](docs/DATA_SOURCES.md).

## What we found, with the numbers

- **The Strait of Hormuz dominates.** When its tanker traffic collapsed in 2026 (−92% on average from March), the Brent–WTI gap averaged \$10.66 a barrel, vs \$4.06 before, and peaked at \$30.56.
- **Not every slowdown matters.** In 2024 tankers left the Red Sea (Bab el-Mandeb −61%, Suez −53% at worst) for the Cape of Good Hope, but the Brent–WTI gap didn't widen (\$3.94 vs \$4.10 in 2020–2023).
- **Without 2026 the links are weak.** Hormuz's correlation with the gap drops from −0.54 to −0.21, and no other chokepoint goes beyond ±0.31.
- **China's routes rerouted rather than stopped.** After Hormuz closed, Malacca and Bohai lost about 10% of their tankers, while Luzon and Makassar got busier.

`notebooks/modeling.ipynb`: weeks are split into fitting, validation and test sets that keep whole quarters together, as Lab 8 kept each person's data together. We choose models on validation, test once, then repeat with each of the 5 parts as the test set.

| Question | Answer |
|---|---|
| Do slowdowns show up in the Brent–WTI gap? | **Only the Hormuz closure.** Trees and random forests explain about a third of the gap's weekly variation (out-of-fold R² 0.32), nearly all of it from the 35 closed weeks. On 2019–2025 alone, R² is at most 0.07. The single Lab 8-style test set (which held spring 2026) showed no gain (RMSE \$4.90 vs \$4.91): traffic flags the crisis, but the gap swung from \$1 to \$21 a month during it. |
| Does traffic beat a simple forecast? | **No.** Last week's gap alone predicts this week's with out-of-fold R² 0.79 (typical miss \$1.74 vs \$3.11 for traffic), and adding traffic to it gives 0.70. The gap moves slowly. Traffic answers our question, whether slowdowns show up in the gap, but it isn't the best forecast. |
| Which chokepoints matter most? | **Hormuz, by a wide margin.** Lasso keeps it in 98% of bootstrap samples, and shuffling it costs the random forest \$1.50 of accuracy, vs at most \$0.07 for any other chokepoint. Kerch (67%) and Suez (50%) come next, with small effects. |
| Is the gap unusually wide? (classification) | A weak alarm: the random forest is 79% accurate vs 77% for the baseline, and catches 26% of wide weeks. |
| PCA / k-means | Chokepoints mostly move independently: 16 of 26 components are needed for 80% of the variance, and k-means silhouettes are about 0.05. Both describe the 2024 Suez-route drop and the 2026 rerouting toward the Philippine and Indonesian straits, but neither predicts the gap better than Lasso or trees. |

## How we did it: the methods

- **Regression:** OLS, Ridge, Lasso, PCR, decision tree, random forest, KNN (18 candidates).
- **Classification:** logistic regression (L2 and L1, as in Lab 8), classification tree, random forest, KNN.
- **Unsupervised:** PCA on the 26 chokepoints, and k-means clustering of chokepoints.
- **Assumptions:** checked before the experiment log (independence, straight line, constant error size, normal errors, VIF). The biggest issue is that neighboring weeks are alike (lag-1 autocorrelation 0.89), which is why every split keeps whole quarters together.
- **Evaluation:** fit/validation/test sets grouped by quarter and stratified by wide-gap weeks, with one final test, then a 5-fold check. Robustness checks without 2026, and with groups of chokepoints. Every model comparison (52 rows) is logged in `results/experiments_07.csv`. The bootstrap, permutation importance, PCA, k-means and 2019–2025 check are recorded in `modeling.ipynb`.

### Why our folds are not in time order

Data that comes in time order is often split by time: learn from the past, test on the future. We did not do that, for one reason: **the data has only one Hormuz closure, and it comes at the very end** (March to November 2026). A split by time would put the whole closure in the test set, so no model would see a closure while learning, and none could learn what a closure does to the gap. If the data held several closures spread over the years, we could learn from the earlier ones and test on a later one. It doesn't.

So we split by quarter instead:

- **Whole quarters stay together.** Neighboring weeks are almost the same (lag-1 autocorrelation 0.89), so learning from one week and testing on the next would leak the answer. Each three-month quarter goes entirely into one part.
- **Quarters are dealt into the five parts at random** (`StratifiedGroupKFold` with `shuffle=True`), so each part mixes years and the closure is spread across them: 13 closed weeks in the test set, 3 in validation and 19 in fitting.

This fits our question. We are not forecasting the gap from its own past. We ask whether **last week's tanker traffic** goes with this week's gap. Our chosen model, the random forest, explains about a third of the gap's movement on quarters it never saw (R² 0.32). The trade-off is that a model can learn from later quarters when it predicts earlier ones, so this shows how traffic and the gap move together, not how well a model would forecast the future. Two checks keep this honest: without 2026 (2019–2025 only), traffic explains almost nothing (R² at most 0.07); and a simple guess that uses no traffic, "this week's gap equals last week's," forecasts better (R² 0.79). That guess can't tell us anything about chokepoints, which is why it isn't our model.

## Dashboard: Chokepoint Watch (`app/streamlit_updated_app.py`)

A globe of tanker traffic at the 26 chokepoints, the Brent − WTI gap, and the model evidence. It opens with the answer and moves a quarter at a time, because the model was tested on whole quarters.

- **The answer first:** the finding as the title, with the gap when Hormuz traffic was more than half below normal against the other weeks.
- **Scenarios:** world events from the 2020 COVID oil crash to the 2026 Hormuz closure. Each jumps to its quarter, turns the globe to its chokepoint, and shows that chokepoint's traffic, the gap and what the model expected.
- **Globe:** drag to turn, scroll to zoom, click a chokepoint. Dots are colored by the quarter's traffic against normal and sized by tankers per week; the Brent–WTI route and China's main oil route can be switched on.
- **One chokepoint:** its traffic, its importance in dollars, how often Lasso keeps it, and what closing it would do to the gap.
- **Prices and the model:** Brent and WTI with the gap (click to pick a quarter), then the model's predictions on quarters it never saw against the actual gap and against guessing the average.
- **Tabs:** which chokepoints matter, whether traffic can flag an unusually wide gap (classification), whether chokepoints move together (PCA and k-means), China's routes and how we know.

Dashboard code is AI generated. See [docs/AI_USAGE.md](docs/AI_USAGE.md).

The plan and components are in [docs/DASHBOARD.md](docs/DASHBOARD.md). To deploy on Streamlit Community Cloud, point it at `app/streamlit_updated_app.py`; it installs `app/requirements.txt`. It is live at [mlfinalregionaloilprices-zdrrpvzystzr72agwrn44f.streamlit.app](https://mlfinalregionaloilprices-zdrrpvzystzr72agwrn44f.streamlit.app/).

## Repository structure

```
notebooks/
  get_data.ipynb              download, clean and build the chokepoint tables (run first)
  exploratory_analysis.ipynb  EDA (run second)
  modeling.ipynb              regression, classification, PCA, k-means, experiment log (run third)
app/                          the Chokepoint Watch dashboard (Streamlit); app/globe is its globe
tests/test_dashboard.py       loads every quarter, chokepoint and scenario of the dashboard
data/raw/                     files as downloaded
data/processed/               clean tables the notebooks and dashboard read
results/experiments_07.csv    every model comparison (52 rows), written by modeling.ipynb
docs/                         data dictionary, data sources, dashboard plan, AI usage, rubric
build_chokepoint_locations.py chokepoint latitude/longitude for the map
build_world_map.py            world outline for the map and the globe
```

## Getting started

```bash
pip install -r requirements.txt
jupyter notebook notebooks/            # run get_data, then exploratory_analysis, then modeling
streamlit run app/streamlit_updated_app.py     # the Chokepoint Watch dashboard
python tests/test_dashboard.py                 # optional: test the dashboard (about 40 seconds)
```

The clean CSVs are included, so you can open the dashboard or any notebook straight away. `get_data.ipynb` downloads PortWatch and FRED only when their raw files are missing, so everyone gets the same results; delete those files to pull newer data, which can shift results slightly. `modeling.ipynb` needs scikit-learn 1.8+, like Lab 8.
