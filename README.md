# PartLoop: where green parts get lost between salvage and repair

[![CI](https://github.com/malikwaqas077/partloop/actions/workflows/ci.yml/badge.svg)](https://github.com/malikwaqas077/partloop/actions/workflows/ci.yml)

**Live demo:** https://waqas-thinkcentre-m91p.tail92ae0.ts.net/partloop/

A small, self-initiated demo built for my application to the **University of Birmingham × Aviva KTP**
(Research Fellow, KTP Associate in Automotive Repair Sustainability). The KTP aims to scale the use
of recycled ("green") parts in motor-claims repairs. PartLoop is a first pass at the questions that
project asks:

* Where does repair demand meet salvage supply, and where does it miss?
* Which high-volume, high-value parts have the most missed £ and carbon?
* Can we predict, at the time an estimate is written, whether a fitting green part will be available?
* When a part *is* available, what makes a repairer accept or decline it?
* What is the carbon difference between a new OEM part and a green part, and how sensitive is it to the factors?
* What would fixing each barrier be worth?

> **All data is synthetic.** Nothing here comes from Aviva, Solus or Direct Line Autoservices, and
> I am not affiliated with them. The carbon factors are illustrative, not a sourced LCA. The point
> is the method and the tooling, not the numbers.

![Overview](docs/overview.png)

## What it does

| Tab | What you see |
|---|---|
| Overview | 36,410 estimate lines over 18 months and the journey of each one: eligibility, availability, repairer acceptance, arrival checks, green part used |
| Demand ↔ supply | Fill rate by vehicle model × part; why newer vehicles have almost no donors; demand vs salvage inflow by model |
| Parts to prioritise | Missed saving (£) vs missed carbon (tCO2e) by part, sized by volume |
| Availability model | Gradient boosting vs a trailing-fill-rate baseline, calibration, drivers, and a sourcing-desk queue ranked by P(available) × saving |
| Repairer acceptance | Logistic regression odds ratios (network, part, grade, lead time, vehicle age) and acceptance by repairer |
| Carbon (LCA) | Cradle-to-gate kgCO2e for new vs green per part, with sliders on the material factors |
| Scenarios & briefing | Sliders for each intervention, the expected £ and tCO2e, and a one-page workshop briefing (Claude, capped per day, with an offline template) |

## How the synthetic world works

`partloop/synth.py` simulates 18 months across six regions:

* **Supply.** Salvage vehicles arrive at regional yards. Their mix is weighted to older, high-volume models. Parts outside the damage zone are harvested with part-specific rates and graded A/B, and each sits in stock for a limited time.
* **Demand.** Repair estimates (vehicle, age, damage zone, 1–3 parts) arrive at 22 repairers (owned network and approved third parties).
* **The journey.** Each line passes through policy rules (ADAS sensors, airbags, structural parts and glazing are excluded; vehicles under 2 years are excluded for warranty). It then needs a stock lookup (same model and body generation; same region in 1 day, a neighbouring region in 3). Then the repairer has to accept, which depends on network, part type, grade and lead time. Last come the arrival checks.

Availability is **not drawn at random**: it comes from simulated stock, so demand and supply are linked.
That makes the availability model a real prediction problem.

## Results on the synthetic data

From `results/metrics.json` (seed 7):

| | |
|---|---|
| Green part used | 21.2% of lines (7,719), about £1.58m saving vs new OEM and 290 tCO2e (illustrative factors) |
| Biggest losses | no fitting part in stock (31.8% of lines), repairer declined (28.5%) |
| Availability model, test months 13–18 | AUC **0.777** vs 0.665 for the trailing fill rate; Brier 0.186 vs 0.218; top-decile predictions found 94% of the time, bottom decile 14% |
| Acceptance model | 18,798 offers, 45% accepted; approved third-party repairers have 0.36× the odds of owned sites; refinish panels and neighbour-region stock are the hardest to place |
| Top missed parts | front bumper, tailgate, rear bumper, front door shell, headlamp |

The acceptance model recovers the effects built into the simulator. That is a sanity check, not a finding.

## Limits (honest)

* Synthetic data. Real estimate, salvage and parts-catalogue data will be messier: part numbers, fitment tables and estimating-system codes need matching first.
* The carbon factors are rough, illustrative values. A real study needs OEM and supplier data, a defined functional unit and system boundary (ISO 14040/44), and a view on refinishing, transport and end-of-life allocation.
* The scenarios are expected values on past data, not a causal estimate. The KTP would test interventions as pilots with a control group.
* Stock is simulated at regional level. Real availability depends on dismantler systems and part-locator platforms.

## What the KTP would do next

1. Join real claims estimates to salvage and parts-locator feeds, with fitment matching by VIN or model code.
2. Agree the LCA method with the Sustainability team and replace the illustrative factors.
3. Run workshops with the lowest-accepting repairers to find the reasons behind declines (fit, cycle time, paint match, incentives).
4. Pilot the sourcing-desk queue on the top parts, measuring acceptance, cycle time and arrival quality weekly.
5. Embed the models and dashboard in Aviva's tooling (Power BI or similar), with documentation and training.

## Run it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
pytest -q                      # 20 tests
python scripts/build.py        # rebuilds results/metrics.json
streamlit run app.py
```

Optional: put `ANTHROPIC_API_KEY` in `.streamlit/secrets.toml` (gitignored) or the environment for
Claude-written briefings. Without it, the briefing uses a fixed template.

## Layout

```
partloop/catalogue.py   parts, materials, vehicles, regions, repairers (synthetic / illustrative)
partloop/synth.py       salvage + repair simulation with regional stock
partloop/model.py       availability (gradient boosting) and acceptance (logistic) models
partloop/analysis.py    funnel, LCA, part opportunity, scenarios
partloop/assistant.py   workshop briefing (Claude with daily cap, offline template)
app.py                  Streamlit dashboard
```

Built by Waqas Ahmad · [github.com/malikwaqas077](https://github.com/malikwaqas077) · MIT licence
