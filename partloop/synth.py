"""Synthetic motor-claims world: salvage vehicles feed regional yards, repair estimates draw on them.

Every estimate line goes through the same journey the KTP would study:
    policy / warranty rules -> is a green part in stock nearby? -> does the repairer accept it?
    -> does it pass checks on arrival? -> green part used
and records where it dropped out. Availability is not drawn at random: it comes from simulated
yard stock (salvage arrivals in, trade sales and sales to repairs out), so demand and supply
are actually linked.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import numpy as np
import pandas as pd

from . import catalogue as C

START = date(2025, 7, 1)
DAYS = 548  # 18 months
SHELF_DAYS = 120


@dataclass
class World:
    lines: pd.DataFrame      # one row per estimate line (demand + outcome)
    salvage: pd.DataFrame    # one row per harvested part (supply)
    arrivals: np.ndarray     # [day, region, model] salvage vehicles arriving


def _pick(rng, names, weights, n=None):
    w = np.asarray(weights, float)
    return rng.choice(names, size=n, p=w / w.sum())


def simulate(seed: int = 7, days: int = DAYS, claims_per_day: float = 70.0, salvage_per_day: float = 9.0) -> World:
    rng = np.random.default_rng(seed)
    regions = C.REGION_NAMES
    models = C.MODEL_NAMES
    r_idx = {r: i for i, r in enumerate(regions)}
    m_idx = {m: i for i, m in enumerate(models)}
    veh = {v[0]: v for v in C.VEHICLES}
    claim_w_region = np.array([r[1] for r in C.REGIONS])
    salv_w_region = np.array([r[2] for r in C.REGIONS])
    zones = list(C.ZONE_SHARE)
    zone_p = np.array([C.ZONE_SHARE[z] for z in zones])
    parts_by_zone = {z: [p for p in C.PART_NAMES if C.PART[p]["zone"] == z] for z in zones}
    repairers_by_region = {r: [x for x in C.REPAIRERS if x[1] == r] for r in regions}
    harvestable = [p for p in C.PART_NAMES if not C.PART[p]["excluded"]]

    stock: dict[tuple, list[list]] = {}  # (region, model, generation, part) -> [[expire_day, grade, salvage_id]]
    arrivals = np.zeros((days, len(regions), len(models)), dtype=np.int32)
    salv_rows, line_rows = [], []
    sid = eid = 0

    for d in range(days):
        day = START + timedelta(days=d)
        season = 1.0 + 0.18 * np.cos(2 * np.pi * (day.timetuple().tm_yday - 15) / 365)  # winter peak
        # --- supply: salvage vehicles arriving at yards
        for ri, region in enumerate(regions):
            n = rng.poisson(salvage_per_day * season * salv_w_region[ri] / salv_w_region.sum())
            for _ in range(n):
                model = _pick(rng, models, [v[2] for v in C.VEHICLES])
                age = max(0.5, rng.normal(veh[model][4] + 3.0, 2.5))
                dz = rng.choice(zones, p=zone_p)
                arrivals[d, ri, m_idx[model]] += 1
                sid += 1
                for part in harvestable:
                    info = C.PART[part]
                    if info["zone"] == dz:
                        continue
                    p_h = info["harvest"] * (1.0 if age < 9 else 0.7) * (1.15 if info["oem"] * veh[model][3] > 400 else 0.9)
                    if rng.random() > min(p_h, 0.95):
                        continue
                    grade = "A" if rng.random() < (0.65 if age < 8 else 0.45) else "B"
                    shelf = int(min(SHELF_DAYS, rng.exponential(50)))
                    stock.setdefault((region, model, generation(day, age), part), []).append([d + shelf, grade, sid])
                    salv_rows.append((sid, day, region, model, round(age, 1), dz, part, grade))
        # --- demand: repair estimates
        for ri, region in enumerate(regions):
            n_claims = rng.poisson(claims_per_day / 1.7 * season * claim_w_region[ri] / claim_w_region.sum())
            for _ in range(n_claims):
                model = _pick(rng, models, [v[1] for v in C.VEHICLES])
                age = max(0.1, rng.normal(veh[model][4], 2.8))
                dz = rng.choice(zones, p=zone_p)
                cand = parts_by_zone[dz]
                k = min(len(cand), 1 + rng.poisson(0.7))
                chosen = rng.choice(cand, size=k, replace=False, p=_norm([C.PART_DAMAGE_WEIGHT[c] for c in cand]))
                rep = repairers_by_region[region][rng.integers(len(repairers_by_region[region]))]
                eid += 1
                for part in chosen:
                    info = C.PART[part]
                    oem = info["oem"] * veh[model][3] * rng.lognormal(0, 0.12)
                    green = oem * rng.uniform(0.48, 0.68)
                    row = dict(estimate_id=eid, date=day, day=d, region=region, repairer=rep[0], network=rep[2],
                               model=model, vehicle_age=round(age, 1), damage_zone=dz, part=part,
                               oem_price=round(oem, 2), green_price=round(green, 2),
                               available=np.nan, lead_days=np.nan, grade=None, outcome=None)
                    if info["excluded"]:
                        row["outcome"] = "policy_excluded"
                    elif age < 2.0:
                        row["outcome"] = "warranty_excluded"
                    else:
                        item, lead = _find(stock, region, model, generation(day, age), part, d)
                        row["available"] = int(item is not None)
                        if item is None:
                            row["outcome"] = "not_available"
                        else:
                            row["lead_days"], row["grade"] = lead, item[1]
                            p_acc = rep[3] * info["accept"] * (0.78 if lead > 1 else 1.0) * (0.85 if item[1] == "B" else 1.0)
                            if age > 10:
                                p_acc *= 1.08
                            if rng.random() > min(p_acc, 0.97):
                                row["outcome"] = "repairer_declined"
                            else:
                                _take(stock, item, model, generation(day, age), part)
                                q_fail = 0.05 if item[1] == "A" else 0.13
                                row["outcome"] = "quality_reject" if rng.random() < q_fail else "green_used"
                    line_rows.append(row)
        # trade sales elsewhere are modelled by the shelf life drawn at arrival

    lines = pd.DataFrame(line_rows)
    lines["date"] = pd.to_datetime(lines["date"])
    salvage = pd.DataFrame(salv_rows, columns=["salvage_id", "date", "region", "model", "vehicle_age",
                                               "damage_zone", "part", "grade"])
    salvage["date"] = pd.to_datetime(salvage["date"])
    return World(lines=lines, salvage=salvage, arrivals=arrivals)


def _norm(w):
    w = np.asarray(w, float)
    return w / w.sum()


def _live(stock, key, d):
    items = stock.get(key)
    if not items:
        return []
    items[:] = [it for it in items if it[0] > d]
    return items


def generation(day, age: float) -> int:
    """Body generation: parts only fit donors built in the same ~6-year model cycle."""
    return int((day.year - age) // 6)


def _find(stock, region, model, gen, part, d):
    """Same-region stock first (1 day), then neighbouring regions (3 days). Grade A preferred."""
    for lead, regs in ((1, [region]), (3, C.NEIGHBOURS[region])):
        best = None
        for r in regs:
            for it in _live(stock, (r, model, gen, part), d):
                if best is None or (it[1] == "A" and best[0][1] == "B"):
                    best = (it, r)
        if best:
            it, r = best
            return it + [r], lead
    return None, None


def _take(stock, item, model, gen, part):
    src_region = item[3]
    items = stock[(src_region, model, gen, part)]
    for i, it in enumerate(items):
        if it[2] == item[2] and it[1] == item[1] and it[0] == item[0]:
            items.pop(i)
            return
