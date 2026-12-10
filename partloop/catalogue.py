"""Reference data: parts, vehicles, regions and repairers. All synthetic or illustrative.

Material emission factors are rough, illustrative cradle-to-gate values (kgCO2e per kg) chosen to be
in a plausible range. They are NOT sourced LCA data. The KTP would replace them with OEM / supplier
data and a proper ISO 14040/44 study.
"""
from __future__ import annotations

# kgCO2e per kg of virgin material, illustrative
EMISSION_FACTORS = {
    "steel": 2.2,
    "aluminium": 11.5,
    "plastic": 3.2,
    "glass": 1.3,
    "electronics": 30.0,
    "rubber": 2.9,
}
NEW_MFG_OVERHEAD = 0.25        # forming, moulding, assembly, as a share of material carbon
NEW_LOGISTICS_KG = 0.6         # OEM supply chain to repairer, per part
GREEN_DISMANTLE_PER_KG = 0.08  # removal, handling at the yard
GREEN_PREP_KG = 0.35           # cleaning, testing, labelling, storage
GREEN_LOGISTICS_KG = 0.4       # yard to repairer, per part
SHREDDER_SHARE = 0.7           # share of harvestable parts that would otherwise be shredded

# zone: damage zone the part belongs to; harvest: chance a dismantler recovers a sellable part
# when the donor vehicle is undamaged in that zone; paint: panel needs refinishing either way;
# excluded: business rule that keeps the part out of green sourcing (with reason)
PARTS = [
    # name, zone, mass kg, materials, OEM £, harvest, repairer acceptance factor, excluded reason
    ("Front bumper",          "front", 5.5,  {"plastic": 4.6, "steel": 0.9},                     430, 0.55, 0.80, None),
    ("Headlamp",              "front", 3.2,  {"plastic": 2.4, "electronics": 0.5, "glass": 0.3}, 640, 0.70, 0.95, None),
    ("Bonnet",                "front", 14.0, {"steel": 14.0},                                    520, 0.65, 0.75, None),
    ("Front wing",            "front", 5.0,  {"steel": 5.0},                                     240, 0.60, 0.75, None),
    ("Grille",                "front", 1.6,  {"plastic": 1.6},                                   190, 0.60, 0.90, None),
    ("Radiator",              "front", 4.5,  {"aluminium": 4.0, "plastic": 0.5},                 290, 0.45, 0.70, None),
    ("AC condenser",          "front", 3.0,  {"aluminium": 3.0},                                 240, 0.45, 0.70, None),
    ("Front radar sensor",    "front", 0.4,  {"electronics": 0.4},                               920, 0.50, 0.50, "ADAS sensor: calibration and safety policy"),
    ("Airbag module",         "front", 1.8,  {"electronics": 0.6, "plastic": 1.2},               780, 0.40, 0.30, "Safety-critical restraint"),
    ("Windscreen",            "front", 14.0, {"glass": 14.0},                                    360, 0.30, 0.40, "Handled by glazing partner"),
    ("Rear bumper",           "rear",  5.0,  {"plastic": 4.3, "steel": 0.7},                     380, 0.55, 0.80, None),
    ("Tail lamp",             "rear",  1.5,  {"plastic": 1.2, "electronics": 0.3},               230, 0.75, 0.95, None),
    ("Tailgate",              "rear",  18.0, {"steel": 16.0, "glass": 2.0},                      790, 0.55, 0.70, None),
    ("Door mirror",           "side",  1.6,  {"plastic": 1.0, "glass": 0.2, "electronics": 0.4}, 270, 0.75, 0.95, None),
    ("Front door shell",      "side",  22.0, {"steel": 21.0, "plastic": 1.0},                    860, 0.55, 0.70, None),
    ("Rear door shell",       "side",  20.0, {"steel": 19.0, "plastic": 1.0},                    780, 0.55, 0.70, None),
    ("Alloy wheel",           "side",  10.0, {"aluminium": 10.0},                                310, 0.70, 0.85, None),
    ("Suspension arm",        "mech",  3.5,  {"steel": 3.0, "rubber": 0.5},                      150, 0.50, 0.40, "Structural / safety-critical"),
]
PART_NAMES = [p[0] for p in PARTS]
PART = {p[0]: dict(zone=p[1], mass=p[2], materials=p[3], oem=p[4], harvest=p[5], accept=p[6], excluded=p[7])
        for p in PARTS}

# weight of each part within a damage of that zone (how often it is on the estimate)
PART_DAMAGE_WEIGHT = {
    "Front bumper": 9, "Headlamp": 5, "Bonnet": 4, "Front wing": 4, "Grille": 4, "Radiator": 2.5,
    "AC condenser": 2, "Front radar sensor": 1.5, "Airbag module": 0.8, "Windscreen": 1.2,
    "Rear bumper": 9, "Tail lamp": 5, "Tailgate": 3,
    "Door mirror": 6, "Front door shell": 4, "Rear door shell": 3, "Alloy wheel": 4,
    "Suspension arm": 5,
}
ZONE_SHARE = {"front": 0.46, "rear": 0.27, "side": 0.22, "mech": 0.05}

# model, claims weight, salvage weight, price multiplier, mean age (years)
VEHICLES = [
    ("Ford Fiesta",        9.0, 11.0, 1.00, 7.5),
    ("Vauxhall Corsa",     8.0, 10.0, 0.95, 7.0),
    ("VW Golf",            7.5,  7.5, 1.10, 6.5),
    ("Nissan Qashqai",     7.0,  6.0, 1.10, 6.0),
    ("Ford Focus",         6.5,  8.0, 1.05, 7.5),
    ("Toyota Yaris",       5.0,  4.0, 1.00, 6.5),
    ("Kia Sportage",       5.0,  3.0, 1.10, 4.5),
    ("BMW 3 Series",       4.5,  4.0, 1.45, 6.0),
    ("Mercedes A-Class",   4.0,  3.0, 1.45, 5.0),
    ("Audi A3",            4.0,  3.5, 1.40, 6.0),
    ("Hyundai Tucson",     3.5,  1.8, 1.10, 4.0),
    ("Peugeot 208",        4.0,  3.5, 0.95, 5.0),
    ("Nissan Juke",        3.5,  3.0, 1.00, 5.5),
    ("Mini Hatch",         3.0,  2.5, 1.25, 6.5),
    ("Tesla Model 3",      2.0,  0.4, 1.60, 2.5),
    ("Range Rover Evoque", 2.0,  1.2, 1.70, 5.0),
]
MODEL_NAMES = [v[0] for v in VEHICLES]

# region, claims weight, salvage weight
REGIONS = [
    ("West Midlands",   1.2, 1.4),
    ("North West",      1.1, 1.0),
    ("Yorkshire",       0.9, 1.1),
    ("London & SE",     1.6, 0.8),
    ("South West",      0.7, 0.6),
    ("Scotland",        0.6, 0.5),
]
REGION_NAMES = [r[0] for r in REGIONS]
NEIGHBOURS = {
    "West Midlands": ["North West", "Yorkshire", "London & SE", "South West"],
    "North West": ["West Midlands", "Yorkshire", "Scotland"],
    "Yorkshire": ["West Midlands", "North West", "Scotland"],
    "London & SE": ["West Midlands", "South West"],
    "South West": ["West Midlands", "London & SE"],
    "Scotland": ["North West", "Yorkshire"],
}

# repairer id, region, network, base acceptance of an offered green part
REPAIRERS = []
_net = [
    ("West Midlands", ["Owned", "Owned", "Approved", "Approved"]),
    ("North West", ["Owned", "Approved", "Approved"]),
    ("Yorkshire", ["Owned", "Approved"]),
    ("London & SE", ["Owned", "Approved", "Approved", "Approved"]),
    ("South West", ["Approved", "Approved"]),
    ("Scotland", ["Owned", "Approved"]),
]
_approved_bases = [0.62, 0.38, 0.71, 0.45, 0.55, 0.30, 0.66, 0.50, 0.42, 0.58]
_i = _a = 0
for _region, _types in _net:
    for _t in _types:
        _i += 1
        base = 0.88 if _t == "Owned" else _approved_bases[_a % len(_approved_bases)]
        if _t == "Approved":
            _a += 1
        REPAIRERS.append((f"{'OWN' if _t == 'Owned' else 'APR'}-{_i:02d}", _region, _t, base))
