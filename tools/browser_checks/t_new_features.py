"""Real-browser check of the two features added on top of the original workflow:
the equipment CAPEX estimator and the Sobol global sensitivity.

Run the app first:  streamlit run app.py --server.port 8599
Then:               python tools/browser_checks/t_new_features.py
Screenshots and a pass/fail summary go to /tmp/chk/pw.
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import URL, open_home, tab, wait_idle          # noqa: E402

from playwright.async_api import async_playwright       # noqa: E402

SHOTS = Path("/tmp/chk/pw")
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, ok, detail))
    print(("PASS  " if ok else "FAIL  ") + name + (f"  [{detail}]" if detail else ""))


async def shot(pg, name):
    SHOTS.mkdir(parents=True, exist_ok=True)
    await pg.screenshot(path=str(SHOTS / f"{name}.png"), full_page=True)


async def open_case2(pg):
    """Case 2 is already filled in, so the Sobol path can be tested without
    driving the data editors (tools/browser_checks/t_new.py already covers
    typing a project from scratch)."""
    home = pg.get_by_role("button", name="← Home").first
    if await home.count():
        await home.click()
        await wait_idle(pg)
    await pg.get_by_role("button", name="Open Case 2").first.click()
    await wait_idle(pg)


async def main():
    errors = []
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        pg = await open_home(b)
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors.append(str(e)))

        await pg.get_by_role("button", name="Start new project").first.click()
        await wait_idle(pg)
        check("new project opens", await pg.get_by_text("New Project in Oman").count() > 0)

        # ---------------- CAPEX estimator ---------------------------------
        await tab(pg, "Capital & land")
        exp = pg.get_by_text("Open the equipment cost estimator").first
        await exp.scroll_into_view_if_needed()
        await exp.click()
        await wait_idle(pg)
        body = await pg.inner_text("body")
        check("estimator opens", "Process type" in body and "Cost year (CEPCI)" in body)
        check("estimator states its accuracy", "-30 % to +50 %" in body or "−30 % to +50 %" in body)
        check("installation factor is shown", "installed cost = purchased cost" in body)
        await shot(pg, "capex_estimator_desktop")

        # ---------------- Sobol -------------------------------------------
        await open_case2(pg)
        run_btn = pg.get_by_role("button", name="Run Assessment").first
        await run_btn.scroll_into_view_if_needed()
        await run_btn.click()
        await wait_idle(pg, 1500)
        body = await pg.inner_text("body")
        ran = "Results of Run" in body
        check("Run Assessment completes", ran, "" if ran else "check the inputs typed by the script")
        if ran:
            await tab(pg, "Sensitivity & scenarios")
            await wait_idle(pg)
            body = await pg.inner_text("body")
            check("tornado and Sobol panel sit side by side",
                  "Global sensitivity (Sobol)" in body and "tornado" in body.lower())
            check("local vs global is explained", "Local vs global" in body)
            await shot(pg, "sensitivity_before_sobol")
            go = pg.get_by_role("button", name="Run Sobol analysis").first
            if await go.count():
                await go.scroll_into_view_if_needed()
                await go.click()
                await wait_idle(pg, 3000)
                for _ in range(40):
                    if "Share of the variance" in await pg.inner_text("body"):
                        break
                    await pg.wait_for_timeout(1000)
                body = await pg.inner_text("body")
                check("Sobol chart renders", "Share of the variance" in body)
                # st.dataframe draws in a canvas, so assert the element, not its text
                grids = await pg.locator('[data-testid="stDataFrame"]').count()
                check("Sobol table renders", grids >= 2, f"{grids} grids on the tab")
                check("method is cited", "Herman and Usher" in body)
                check("sample settings are stated", "model runs" in body and "seed" in body)
                await shot(pg, "sobol_desktop")

        # ---------------- mobile width -------------------------------------
        await pg.set_viewport_size({"width": 390, "height": 844})
        await wait_idle(pg)
        await shot(pg, "sensitivity_mobile")
        w = await pg.evaluate("() => document.documentElement.scrollWidth")
        check("no horizontal overflow at 390 px", w <= 400, f"scrollWidth {w}")

        await b.close()

    real = [e for e in errors if "favicon" not in e.lower() and "404" not in e]
    check("no console errors", not real, "; ".join(real[:2]))
    bad = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(bad)}/{len(RESULTS)} passed; screenshots in {SHOTS}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
