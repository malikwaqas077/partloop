import numpy as np

from partloop import catalogue as C
from partloop import synth

OUTCOMES = {"policy_excluded", "warranty_excluded", "not_available", "repairer_declined", "quality_reject", "green_used"}


def test_outcomes_are_known(bundle):
    assert set(bundle.lines["outcome"]) <= OUTCOMES


def test_excluded_parts_never_sourced_green(bundle):
    ex = [p for p in C.PART_NAMES if C.PART[p]["excluded"]]
    sub = bundle.lines[bundle.lines["part"].isin(ex)]
    assert len(sub) > 0 and (sub["outcome"] == "policy_excluded").all()


def test_young_vehicles_excluded(bundle):
    L = bundle.lines
    young = L[(L["vehicle_age"] < 2) & ~L["outcome"].eq("policy_excluded")]
    assert (young["outcome"] == "warranty_excluded").all()


def test_availability_only_for_eligible(bundle):
    L = bundle.lines
    assert L.loc[L["outcome"].isin(["policy_excluded", "warranty_excluded"]), "available"].isna().all()
    assert (L.loc[L["outcome"] == "not_available", "available"] == 0).all()
    assert (L.loc[L["outcome"] == "green_used", "available"] == 1).all()


def test_green_cheaper_than_oem(bundle):
    assert (bundle.lines["green_price"] < bundle.lines["oem_price"]).all()


def test_simulation_is_reproducible():
    a = synth.simulate(seed=11, days=40)
    b = synth.simulate(seed=11, days=40)
    assert a.lines["outcome"].tolist() == b.lines["outcome"].tolist()
    assert np.array_equal(a.arrivals, b.arrivals)


def test_more_salvage_means_more_availability():
    lo = synth.simulate(seed=5, days=150, salvage_per_day=4).lines
    hi = synth.simulate(seed=5, days=150, salvage_per_day=20).lines
    assert hi["available"].mean() > lo["available"].mean() + 0.1


def test_generation_blocks_cross_fit():
    from datetime import date
    assert synth.generation(date(2026, 1, 1), 1.0) != synth.generation(date(2026, 1, 1), 9.0)
