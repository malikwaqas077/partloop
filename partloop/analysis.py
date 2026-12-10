"""Funnel, lifecycle carbon, part prioritisation and what-if scenarios."""
from __future__ import annotations

import pandas as pd

from . import catalogue as C

FUNNEL = [
    ("All estimate lines", None),
    ("Eligible (policy + warranty)", {"policy_excluded", "warranty_excluded"}),
    ("Green part in stock nearby", {"not_available"}),
    ("Repairer accepted", {"repairer_declined"}),
    ("Passed checks on arrival", {"quality_reject"}),
]
BARRIER_LABEL = {
    "policy_excluded": "Policy exclusion (ADAS, safety, glazing)",
    "warranty_excluded": "Vehicle under 2 years (warranty)",
    "not_available": "No fitting part in stock",
    "repairer_declined": "Repairer declined",
    "quality_reject": "Failed checks on arrival",
    "green_used": "Green part used",
}


def funnel(lines: pd.DataFrame) -> pd.DataFrame:
    n = len(lines)
    rows, left = [], n
    for stage, drop in FUNNEL:
        if drop:
            left -= int(lines["outcome"].isin(drop).sum())
        rows.append((stage, left, left / n))
    return pd.DataFrame(rows, columns=["stage", "lines", "share"])


def lca(ef_scale: dict | None = None) -> pd.DataFrame:
    """Cradle-to-gate kgCO2e per part: new OEM vs green (reused). Illustrative factors."""
    ef = {k: v * (ef_scale or {}).get(k, 1.0) for k, v in C.EMISSION_FACTORS.items()}
    rows = []
    for name in C.PART_NAMES:
        p = C.PART[name]
        mat = sum(kg * ef[m] for m, kg in p["materials"].items())
        new = mat * (1 + C.NEW_MFG_OVERHEAD) + C.NEW_LOGISTICS_KG
        green = C.GREEN_DISMANTLE_PER_KG * p["mass"] + C.GREEN_PREP_KG + C.GREEN_LOGISTICS_KG
        rows.append(dict(part=name, mass_kg=p["mass"], new_kgco2e=new, green_kgco2e=green,
                         saving_kgco2e=new - green, saving_pct=(new - green) / new,
                         waste_avoided_kg=p["mass"] * C.SHREDDER_SHARE,
                         materials=", ".join(f"{m} {kg:g} kg" for m, kg in p["materials"].items()),
                         excluded=p["excluded"] or ""))
    return pd.DataFrame(rows)


def part_opportunity(lines: pd.DataFrame, lca_df: pd.DataFrame) -> pd.DataFrame:
    """Per part: volume, current green use, and what is left on the table (lines that were
    eligible but did not end in a green part), in £ and kgCO2e."""
    df = lines.merge(lca_df[["part", "saving_kgco2e", "waste_avoided_kg"]], on="part")
    df["saving_gbp"] = df["oem_price"] - df["green_price"]
    g = df.groupby("part")
    out = pd.DataFrame({
        "lines": g.size(),
        "eligible": g.apply(lambda x: x["available"].notna().sum(), include_groups=False),
        "green_used": g.apply(lambda x: (x["outcome"] == "green_used").sum(), include_groups=False),
        "avg_oem_gbp": g["oem_price"].mean(),
        "avg_saving_gbp": g["saving_gbp"].mean(),
        "kgco2e_per_part": g["saving_kgco2e"].first(),
    })
    out["green_rate_of_eligible"] = out["green_used"] / out["eligible"].where(out["eligible"] > 0)
    out["realised_gbp"] = g.apply(lambda x: x.loc[x["outcome"] == "green_used", "saving_gbp"].sum(), include_groups=False)
    out["realised_tco2e"] = out["green_used"] * out["kgco2e_per_part"] / 1000
    missed = df[df["outcome"].isin(["not_available", "repairer_declined", "quality_reject"])].groupby("part")
    out["missed_lines"] = missed.size()
    out["missed_gbp"] = missed["saving_gbp"].sum()
    out["missed_tco2e"] = out["missed_lines"] * out["kgco2e_per_part"] / 1000
    out = out.fillna({"missed_lines": 0, "missed_gbp": 0.0, "missed_tco2e": 0.0}).reset_index()
    out["excluded"] = out["part"].map(lambda p: C.PART[p]["excluded"] or "")
    return out.sort_values("missed_gbp", ascending=False)


def scenario(lines: pd.DataFrame, lca_df: pd.DataFrame, availability_uplift: float = 0.0,
             acceptance_uplift: float = 0.0, reject_cut: float = 0.0, warranty_age: float = 2.0) -> dict:
    """Expected effect of interventions, applied to the observed funnel.

    availability_uplift: share of 'no part in stock' lines that become available (better yard
        partnerships, wider search, holding stock for high-runners).
    acceptance_uplift: share of declines that become acceptances (repairer engagement, incentives).
    reject_cut: share of arrival rejects avoided (grading standards, photos before dispatch).
    warranty_age: lower the under-N-years rule (from 2.0) to open newer vehicles; their lines take
        the observed availability, acceptance and pass rates of 2–4 year-old vehicles.
    """
    df = lines.merge(lca_df[["part", "saving_kgco2e"]], on="part")
    df["saving_gbp"] = df["oem_price"] - df["green_price"]
    o = df["outcome"]
    offered = o.isin(["repairer_declined", "quality_reject", "green_used"])
    acc_rate = (o.isin(["quality_reject", "green_used"]).sum() / max(offered.sum(), 1)) * (1 - acceptance_uplift) \
        + acceptance_uplift
    pass_rate = (o.eq("green_used").sum() / max(o.isin(["quality_reject", "green_used"]).sum(), 1))
    pass_rate = pass_rate + (1 - pass_rate) * reject_cut

    w = pd.Series(0.0, index=df.index)
    w[o.eq("green_used")] = 1.0
    w[o.eq("quality_reject")] = reject_cut
    w[o.eq("repairer_declined")] = acceptance_uplift * pass_rate
    w[o.eq("not_available")] = availability_uplift * acc_rate * pass_rate
    # warranty rule relaxed: newer vehicles take the rates seen at 2-4 years
    young = df[(df["vehicle_age"] >= 2) & (df["vehicle_age"] < 4) & df["available"].notna()]
    young_rate = young["outcome"].eq("green_used").mean() if len(young) else 0.0
    opened = o.eq("warranty_excluded") & (df["vehicle_age"] >= warranty_age) & (warranty_age < 2.0)
    w[opened] = young_rate
    base_used = o.eq("green_used")
    return dict(
        green_parts=float(w.sum()), green_parts_now=int(base_used.sum()),
        gbp=float((w * df["saving_gbp"]).sum()), gbp_now=float(df.loc[base_used, "saving_gbp"].sum()),
        tco2e=float((w * df["saving_kgco2e"]).sum() / 1000),
        tco2e_now=float(df.loc[base_used, "saving_kgco2e"].sum() / 1000),
        rate=float(w.sum() / len(df)), rate_now=float(base_used.mean()),
    )
