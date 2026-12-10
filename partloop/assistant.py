"""Workshop briefing: turn the numbers into a one-page note for Claims, Procurement and Repair Ops.

Uses Claude when ANTHROPIC_API_KEY is set (Streamlit secrets or environment), otherwise a
deterministic template so the demo works offline. The model gets only the computed figures and is
told not to add any of its own. A daily cap protects the public demo.
"""
from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

MODEL = "claude-opus-5-5"
DAILY_LIMIT = int(os.environ.get("PARTLOOP_DAILY_CLAUDE_LIMIT", "40"))
_COUNTER = Path(os.environ.get("PARTLOOP_COUNTER", Path(__file__).resolve().parents[1] / "results" / ".claude_calls.json"))


def _take_quota() -> bool:
    today = date.today().isoformat()
    try:
        data = json.loads(_COUNTER.read_text())
    except Exception:
        data = {}
    n = data.get(today, 0)
    if n >= DAILY_LIMIT:
        return False
    _COUNTER.parent.mkdir(parents=True, exist_ok=True)
    _COUNTER.write_text(json.dumps({today: n + 1}))
    return True


def _api_key() -> str | None:
    try:
        import streamlit as st
        k = st.secrets.get("ANTHROPIC_API_KEY")
        if k:
            return k
    except Exception:
        pass
    return os.environ.get("ANTHROPIC_API_KEY")


def claude_available() -> bool:
    return bool(_api_key())


def template_brief(facts: dict, audience: str) -> str:
    f = facts
    top = f["top_parts"]
    lines = [
        f"Green parts briefing for {audience} (synthetic data, demo)",
        "",
        f"Where we are: {f['green_rate']:.0%} of estimate lines used a green part "
        f"({f['green_used']:,} of {f['lines']:,}), saving about £{f['gbp_now']:,.0f} and "
        f"{f['tco2e_now']:,.0f} tCO2e over the period.",
        "",
        "Biggest losses in the journey:",
    ]
    for b in f["barriers"][:3]:
        lines.append(f"  - {b['barrier']}: {b['lines']:,} lines ({b['share']:.0%})")
    lines += ["", "Parts to focus on first (most missed value):"]
    for p in top[:3]:
        lines.append(f"  - {p['part']}: {p['missed_lines']:,} missed lines, about £{p['missed_gbp']:,.0f} "
                     f"and {p['missed_tco2e']:,.1f} tCO2e")
    lo = f["low_repairers"]
    if lo:
        lines += ["", "Repairers with the lowest acceptance of offered parts: " +
                  ", ".join(f"{r['repairer']} ({r['acceptance']:.0%})" for r in lo) + "."]
    s = f["scenario"]
    lines += ["",
              f"If the selected interventions worked as assumed: about {s['green_parts']:,.0f} green parts "
              f"(now {s['green_parts_now']:,}), £{s['gbp']:,.0f} saved and {s['tco2e']:,.0f} tCO2e.",
              "",
              "Suggested next step: a 3-month pilot on the top parts with the lowest-accepting repairers, "
              "tracking acceptance and arrival quality weekly."]
    return "\n".join(lines)


def brief(facts: dict, audience: str) -> tuple[str, str]:
    """Returns (text, engine) where engine is 'claude' or 'template'."""
    fallback = template_brief(facts, audience)
    key = _api_key()
    if not key or not _take_quota():
        return fallback, "template"
    try:
        import anthropic

        msg = anthropic.Anthropic(api_key=key).messages.create(
            model=MODEL, max_tokens=900,
            system=("You write short, plain-English briefing notes for an insurer's motor claims teams about "
                    "increasing the use of recycled (green) vehicle parts in repairs. Use only the figures in the "
                    "JSON, rounded sensibly. Do not invent numbers, parts, repairers or causes. Structure: where we "
                    "are; the three biggest barriers; the parts to focus on; one suggested pilot. Write for the "
                    "audience given. Plain text, no markdown, under 250 words. State that the data is synthetic."),
            messages=[{"role": "user", "content": json.dumps({"audience": audience, "facts": facts}, default=str)}],
        )
        text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()
        return (text or fallback), ("claude" if text else "template")
    except Exception:
        return fallback, "template"
