def test_features_use_only_past_salvage(bundle):
    L = bundle.lines
    first = L[L["day"] == 0]
    assert (first["salvage_model_region_90d"] == 0).all()


def test_trailing_fill_between_0_and_1(bundle):
    t = bundle.lines["trailing_fill"].dropna()
    assert t.between(0, 1).all()


def test_availability_model_beats_baseline(bundle):
    m = bundle.avail["metrics"]
    assert m["auc"] > 0.7
    assert m["auc"] > m["auc_baseline"]
    assert m["brier"] < m["brier_baseline"]
    assert m["top_decile_hit"] > m["bottom_decile_hit"] + 0.4


def test_acceptance_model_recovers_network_effect(bundle):
    od = bundle.accept["odds"].set_index("factor")["odds_ratio"]
    assert od["Network: Approved"] < 0.7       # simulated: approved repairers accept less
    assert od["Stock in neighbouring region (+2 days)"] < 1.0
    assert od["Grade: B"] < 1.0
