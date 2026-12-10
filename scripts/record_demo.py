"""Record a captioned walkthrough of PartLoop (screenshots + ffmpeg).

    streamlit run app.py --server.port 8650 --server.headless true  (or pass a URL as the 2nd argument)
    python scripts/record_demo.py docs/PartLoop_Demo_Waqas_Ahmad.mp4
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
URL = sys.argv[2] if len(sys.argv) > 2 else "http://localhost:8650"
OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / "docs" / "PartLoop_Demo_Waqas_Ahmad.mp4"
TMP = OUT.parent / "_video_tmp"
W, H = 1440, 900
M = json.loads((ROOT / "results" / "metrics.json").read_text())

OVERLAY_JS = """
([kind, title, sub]) => {
  let el = document.getElementById('tl-cap');
  if (!el) { el = document.createElement('div'); el.id = 'tl-cap'; document.body.appendChild(el); }
  if (kind === 'none') { el.style.display = 'none'; return; }
  if (kind === 'card') {
    el.style.cssText = 'display:flex;position:fixed;inset:0;z-index:2147483647;background:linear-gradient(135deg,#0f2742,#1f4e79);' +
      'color:#fff;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:60px;' +
      'font-family:Segoe UI,Arial,sans-serif;';
    el.innerHTML = '<div style="font-size:52px;font-weight:700;margin-bottom:22px">' + title + '</div>' +
                   '<div style="font-size:26px;line-height:1.5;max-width:1150px;opacity:.93">' + sub + '</div>';
  } else {
    el.style.cssText = 'display:block;position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:2147483647;width:1150px;' +
      'background:rgba(15,39,66,.94);color:#fff;padding:16px 26px;border-radius:12px;max-width:1150px;' +
      'font-family:Segoe UI,Arial,sans-serif;box-shadow:0 8px 30px rgba(0,0,0,.35);';
    el.innerHTML = '<div style="font-size:15px;letter-spacing:.08em;text-transform:uppercase;color:#9cc3ea;margin-bottom:6px">' +
                   title + '</div><div style="font-size:22px;line-height:1.45">' + sub + '</div>';
  }
}
"""


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if TMP.exists():
        shutil.rmtree(TMP)
    TMP.mkdir(parents=True)
    frames: list[tuple[Path, float]] = []
    A, P = M["availability_model"], M["acceptance_model"]
    R = M["realised"]

    with sync_playwright() as p:
        try:
            b = p.chromium.launch(channel="chrome", headless=True)
        except Exception:
            b = p.chromium.launch(headless=True)
        page = b.new_page(viewport={"width": W, "height": H})
        page.goto(URL)
        page.get_by_text("The journey of an estimate line").wait_for(timeout=180_000)
        page.wait_for_timeout(2500)

        def snap(kind, title="", sub="", hold=3.0):
            page.evaluate(OVERLAY_JS, [kind, title, sub])
            page.wait_for_timeout(400)
            path = TMP / f"frame_{len(frames):03d}.png"
            page.screenshot(path=str(path), full_page=False)
            frames.append((path, hold))
            page.wait_for_timeout(200)

        def tab(name):
            page.evaluate(OVERLAY_JS, ["none", "", ""])
            page.get_by_role("tab", name=name).click()
            page.wait_for_timeout(2200)

        def scroll(px):
            page.mouse.move(900, 600)
            page.mouse.wheel(0, px)
            page.wait_for_timeout(900)

        snap("card", "PartLoop",
             "Where green (recycled) parts get lost between salvage and repair"
             "<br><br><span style='font-size:22px'>A self-initiated demo by <b>Waqas Ahmad</b><br>"
             "for the University of Birmingham × Aviva KTP (ref 108374)"
             "<br><br>All data synthetic · carbon factors illustrative</span>", 5.5)
        scroll(180)
        snap("bar", "1 · The journey of an estimate line",
             f"18 months, {M['data']['estimate_lines']:,} estimate lines. {M['green_use_rate']:.0%} end in a green part. "
             "Most of the rest are lost because no fitting part is in stock, or because the repairer declines the one offered.", 6.5)
        tab("Demand ↔ supply")
        snap("bar", "2 · Linking repair demand to salvage supply",
             "Fill rate by model and part. Parts only fit donors of the same body generation, "
             "so newer and rarer models have almost no green supply.", 6.0)
        tab("Parts to prioritise")
        snap("bar", "3 · Which parts to focus on",
             "Missed £ and missed carbon per part, sized by volume. Bumpers, tailgates, door shells and headlamps "
             "carry the most value left on the table.", 6.0)
        tab("Availability model")
        snap("bar", "4 · Predicting availability at estimate time",
             f"Gradient boosting on information known when the estimate is written. Test months: AUC {A['auc']:.2f} vs "
             f"{A['auc_baseline']:.2f} for a trailing fill rate, and well calibrated.", 6.5)
        scroll(700)
        snap("bar", "4 · A sourcing-desk queue",
             "Each day's lines ranked by P(available) × saving, so the team chases the parts most likely to be found "
             "and worth the most.", 5.5)
        tab("Repairer acceptance")
        snap("bar", "5 · Why repairers say no",
             f"A logistic model of {P['n_offers']:,} offers. It shows that approved third-party repairers, refinish panels, "
             "grade B parts and stock from a neighbouring region all lower acceptance. These are the questions for workshops.", 7.0)
        tab("Carbon (LCA)")
        snap("bar", "6 · Carbon: new OEM part vs green part",
             "Cradle-to-gate comparison per part, with sliders on the material factors. "
             "Illustrative only: the KTP would build this properly with OEM data under ISO 14040/44.", 6.5)
        tab("Scenarios & briefing")
        snap("bar", "7 · What fixing each barrier is worth",
             "Sliders for finding more parts, turning declines into acceptances, cutting arrival rejects and the "
             "warranty rule. The tab shows the expected green parts, £ saved and tCO2e.", 6.0)
        page.get_by_role("button", name="Draft briefing").click()
        page.locator("textarea").first.wait_for(timeout=90_000)
        page.wait_for_timeout(1200)
        scroll(500)
        snap("bar", "7 · A workshop briefing",
             "Claude turns the figures into a one-page note for Claims, Procurement or Repair Ops, using only "
             "the computed numbers. If no API key is set, a fixed template is used instead.", 6.5)
        snap("card", "github.com/malikwaqas077/partloop",
             "Python · pandas · scikit-learn · Plotly · Streamlit · Claude API · pytest · CI · v0.1.0"
             "<br><br><span style='font-size:22px'>Live: waqas-thinkcentre-m91p.tail92ae0.ts.net/partloop"
             "<br><br>Waqas Ahmad · malikwaqas077@gmail.com</span>", 5.0)
        b.close()

    # Build concat list for ffmpeg
    list_path = TMP / "frames.txt"
    lines = []
    for path, dur in frames:
        lines.append(f"file '{path}'")
        lines.append(f"duration {dur:.2f}")
    # last frame must be repeated for concat demuxer
    lines.append(f"file '{frames[-1][0]}'")
    list_path.write_text("\n".join(lines) + "\n")

    ffm = imageio_ffmpeg.get_ffmpeg_exe()
    subprocess.run(
        [
            ffm,
            "-y",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_path),
            "-vf",
            f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-r",
            "30",
            "-crf",
            "22",
            "-preset",
            "medium",
            "-movflags",
            "+faststart",
            str(OUT),
        ],
        check=True,
    )
    shutil.rmtree(TMP, ignore_errors=True)
    print("wrote", OUT, OUT.stat().st_size // 1024, "KB", "frames", len(frames))


if __name__ == "__main__":
    main()
