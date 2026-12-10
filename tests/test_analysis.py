from partloop import analysis, assistant, pipeline


def test_funnel_is_monotone(bundle):
    f = bundle.funnel["lines"].tolist()
    assert f == sorted(f, reverse=True)
    assert f[-1] == (bundle.lines["outcome"] == "green_used").sum()


def test_green_part_always_lower_carbon():
    l = analysis.lca()
    assert (l["green_kgco2e"] < l["new_kgco2e"]).all()


def test_lca_scales_with_factor():
    a = analysis.lca()
    b = analysis.lca({"aluminium": 2.0})
    wheel = lambda d: d.set_index("part").loc["Alloy wheel", "new_kgco2e"]
    bumper = lambda d: d.set_index("part").loc["Front bumper", "new_kgco2e"]
    assert wheel(b) > 1.8 * wheel(a) and abs(bumper(b) - bumper(a)) < 1e-9


def test_scenario_zero_is_status_quo(bundle):
    s = analysis.scenario(bundle.lines, bundle.lca)
    assert abs(s["green_parts"] - s["green_parts_now"]) < 1e-6
    assert abs(s["gbp"] - s["gbp_now"]) < 1e-6


def test_scenario_monotone(bundle):
    lo = analysis.scenario(bundle.lines, bundle.lca, 0.1, 0.1, 0.1)
    hi = analysis.scenario(bundle.lines, bundle.lca, 0.4, 0.4, 0.4, 1.0)
    assert hi["green_parts"] > lo["green_parts"] and hi["tco2e"] > lo["tco2e"]


def test_missed_value_excludes_policy_parts(bundle):
    p = bundle.parts
    assert (p.loc[p["excluded"] != "", "missed_lines"] == 0).all()


def test_template_brief_offline(bundle, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(assistant, "_api_key", lambda: None)
    s = analysis.scenario(bundle.lines, bundle.lca, 0.2, 0.2, 0.5)
    text, eng = assistant.brief(pipeline.facts_for_brief(bundle, s), "Procurement")
    assert eng == "template" and "synthetic" in text
    assert any(p in text for p in ("bumper", "Tailgate", "door", "Headlamp"))


def test_daily_quota(tmp_path, monkeypatch):
    monkeypatch.setattr(assistant, "_COUNTER", tmp_path / "c.json")
    monkeypatch.setattr(assistant, "DAILY_LIMIT", 2)
    assert assistant._take_quota() and assistant._take_quota()
    assert not assistant._take_quota()
