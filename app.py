"""PartLoop dashboard: green (recycled) parts in motor-claims repair. Synthetic data."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from partloop import analysis, assistant, pipeline

st.set_page_config(page_title="PartLoop: green parts in motor repair", layout="wide")
BLUE, GREEN, GREY, AMBER = "#1f4e79", "#2e8b57", "#9aa5b1", "#d98e04"


@st.cache_resource(show_spinner="Simulating 18 months of estimates and salvage, training models (about 15 s)...")
def load():
    return pipeline.build()


b = load()
L = b.lines

with st.sidebar:
    st.markdown("### PartLoop")
    st.caption("Self-initiated demo for the University of Birmingham × Aviva KTP (automotive repair "
               "sustainability). **All data is synthetic.** It is not Aviva, Solus or DLAS data, and "
               "the carbon factors are illustrative.")
    st.markdown("[Code on GitHub](https://github.com/malikwaqas077/partloop)")
    st.divider()
    st.caption(f"{len(L):,} estimate lines · {L['estimate_id'].nunique():,} estimates · "
               f"{len(b.salvage):,} harvested salvage parts · 18 months · 6 regions · 22 repairers")

st.title("PartLoop: where green parts get lost between salvage and repair")
st.caption("Linking repair demand to salvage supply, predicting availability, and putting £ and kgCO2e on every missed part.")

tabs = st.tabs(["Overview", "Demand ↔ supply", "Parts to prioritise", "Availability model",
                "Repairer acceptance", "Carbon (LCA)", "Scenarios & briefing"])

# ---------------------------------------------------------------- Overview
with tabs[0]:
    base = analysis.scenario(L, b.lca)
    c = st.columns(4)
    c[0].metric("Estimate lines", f"{len(L):,}")
    c[1].metric("Green part used", f"{base['rate_now']:.1%}")
    c[2].metric("Saving vs new OEM", f"£{base['gbp_now'] / 1e6:,.2f}m")
    c[3].metric("Carbon avoided", f"{base['tco2e_now']:,.0f} tCO2e")
    left, right = st.columns([1, 1])
    with left:
        st.subheader("The journey of an estimate line")
        f = b.funnel
        fig = go.Figure(go.Funnel(y=f["stage"], x=f["lines"], textinfo="value+percent initial",
                                  marker_color=[GREY, BLUE, BLUE, BLUE, GREEN]))
        fig.update_layout(height=380, margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, width="stretch")
    with right:
        st.subheader("Where lines drop out")
        bars = L["outcome"].map(analysis.BARRIER_LABEL).value_counts().reset_index()
        bars.columns = ["outcome", "lines"]
        cols = [GREEN if o == "Green part used" else AMBER if o in ("No fitting part in stock", "Repairer declined")
                else GREY for o in bars["outcome"]]
        fig = go.Figure(go.Bar(x=bars["lines"], y=bars["outcome"], orientation="h", marker_color=cols))
        fig.update_layout(height=380, xaxis_title="lines", yaxis=dict(autorange="reversed"),
                          margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, width="stretch")
    m = L.assign(month=L["date"].dt.to_period("M").dt.to_timestamp()).groupby("month")
    trend = pd.DataFrame({"Green part used": m["outcome"].apply(lambda s: (s == "green_used").mean()),
                          "No part in stock": m["outcome"].apply(lambda s: (s == "not_available").mean()),
                          "Repairer declined": m["outcome"].apply(lambda s: (s == "repairer_declined").mean())})
    fig = px.line(trend, labels={"value": "share of lines", "month": ""}, height=280,
                  color_discrete_map={"Green part used": GREEN, "No part in stock": AMBER, "Repairer declined": BLUE})
    fig.update_layout(legend_title="", yaxis_tickformat=".0%", margin=dict(l=10, r=10, t=30, b=10))
    st.plotly_chart(fig, width="stretch")
    st.info("Reading it: of the lines that are eligible, about a third have no fitting part in stock nearby, and more "
            "than half of the parts that *are* offered get declined by the repairer. Supply and behaviour both matter, "
            "and the next tabs separate them.")

# ---------------------------------------------------------------- Demand <-> supply
with tabs[1]:
    e = L[L["available"].notna()]
    st.subheader("Fill rate: share of eligible lines with a fitting green part in stock")
    piv = e.pivot_table(index="model", columns="part", values="available", aggfunc="mean")
    piv = piv.loc[piv.mean(axis=1).sort_values().index]
    fig = px.imshow(piv, color_continuous_scale="RdYlGn", zmin=0, zmax=1, aspect="auto", height=520,
                    labels=dict(color="fill rate"))
    fig.update_layout(margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig, width="stretch")
    a, b2 = st.columns(2)
    with a:
        st.subheader("Newer cars have almost no donors")
        age = e.assign(age=e["vehicle_age"].clip(0, 16).round()).groupby("age")["available"].mean().reset_index()
        fig = px.line(age, x="age", y="available", markers=True, height=320,
                      labels={"age": "vehicle age (years)", "available": "fill rate"})
        fig.update_traces(line_color=BLUE)
        fig.update_layout(yaxis_tickformat=".0%", margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, width="stretch")
    with b2:
        st.subheader("Demand vs salvage supply by model")
        dm = L.groupby("model").size().rename("repair lines")
        sp = b.salvage.groupby("model").size().rename("harvested parts")
        ds = pd.concat([dm, sp], axis=1).reset_index()
        ds["fill rate"] = ds["model"].map(e.groupby("model")["available"].mean())
        fig = px.scatter(ds, x="repair lines", y="harvested parts", text="model", color="fill rate",
                         color_continuous_scale="RdYlGn", range_color=(0, 1), height=320)
        fig.update_traces(textposition="top center", textfont_size=10)
        fig.update_layout(margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, width="stretch")
    st.caption("Parts only fit donors from the same model and body generation. Stock sits in six regional yards; "
               "a part from a neighbouring region adds two days.")

# ---------------------------------------------------------------- Parts to prioritise
with tabs[2]:
    st.subheader("High-volume, high-value parts with the most missed potential")
    p = b.parts[b.parts["excluded"] == ""].copy()
    fig = px.scatter(p, x="missed_gbp", y="missed_tco2e", size="lines", text="part", color="green_rate_of_eligible",
                     color_continuous_scale="RdYlGn", range_color=(0, 0.5), height=480,
                     labels={"missed_gbp": "missed saving (£)", "missed_tco2e": "missed carbon saving (tCO2e)",
                             "green_rate_of_eligible": "green rate"})
    fig.update_traces(textposition="top center", textfont_size=11)
    fig.update_layout(margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig, width="stretch")
    show = p[["part", "lines", "eligible", "green_used", "green_rate_of_eligible", "avg_oem_gbp", "avg_saving_gbp",
              "kgco2e_per_part", "missed_lines", "missed_gbp", "missed_tco2e"]]
    st.dataframe(show.style.format({"green_rate_of_eligible": "{:.0%}", "avg_oem_gbp": "£{:,.0f}",
                                    "avg_saving_gbp": "£{:,.0f}", "kgco2e_per_part": "{:,.1f}",
                                    "missed_gbp": "£{:,.0f}", "missed_tco2e": "{:,.1f}", "missed_lines": "{:,.0f}"}),
                 hide_index=True, width="stretch")
    ex = b.parts[b.parts["excluded"] != ""][["part", "lines", "excluded"]]
    with st.expander("Parts kept out by policy (not counted as missed)"):
        st.dataframe(ex, hide_index=True, width="stretch")

# ---------------------------------------------------------------- Availability model
with tabs[3]:
    am = b.avail["metrics"]
    st.subheader("Will a fitting green part be in stock when the estimate is written?")
    st.caption(f"Gradient boosting on what is known at estimate time. Trained on months 1–12 "
               f"({am['n_train']:,} lines), tested on months 13–18 ({am['n_test']:,}). Baseline: each "
               f"model-and-part's trailing fill rate.")
    c = st.columns(4)
    c[0].metric("AUC", f"{am['auc']:.3f}", f"{am['auc'] - am['auc_baseline']:+.3f} vs baseline")
    c[1].metric("Brier score", f"{am['brier']:.3f}", f"{am['brier'] - am['brier_baseline']:+.3f} vs baseline",
                delta_color="inverse")
    c[2].metric("Top 10% predicted: found", f"{am['top_decile_hit']:.0%}")
    c[3].metric("Bottom 10% predicted: found", f"{am['bottom_decile_hit']:.0%}")
    a, b2 = st.columns(2)
    with a:
        cal = b.avail["calibration"]
        fig = go.Figure([go.Scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(dash="dash", color=GREY), name="perfect"),
                         go.Scatter(x=cal["pred"], y=cal["actual"], mode="lines+markers", line_color=BLUE, name="model")])
        fig.update_layout(title="Calibration (test months)", xaxis_title="predicted", yaxis_title="actual",
                          height=360, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig, width="stretch")
    with b2:
        names = {"vehicle_age": "vehicle age (body generation)", "trailing_fill": "recent fill rate, model + part",
                 "region": "region", "salvage_model_all_90d": "salvage arrivals, model, 90 days (UK)",
                 "salvage_model_region_90d": "salvage arrivals, model, 90 days (region)", "model": "vehicle model",
                 "part": "part", "damage_zone": "damage zone", "network": "repairer network", "month": "month"}
        imp = b.avail["importance"].assign(feature=lambda d: d["feature"].map(names))
        fig = px.bar(imp, x="auc_drop", y="feature", orientation="h", height=360,
                     title="What drives it (drop in AUC when shuffled)",
                     labels={"auc_drop": "AUC drop", "feature": ""})
        fig.update_traces(marker_color=BLUE)
        fig.update_layout(yaxis=dict(autorange="reversed"), margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig, width="stretch")
    st.subheader("Sourcing desk queue: chase these first")
    s = b.avail["scored"].copy()
    s["saving_gbp"] = s["oem_price"] - s["green_price"]
    s["expected_gbp"] = s["p_available"] * s["saving_gbp"]
    last = s[s["date"] == s["date"].max()].sort_values("expected_gbp", ascending=False)
    st.caption(f"Lines written on {last['date'].max():%d %b %Y}, ranked by P(available) × saving.")
    st.dataframe(last[["estimate_id", "repairer", "model", "vehicle_age", "part", "oem_price", "p_available",
                       "expected_gbp", "outcome"]].head(15)
                 .style.format({"oem_price": "£{:,.0f}", "p_available": "{:.0%}", "expected_gbp": "£{:,.0f}"}),
                 hide_index=True, width="stretch")

# ---------------------------------------------------------------- Repairer acceptance
with tabs[4]:
    cm = b.accept["metrics"]
    st.subheader("When a green part is offered, what makes a repairer say yes?")
    st.caption(f"Logistic regression on {cm['n_offers']:,} offers (acceptance {cm['acceptance_rate']:.0%}; test AUC "
               f"{cm['auc']:.2f}). Odds ratios against an owned-network site, a headlamp, grade A, same-region stock.")
    a, b2 = st.columns([1.1, 1])
    with a:
        od = b.accept["odds"]
        fig = px.bar(od, x="odds_ratio", y="factor", orientation="h", height=520, log_x=True)
        fig.update_traces(marker_color=[GREEN if v >= 1 else AMBER for v in od["odds_ratio"]])
        fig.add_vline(x=1, line_dash="dash", line_color=GREY)
        fig.update_layout(yaxis_title="", xaxis_title="odds ratio (log scale)", margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, width="stretch")
    with b2:
        r = b.accept["by_repairer"]
        fig = px.bar(r, x="acceptance", y="repairer", color="network", orientation="h", height=520,
                     hover_data=["region", "offers"], color_discrete_map={"Owned": GREEN, "Approved": BLUE})
        fig.update_layout(xaxis_tickformat=".0%", yaxis_title="", margin=dict(l=10, r=10, t=10, b=10))
        st.plotly_chart(fig, width="stretch")
    st.info("Panels needing refinish and parts from a neighbouring region are the hardest to place. These are behavioural "
            "and process barriers. Workshops with the lowest-accepting repairers would find out why "
            "(fit concerns, cycle time, paint matching, incentives).")

# ---------------------------------------------------------------- Carbon
with tabs[5]:
    st.subheader("Cradle-to-gate carbon: new OEM part vs green part")
    st.caption("Illustrative factors only. New = material × emission factor × (1 + manufacturing overhead) + logistics. "
               "Green = dismantling per kg + cleaning/testing + logistics. Painting is needed either way, so it cancels. "
               "The KTP would replace these with OEM and supplier data under ISO 14040/44.")
    cols = st.columns(4)
    scale = {"steel": cols[0].slider("Steel factor ×", 0.5, 2.0, 1.0, 0.1),
             "aluminium": cols[1].slider("Aluminium factor ×", 0.5, 2.0, 1.0, 0.1),
             "plastic": cols[2].slider("Plastic factor ×", 0.5, 2.0, 1.0, 0.1),
             "electronics": cols[3].slider("Electronics factor ×", 0.5, 2.0, 1.0, 0.1)}
    l2 = analysis.lca(scale)
    l2 = l2[l2["excluded"] == ""].sort_values("saving_kgco2e")
    fig = go.Figure([go.Bar(y=l2["part"], x=l2["new_kgco2e"], name="new OEM", orientation="h", marker_color=GREY),
                     go.Bar(y=l2["part"], x=l2["green_kgco2e"], name="green", orientation="h", marker_color=GREEN)])
    fig.update_layout(barmode="group", height=560, xaxis_title="kgCO2e per part", margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig, width="stretch")
    used = L[L["outcome"] == "green_used"].merge(l2[["part", "saving_kgco2e", "waste_avoided_kg"]], on="part")
    c = st.columns(3)
    c[0].metric("Carbon avoided (period)", f"{used['saving_kgco2e'].sum() / 1000:,.0f} tCO2e")
    c[1].metric("Waste kept from the shredder", f"{used['waste_avoided_kg'].sum() / 1000:,.0f} t")
    c[2].metric("Average per green part", f"{used['saving_kgco2e'].mean():,.1f} kgCO2e")
    st.dataframe(l2[["part", "materials", "mass_kg", "new_kgco2e", "green_kgco2e", "saving_pct"]]
                 .sort_values("new_kgco2e", ascending=False)
                 .style.format({"new_kgco2e": "{:,.1f}", "green_kgco2e": "{:,.1f}", "saving_pct": "{:.0%}"}),
                 hide_index=True, width="stretch")

# ---------------------------------------------------------------- Scenarios & briefing
with tabs[6]:
    st.subheader("What if we fixed the biggest barriers?")
    c = st.columns(4)
    av = c[0].slider("Missing parts found (better yard links, holding high-runners)", 0, 50, 20, 5) / 100
    ac = c[1].slider("Declines turned into acceptances (repairer engagement)", 0, 50, 25, 5) / 100
    rj = c[2].slider("Arrival rejects avoided (grading, photos before dispatch)", 0, 100, 50, 10) / 100
    wa = c[3].select_slider("Warranty rule: exclude vehicles under", options=[2.0, 1.5, 1.0, 0.5], value=2.0,
                            format_func=lambda v: f"{v:g} years")
    sc = analysis.scenario(L, b.lca, av, ac, rj, wa)
    k = st.columns(3)
    k[0].metric("Green parts used", f"{sc['green_parts']:,.0f}", f"{sc['green_parts'] - sc['green_parts_now']:+,.0f}")
    k[1].metric("Saving vs new OEM", f"£{sc['gbp'] / 1e6:,.2f}m", f"{'+' if sc['gbp'] >= sc['gbp_now'] else '-'}£{abs(sc['gbp'] - sc['gbp_now']) / 1e6:,.2f}m")
    k[2].metric("Carbon avoided", f"{sc['tco2e']:,.0f} tCO2e", f"{sc['tco2e'] - sc['tco2e_now']:+,.0f}")
    st.caption("Expected values on the observed 18 months; interventions apply to the lines that dropped out at each step.")
    st.divider()
    st.subheader("Workshop briefing")
    aud = st.selectbox("Audience", ["Claims leadership", "Procurement", "Repair operations", "Sustainability team"])
    engine_note = ("Claude writes it from the figures above (capped per day); without a key, a fixed template."
                   if assistant.claude_available() else "Offline template (no API key configured).")
    st.caption(engine_note)
    if st.button("Draft briefing", type="primary"):
        text, eng = assistant.brief(pipeline.facts_for_brief(b, sc), aud)
        st.session_state["brief"] = (text, eng)
    if "brief" in st.session_state:
        text, eng = st.session_state["brief"]
        st.text_area(f"Briefing ({'Claude' if eng == 'claude' else 'template'})", text, height=360)
