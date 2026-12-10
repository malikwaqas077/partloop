"""Build everything once: simulate, model, analyse, write results/metrics.json."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from . import analysis, model, synth

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results"


@dataclass
class Bundle:
    lines: pd.DataFrame
    salvage: pd.DataFrame
    lca: pd.DataFrame
    parts: pd.DataFrame
    funnel: pd.DataFrame
    avail: dict
    accept: dict


def build(seed: int = 7, days: int = synth.DAYS) -> Bundle:
    w = synth.simulate(seed=seed, days=days)
    lines = model.add_features(w.lines, w.arrivals)
    lca = analysis.lca()
    return Bundle(lines=lines, salvage=w.salvage, lca=lca,
                  parts=analysis.part_opportunity(lines, lca), funnel=analysis.funnel(lines),
                  avail=model.availability_model(lines), accept=model.acceptance_model(lines))


def metrics(b: Bundle) -> dict:
    L = b.lines
    base = analysis.scenario(L, b.lca)
    a, c = b.avail["metrics"], b.accept["metrics"]
    top = b.parts[b.parts["excluded"] == ""].head(5)
    return {
        "data": {"estimate_lines": int(len(L)), "estimates": int(L["estimate_id"].nunique()),
                 "salvage_parts": int(len(b.salvage)), "months": 18, "synthetic": True},
        "funnel": {r.stage: int(r.lines) for r in b.funnel.itertuples()},
        "green_use_rate": round(base["rate_now"], 4),
        "realised": {"green_parts": base["green_parts_now"], "gbp": round(base["gbp_now"]),
                     "tco2e": round(base["tco2e_now"], 1)},
        "availability_model": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in a.items()},
        "acceptance_model": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in c.items()},
        "top_missed_parts": [{"part": r.part, "missed_lines": int(r.missed_lines), "missed_gbp": round(r.missed_gbp),
                              "missed_tco2e": round(r.missed_tco2e, 1)} for r in top.itertuples()],
    }


def write_metrics(b: Bundle) -> dict:
    m = metrics(b)
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "metrics.json").write_text(json.dumps(m, indent=2))
    return m


def facts_for_brief(b: Bundle, scen: dict, n_low: int = 3) -> dict:
    L = b.lines
    bars = (L[L["outcome"] != "green_used"]["outcome"].value_counts().rename_axis("o").reset_index(name="lines"))
    bars["barrier"] = bars["o"].map(analysis.BARRIER_LABEL)
    bars["share"] = bars["lines"] / len(L)
    rep = b.accept["by_repairer"].head(n_low)
    top = b.parts[b.parts["excluded"] == ""].head(5)
    return {
        "lines": int(len(L)), "green_used": int((L["outcome"] == "green_used").sum()),
        "green_rate": float((L["outcome"] == "green_used").mean()),
        "gbp_now": scen["gbp_now"], "tco2e_now": scen["tco2e_now"],
        "barriers": bars[["barrier", "lines", "share"]].to_dict("records"),
        "top_parts": top[["part", "missed_lines", "missed_gbp", "missed_tco2e"]].to_dict("records"),
        "low_repairers": rep[["repairer", "network", "acceptance", "offers"]].to_dict("records"),
        "scenario": scen,
    }
