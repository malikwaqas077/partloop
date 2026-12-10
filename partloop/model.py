"""Two models the KTP would build first.

1. Availability: will a fitting green part be in stock nearby when this estimate line is written?
   Gradient boosting on what is known at estimate time (vehicle, part, region, recent salvage
   inflow, trailing fill rate). Not current stock: that is the thing we are trying to anticipate.
   Compared against a simple trailing-fill-rate rule.
2. Acceptance propensity: when a green part is offered, will the repairer take it?
   Logistic regression, kept interpretable so the odds ratios can go in front of a workshop.

Both use a time split: train on the first 12 months, test on the last 6.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, roc_auc_score

from . import catalogue as C

SPLIT_DAY = 365
CAT = ["part", "model", "region", "network", "damage_zone"]
NUM = ["vehicle_age", "month", "salvage_model_region_90d", "salvage_model_all_90d", "trailing_fill"]


def add_features(lines: pd.DataFrame, arrivals: np.ndarray) -> pd.DataFrame:
    df = lines.copy()
    df["month"] = df["date"].dt.month
    m_idx = {m: i for i, m in enumerate(C.MODEL_NAMES)}
    r_idx = {r: i for i, r in enumerate(C.REGION_NAMES)}
    cum = np.concatenate([np.zeros((1,) + arrivals.shape[1:], arrivals.dtype), arrivals.cumsum(0)])
    d = df["day"].to_numpy()
    lo = np.maximum(d - 90, 0)
    mi = df["model"].map(m_idx).to_numpy()
    ri = df["region"].map(r_idx).to_numpy()
    df["salvage_model_region_90d"] = cum[d, ri, mi] - cum[lo, ri, mi]
    tot = cum.sum(1)
    df["salvage_model_all_90d"] = tot[d, mi] - tot[lo, mi]
    # trailing fill rate for (model, part): only lines written before this one
    elig = df["available"].notna()
    e = df.loc[elig, ["model", "part", "available"]]
    g = e.groupby(["model", "part"])["available"]
    prior_n = g.cumcount()
    prior_sum = g.cumsum() - e["available"]
    part_prior = e.groupby("part")["available"].transform(lambda s: s.shift().expanding().mean()).fillna(0.6)
    k = 10.0  # shrink small histories toward the part-level rate
    df.loc[elig, "trailing_fill"] = (prior_sum + k * part_prior) / (prior_n + k)
    return df


def _xy(df):
    X = df[CAT + NUM].copy()
    for c in CAT:
        X[c] = pd.Categorical(X[c])
    return X


def availability_model(df: pd.DataFrame) -> dict:
    e = df[df["available"].notna()].copy()
    tr, te = e[e["day"] < SPLIT_DAY], e[e["day"] >= SPLIT_DAY]
    clf = HistGradientBoostingClassifier(max_iter=250, learning_rate=0.06, max_leaf_nodes=31,
                                         categorical_features="from_dtype", random_state=0)
    clf.fit(_xy(tr), tr["available"].astype(int))
    p = clf.predict_proba(_xy(te))[:, 1]
    y = te["available"].astype(int).to_numpy()
    base = te["trailing_fill"].to_numpy()
    top = np.argsort(-p)[: len(p) // 10]
    bot = np.argsort(p)[: len(p) // 10]
    bins = pd.cut(p, np.linspace(0, 1, 11), include_lowest=True)
    calib = (pd.DataFrame({"bin": bins, "p": p, "y": y}).groupby("bin", observed=True)
             .agg(pred=("p", "mean"), actual=("y", "mean"), n=("y", "size")).reset_index(drop=True))
    imp = _permutation_importance(clf, te, y)
    scored = te.assign(p_available=p)
    return dict(model=clf, scored=scored, calibration=calib, importance=imp, metrics=dict(
        n_train=int(len(tr)), n_test=int(len(te)), base_rate=float(y.mean()),
        auc=float(roc_auc_score(y, p)), auc_baseline=float(roc_auc_score(y, base)),
        brier=float(brier_score_loss(y, p)), brier_baseline=float(brier_score_loss(y, base)),
        top_decile_hit=float(y[top].mean()), bottom_decile_hit=float(y[bot].mean())))


def _permutation_importance(clf, te, y, seed=0):
    from sklearn.metrics import roc_auc_score as auc
    rng = np.random.default_rng(seed)
    X = _xy(te)
    ref = auc(y, clf.predict_proba(X)[:, 1])
    out = []
    for c in CAT + NUM:
        Xp = X.copy()
        Xp[c] = Xp[c].to_numpy()[rng.permutation(len(Xp))]
        if c in CAT:
            Xp[c] = pd.Categorical(Xp[c], categories=X[c].cat.categories)
        out.append((c, ref - auc(y, clf.predict_proba(Xp)[:, 1])))
    return pd.DataFrame(out, columns=["feature", "auc_drop"]).sort_values("auc_drop", ascending=False)


ACC_CAT = ["network", "part", "grade"]


def acceptance_model(df: pd.DataFrame) -> dict:
    """Among offered parts (available, eligible): P(repairer accepts)."""
    o = df[df["outcome"].isin(["repairer_declined", "quality_reject", "green_used"])].copy()
    o["accepted"] = (o["outcome"] != "repairer_declined").astype(int)
    o["neighbour_stock"] = (o["lead_days"] > 1).astype(int)
    o["age_over_10"] = (o["vehicle_age"] > 10).astype(int)
    X = pd.get_dummies(o[ACC_CAT], drop_first=False).astype(float)
    # reference levels: Owned network, Headlamp, grade A
    X = X.drop(columns=["network_Owned", "part_Headlamp", "grade_A"])
    X["neighbour_stock"] = o["neighbour_stock"]
    X["age_over_10"] = o["age_over_10"]
    tr = o["day"] < SPLIT_DAY
    lr = LogisticRegression(max_iter=2000, C=5.0).fit(X[tr], o.loc[tr, "accepted"])
    p = lr.predict_proba(X[~tr])[:, 1]
    odds = (pd.DataFrame({"factor": X.columns, "odds_ratio": np.exp(lr.coef_[0])})
            .sort_values("odds_ratio"))
    odds["factor"] = odds["factor"].str.replace("network_", "Network: ").str.replace("part_", "Part: ") \
        .str.replace("grade_", "Grade: ").replace({"neighbour_stock": "Stock in neighbouring region (+2 days)",
                                                   "age_over_10": "Vehicle over 10 years old"})
    by_rep = (o.groupby(["repairer", "network", "region"])["accepted"].agg(["mean", "size"])
              .rename(columns={"mean": "acceptance", "size": "offers"}).reset_index()
              .sort_values("acceptance"))
    return dict(model=lr, odds=odds, by_repairer=by_rep, metrics=dict(
        n_offers=int(len(o)), acceptance_rate=float(o["accepted"].mean()),
        auc=float(roc_auc_score(o.loc[~tr, "accepted"], p))))
