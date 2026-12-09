from pathlib import Path
from playwright.sync_api import sync_playwright,expect
import argparse

def main(root,fixture):
    root=Path(root).resolve()
    shots=root/"screenshots";shots.mkdir(exist_ok=True)
    with sync_playwright() as p:
        browser=p.chromium.launch()
        for w,h,label in [(1440,1000,"desktop"),(768,1024,"tablet"),(390,844,"mobile"),(320,800,"narrow")]:
            page=browser.new_page(viewport={"width":w,"height":h},accept_downloads=True)
            errors=[];network=[]
            page.on("pageerror",lambda e:errors.append(str(e)))
            page.on("request",lambda r:network.append(r.url) if r.url.startswith(("http://","https://")) else None)
            page.goto((root/"index.html").as_uri())
            expect(page.locator("#lost")).not_to_have_text("",timeout=30000)
            assert not errors,errors
            expect(page.locator("#loading")).to_be_hidden()
            page.locator("#threshold-curve button").first.click()
            expect(page.locator("#threshold")).to_have_value("3")
            page.locator("#threshold").select_option("20" if fixture else "5")
            page.locator("#layer-hazard").uncheck()
            page.locator("#layer-hazard").check()
            page.locator("#affected-only").check()
            page.locator("#affected-only").uncheck()
            page.locator("#map").focus()
            page.keyboard.press("ArrowRight")
            page.locator("#fit-core").click()
            if not fixture:
                expect(page.locator("#profile")).to_have_value("registry")
                expect(page.locator("#lost")).to_have_text("24,372")
                page.locator("#profile").select_option("reference")
                expect(page.locator("#lost")).to_have_text("11,088")
                page.locator("#profile").select_option("registry")
                expect(page.locator("#lost")).to_have_text("24,372")
            if fixture:expect(page.locator("#lost")).to_have_text("750")
            expect(page.locator("#map")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),label
            page.evaluate("window.scrollTo(0,0)")
            page.screenshot(path=shots/f"{label}-exposure.png",full_page=True)
            page.screenshot(path=shots/f"{label}-viewport.png")
            page.locator("#scenario").select_option("baseline")
            expect(page.locator("#lost")).to_have_text("0")
            page.locator("#scenario").select_option("compound")
            page.locator("#threshold").select_option("10")
            page.locator("#threshold").select_option("20")
            if fixture:
                expect(page.locator("#lost")).to_have_text("750")
                expect(page.locator("#recovery")).to_contain_text("95.2%")
                page.locator("#origin").select_option("island")
                expect(page.locator("#route-note")).to_contain_text("No scenario route")
                page.locator("#filter").fill("island")
                expect(page.locator("#rows tr")).to_have_count(1)
            if not fixture:
                expect(page.locator("#rows tr")).to_have_count(25)
                first=page.locator("#rows tr").first.inner_text()
                page.locator("#next-page").click()
                assert page.locator("#rows tr").first.inner_text()!=first
                page.locator("#prev-page").click()
                assert page.locator("#rows tr").first.inner_text()==first
            with page.expect_download() as d:page.locator("#export").click()
            assert d.value.suggested_filename.endswith(".csv")
            page.locator("#filter").fill("")
            page.locator("#zoom-in").click();page.locator("#reset").click()
            page.screenshot(path=shots/f"{label}-compound.png",full_page=True)
            page.locator("#threshold").select_option("5")
            page.locator("#research-panel").scroll_into_view_if_needed()
            expect(page.locator("#pair-note")).not_to_have_text("")
            expect(page.locator("#boundary-note")).not_to_have_text("")
            if w<=760:
                for key in ("speeds","roads","connections","cohorts"):
                    page.locator(f"[data-research={key}]").click()
                    expect(page.locator(f"[data-panel={key}]")).to_be_visible()
                    assert page.locator(f"[data-panel={key}] .tablewrap").evaluate("e=>e.scrollWidth <= e.clientWidth+1")
                    page.locator("#research-panel").screenshot(path=shots/f"{label}-research-{key}.png")
            page.locator("#research-panel").screenshot(path=shots/f"{label}-research.png")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"),label
            assert not errors,errors
            assert not network,network
            page.close()
            print(label,"browser checks passed")
        browser.close()
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",default="results");p.add_argument("--fixture",action="store_true")
    a=p.parse_args();main(a.root,a.fixture)
