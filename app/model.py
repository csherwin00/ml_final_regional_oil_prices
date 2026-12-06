# AI-generated with Claude Code (Anthropic) from the team's prompts; tested as described in docs/AI_USAGE.md
"""Data and models for the Chokepoint Watch dashboard (same methods as notebooks/modeling.ipynb).

Pure functions, no Streamlit imports, so they can be tested and reused.
Target: this week's Brent-WTI gap. Predictors: last week's tanker traffic vs normal (%) at 26 chokepoints.
"""
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Lasso, LinearRegression, LogisticRegression
from sklearn.metrics import log_loss, silhouette_score
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / 'data' / 'processed'
RESULTS_DIR = ROOT / 'results'
SEED = 6021
NOT_CHOKEPOINTS = ['brent', 'wti', 'brent_wti_gap', 'gap_is_wide']
# Illustrative path of China's main oil import route from the Persian Gulf (lat, lon), drawn on the map.
# It passes Hormuz, Malacca, the Taiwan Strait and Bohai; way-points in open sea keep the line off land.
CHINA_ROUTE_PATH = [(26.30, 56.86), (24.5, 58.8), (15.0, 63.0), (5.6, 80.5), (6.2, 94.5), (4.0, 99.6), (1.52, 102.67), (1.2, 104.4),
                    (9.0, 110.5), (18.5, 116.5), (24.72, 119.83), (31.0, 123.5), (37.0, 123.2), (38.37, 120.90)]
# Where each regional price is set (lat, lon), drawn on the map.
PRICE_HUBS = {'WTI': (35.99, -96.77), 'Brent': (59.5, 1.5)}
# Illustrative tanker routes between the price hubs (lat, lon), with open-sea way-points to keep the lines off land.
PRICE_ROUTES = {
    # U.S. Gulf Coast, Florida Strait, across the Atlantic, north of Scotland into the North Sea: no major chokepoint
    'Brent-WTI': [PRICE_HUBS['WTI'], (29.4, -94.7), (25.0, -88.0), (24.2, -81.0), (30.0, -70.0), (45.0, -35.0),
                  (56.0, -12.0), (59.8, -4.0), PRICE_HUBS['Brent']],
}
STATUS_BINS =[-np.inf, -50, -15, 15, np.inf]
STATUS_LABELS = ['Severe slowdown', 'Slowdown', 'Normal', 'Busier']


@dataclass
class Data:
    weekly: pd.DataFrame      # one row per week: gap + last week's traffic at each chokepoint (the model table)
    traffic: pd.DataFrame     # one row per week, one column per chokepoint: THIS week's traffic vs normal (%)
    tankers: pd.DataFrame     # same shape: tanker transits that week
    normal: pd.DataFrame      # same shape: the previous 52 weeks' average
    info: pd.DataFrame        # per chokepoint: region, passage type, flags, lat, lon
    experiments: pd.DataFrame  # the modeling notebook's experiment log
    chokepoints: list
    gap: pd.Series            # the Brent-WTI gap for every week with traffic (one more than weekly, which needs a week before it)


def load_data(data_dir: Path = DATA_DIR, results_dir: Path = RESULTS_DIR) -> Data:
    weekly = pd.read_csv(data_dir / 'chokepoints_weekly.csv', index_col='week', parse_dates=True)
    long = pd.read_csv(data_dir / 'chokepoints_long.csv', parse_dates=['week'])
    info = pd.read_csv(data_dir / 'chokepoint_info.csv').set_index('chokepoint')
    locations = pd.read_csv(data_dir / 'chokepoint_locations.csv').set_index('chokepoint')
    experiments = pd.read_csv(results_dir / 'experiments_07.csv')

    missing = set(NOT_CHOKEPOINTS) - set(weekly.columns)
    if missing:
        raise ValueError(f'chokepoints_weekly.csv is missing columns: {sorted(missing)}')
    chokepoints = [c for c in weekly.columns if c not in NOT_CHOKEPOINTS]
    if weekly[chokepoints + NOT_CHOKEPOINTS].isna().any().any():
        raise ValueError('chokepoints_weekly.csv has blank values; re-run the get_data notebook')
    no_place = set(chokepoints) - set(locations.index)
    if no_place:
        raise ValueError(f'chokepoint_locations.csv has no location for: {sorted(no_place)}')

    info = info.join(locations).loc[chokepoints]
    wide = {col: long.pivot(index='week', columns='chokepoint', values=col)[chokepoints]
            for col in ['deviation_pct', 'tankers', 'normal_tankers']}
    return Data(weekly, wide['deviation_pct'], wide['tankers'], wide['normal_tankers'], info,
                experiments, chokepoints, long.drop_duplicates('week').set_index('week')['brent_wti_gap'].sort_index())


def status_of(deviation_pct: float) -> str:
    """Traffic status label, same cut-offs as the get_data notebook."""
    return str(pd.cut([deviation_pct], bins=STATUS_BINS, labels=STATUS_LABELS)[0])


def prices_for_week(data: Data, week) -> dict:
    """Brent, WTI and their gap for the week."""
    row = data.weekly.loc[week]
    return {'brent': row['brent'], 'wti': row['wti'], 'brent_wti': row['brent_wti_gap']}


# ---------------------------------------------------------------- models (as in the modeling notebook)
def make_models() -> dict:
    return {
        'Baseline (average gap)': DummyRegressor(strategy='mean'),
        'Random forest': RandomForestRegressor(n_estimators=500, min_samples_leaf=2, random_state=SEED, n_jobs=-1),
        'Lasso': Pipeline(steps=[('preprocess', StandardScaler()), ('model', Lasso(alpha=0.5, max_iter=50000))]),
        'Tree (depth 2)': DecisionTreeRegressor(max_depth=2, min_samples_leaf=5, random_state=SEED),
    }


def quarter_of(index: pd.DatetimeIndex) -> pd.Index:
    return index.year.astype(str) + 'Q' + index.quarter.astype(str)


def quarter_parts(weekly: pd.DataFrame, chokepoints: list) -> list:
    """5 parts that keep whole quarters together and spread the wide-gap weeks evenly."""
    splitter = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=SEED)
    return list(splitter.split(weekly[chokepoints], weekly['gap_is_wide'], groups=quarter_of(weekly.index)))


def out_of_fold(weekly: pd.DataFrame, chokepoints: list) -> pd.DataFrame:
    """Each week's gap predicted by models that never saw that week's quarter."""
    X, y = weekly[chokepoints], weekly['brent_wti_gap']
    models = make_models()
    preds = pd.DataFrame(index=weekly.index, columns=list(models), dtype=float)
    for train_rows, held_out_rows in quarter_parts(weekly, chokepoints):
        for name, model in models.items():
            fitted = clone(model).fit(X.iloc[train_rows], y.iloc[train_rows])
            preds.iloc[held_out_rows, preds.columns.get_loc(name)] = fitted.predict(X.iloc[held_out_rows])
    return preds


def score(y: pd.Series, pred: pd.Series) -> dict:
    err = y - pred
    return {'rmse': float(np.sqrt(np.mean(err ** 2))),
            'r2': float(1 - np.sum(err ** 2) / np.sum((y - y.mean()) ** 2))}


def importance_table(weekly: pd.DataFrame, chokepoints: list, n_boot: int = 300) -> pd.DataFrame:
    """How much each chokepoint matters, three ways (the modeling notebook, Part C)."""
    X, y = weekly[chokepoints], weekly['brent_wti_gap']
    quarter = quarter_of(weekly.index)

    lasso = make_models()['Lasso'].fit(X, y)
    coef = pd.Series(lasso.named_steps['model'].coef_, index=chokepoints)

    # bootstrap: resample whole quarters, refit Lasso, count how often each chokepoint is kept
    np.random.seed(SEED)
    all_quarters = quarter.unique()
    kept = np.zeros(len(chokepoints))
    for _ in range(n_boot):
        sample = np.random.choice(all_quarters, size=len(all_quarters), replace=True)
        rows = np.concatenate([np.where(quarter == q)[0] for q in sample])
        boot = make_models()['Lasso'].fit(X.iloc[rows], y.iloc[rows])
        kept += boot.named_steps['model'].coef_ != 0

    # permutation importance of the random forest on each held-out part
    perm = []
    for train_rows, held_out_rows in quarter_parts(weekly, chokepoints):
        forest = RandomForestRegressor(n_estimators=300, min_samples_leaf=2, random_state=SEED, n_jobs=-1)
        forest.fit(X.iloc[train_rows], y.iloc[train_rows])
        forest.n_jobs = 1  # predicting on one thread is ~3x faster here (small data, many predict calls); same result
        result = permutation_importance(forest, X.iloc[held_out_rows], y.iloc[held_out_rows], n_repeats=10,
                                        random_state=SEED, scoring='neg_root_mean_squared_error')
        perm.append(result.importances_mean)

    table = pd.DataFrame({'lasso_coef': coef, 'lasso_kept_pct': kept / n_boot * 100,
                          'permutation_rmse': np.mean(perm, axis=0),
                          'corr_with_gap': X.corrwith(y)})
    table['rank'] = table['permutation_rmse'].rank(ascending=False).astype(int)
    return table.sort_values('permutation_rmse', ascending=False)


# ---------------------------------------------------------------- the dashboard's what-if forest (the modeling notebook, Part F)
GAPS = ['brent_wti']


def small_forest() -> RandomForestRegressor:
    """60 trees, at most 4 levels: as accurate as the selected forest on Brent-WTI (the modeling notebook Part F), fast to redraw."""
    return RandomForestRegressor(n_estimators=60, max_depth=4, min_samples_leaf=3, random_state=SEED, n_jobs=-1)


def gap_forests(data: Data) -> dict:
    """The small forest for Brent-WTI (weekly, from last week's traffic at all 26 chokepoints), fit on all the data,
    plus its out-of-fold predictions and scores (5 folds by quarter)."""
    cols = data.chokepoints
    table = data.weekly[cols].assign(y=data.weekly['brent_wti_gap'])
    oof = pd.Series(index=table.index, dtype=float)
    average = oof.copy()   # the baseline: the average gap of the weeks each fold was trained on
    for train_rows, held_out_rows in quarter_parts(data.weekly, cols):
        fitted = small_forest().fit(table.iloc[train_rows][cols], table.iloc[train_rows]['y'])
        oof.iloc[held_out_rows] = fitted.predict(table.iloc[held_out_rows][cols])
        average.iloc[held_out_rows] = table.iloc[train_rows]['y'].mean()
    final = small_forest().fit(table[cols], table['y'])
    final.n_jobs = 1   # predicting a few rows is faster on one thread
    s = score(table['y'], oof)
    return {'brent_wti': {'model': final, 'cols': cols, 'actual': table['y'], 'oof': oof, 'r2': s['r2'], 'rmse': s['rmse'],
                          'baseline_rmse': score(table['y'], average)['rmse']}}


def what_if(forests: dict, traffic: pd.Series) -> dict:
    """The gap the forest expects for this traffic (% vs normal, one value per chokepoint).
    The forest was trained on LAST week's traffic, so `traffic` should be last week's."""
    return {gap: float(f['model'].predict(traffic[f['cols']].to_frame().T.astype(float))[0]) for gap, f in forests.items()}


def closing_effects(forests: dict, traffic: pd.Series) -> pd.DataFrame:
    """How much the gap would change if one chokepoint closed (-100%), starting from this traffic (as in what_if)."""
    out = {}
    for gap, f in forests.items():
        rows = pd.DataFrame([traffic[f['cols']].astype(float)] * (len(traffic) + 1), index=['now'] + list(traffic.index))
        for c in traffic.index:
            rows.loc[c, c] = -100.0
        pred = pd.Series(f['model'].predict(rows[f['cols']]), index=rows.index)
        out[gap] = (pred - pred['now']).drop('now')
    return pd.DataFrame(out)


# ---------------------------------------------------------------- is the gap unusually wide? (the modeling notebook, Part B)
def make_classifiers() -> dict:
    return {
        'Baseline (class frequencies)': DummyClassifier(strategy='prior'),
        'Random forest': RandomForestClassifier(n_estimators=500, min_samples_leaf=2, random_state=SEED, n_jobs=-1),
        'Logistic L2 C=1': Pipeline(steps=[('preprocess', StandardScaler()),
                                           ('model', LogisticRegression(l1_ratio=0, C=1.0, max_iter=5000))]),
        'Tree depth=3': DecisionTreeClassifier(max_depth=3, min_samples_leaf=5, random_state=SEED),
    }


def wide_gap_probabilities(weekly: pd.DataFrame, chokepoints: list) -> pd.DataFrame:
    """Each week's chance of a wide gap, from classifiers that never saw that week's quarter."""
    X, y = weekly[chokepoints], weekly['gap_is_wide']
    models = make_classifiers()
    prob = pd.DataFrame(index=weekly.index, columns=list(models), dtype=float)
    for train_rows, held_out_rows in quarter_parts(weekly, chokepoints):
        for name, model in models.items():
            fitted = clone(model).fit(X.iloc[train_rows], y.iloc[train_rows])
            prob.iloc[held_out_rows, prob.columns.get_loc(name)] = fitted.predict_proba(X.iloc[held_out_rows])[:, 1]
    return prob


def alarm_scores(is_wide: pd.Series, prob: pd.Series, threshold: float = 0.5) -> dict:
    """What happens when every week with a probability above the threshold is flagged as wide."""
    flagged, wide = prob > threshold, is_wide == 1
    tp, fp = int((flagged & wide).sum()), int((flagged & ~wide).sum())
    fn, tn = int((~flagged & wide).sum()), int((~flagged & ~wide).sum())
    return {'tp': tp, 'fp': fp, 'fn': fn, 'tn': tn, 'accuracy': (tp + tn) / len(wide), 'recall': tp / max(tp + fn, 1),
            'log_loss': float(log_loss(is_wide, prob, labels=[0, 1]))}   # log loss does not depend on the threshold


# ---------------------------------------------------------------- do chokepoints move together? (the modeling notebook, Parts D and E)
def pca_summary(weekly: pd.DataFrame, chokepoints: list) -> dict:
    """PCA on the 26 standardized chokepoint columns."""
    Z = StandardScaler().fit_transform(weekly[chokepoints])
    pca = PCA().fit(Z)
    share = pca.explained_variance_ratio_ * 100
    names = ['PC1', 'PC2', 'PC3']
    component_scores = pd.DataFrame(pca.transform(Z)[:, :3], index=weekly.index, columns=names)
    return {'share': share, 'cumulative': np.cumsum(share), 'n_for_80': int((np.cumsum(share) < 80).sum() + 1),
            'loadings': pd.DataFrame(pca.components_[:3].T, index=chokepoints, columns=names),
            'corr_with_gap': component_scores.corrwith(weekly['brent_wti_gap'])}


def chokepoint_clusters(weekly: pd.DataFrame, chokepoints: list, ks=range(2, 9)) -> dict:
    """k-means on the chokepoints, for each k: every chokepoint is one point, described by its standardized weekly traffic.
    Also scores the cluster averages as predictors of the gap (OLS, out-of-fold by quarter)."""
    X, y = weekly[chokepoints], weekly['brent_wti_gap']
    points = pd.DataFrame(StandardScaler().fit_transform(X), index=weekly.index, columns=chokepoints).T
    out = {}
    for k in ks:
        kmeans = KMeans(n_clusters=k, n_init=50, random_state=SEED).fit(points)
        cluster_of = pd.Series(kmeans.labels_, index=chokepoints, name='cluster')
        traffic = X.T.groupby(cluster_of).mean().T     # each cluster's average traffic vs normal, per week
        pred = pd.Series(index=weekly.index, dtype=float)
        for train_rows, held_out_rows in quarter_parts(weekly, chokepoints):
            ols = Pipeline(steps=[('preprocess', StandardScaler()), ('model', LinearRegression())])
            ols.fit(traffic.iloc[train_rows], y.iloc[train_rows])
            pred.iloc[held_out_rows] = ols.predict(traffic.iloc[held_out_rows])
        out[k] = {'cluster_of': cluster_of, 'traffic': traffic, 'inertia': float(kmeans.inertia_),
                  'silhouette': float(silhouette_score(points, kmeans.labels_)), 'r2': score(y, pred)['r2']}
    return out
