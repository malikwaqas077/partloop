"""Save one screenshot per tab into docs/ (dashboard must be running)."""
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8651"
OUT = Path(__file__).resolve().parents[1] / "docs"
TABS = {"Overview": "overview", "Demand ↔ supply": "demand_supply", "Parts to prioritise": "parts",
        "Availability model": "availability", "Repairer acceptance": "acceptance", "Carbon (LCA)": "carbon",
        "Scenarios & briefing": "scenarios"}
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1440, "height": 1000})
    pg.goto(URL)
    pg.get_by_text("The journey of an estimate line").wait_for(timeout=180000)
    pg.wait_for_timeout(2500)
    for t, name in TABS.items():
        pg.get_by_role("tab", name=t).click()
        pg.wait_for_timeout(2500)
        pg.screenshot(path=str(OUT / f"{name}.png"))
    b.close()
