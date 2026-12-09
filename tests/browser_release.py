"""Exhaustive UI-to-report reconciliation on the real, frozen study."""
from pathlib import Path
import csv,io,json
from playwright.sync_api import sync_playwright,expect

ROOT=Path("results/york").resolve()

def main():
    report=json.loads((ROOT/"study.json").read_text())
    checks=0
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(viewport={"width":1440,"height":1000},accept_downloads=True)
        errors=[];network=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.on("request",lambda r:network.append(r.url) if r.url.startswith(("http://","https://")) else None)
        page.goto((ROOT/"index.html").as_uri())
        expect(page.locator("#lost")).to_have_text("24,372",timeout=30000)
        page.keyboard.press("Tab");expect(page.locator(".skip")).to_be_focused()
        page.keyboard.press("Enter");expect(page.locator("#main")).to_be_focused()
        for profile in ("reference","doctors","registry"):
            page.locator("#profile").select_option(profile)
            scenarios=report["scenarios"] if profile=="reference" else report["research"]["profiles"][profile]["scenarios"]
            for key,scenario in scenarios.items():
                page.locator("#scenario").select_option(key)
                for t in report["thresholds"]:
                    page.locator("#threshold").select_option(str(t))
                    expected=scenario["thresholds"][str(t)]["population_lost_within"]
                    assert int(page.locator("#lost").inner_text().replace(",",""))==expected,(profile,key,t)
                    checks+=1
        page.locator("#profile").select_option("registry");page.locator("#scenario").select_option("compound")
        page.locator("#threshold-curve [data-threshold='5']").focus()
        page.keyboard.press("Enter")
        expect(page.locator("#threshold")).to_have_value("5")
        expect(page.locator("#threshold-curve [data-threshold='5']")).to_be_focused()
        page.locator("#filter").fill("");page.locator("#status").select_option("all")
        expect(page.locator("#rows tr")).to_have_count(25)
        expected_rows=report["research"]["profiles"]["registry"]["scenarios"]["compound"]["thresholds"]["5"]["rows"]
        def verify_export(expected):
            with page.expect_download() as event:page.locator("#export").click()
            download=event.value
            rows=list(csv.DictReader(io.StringIO(Path(download.path()).read_text(encoding="utf-8"))))
            assert len(rows)==len(expected)
            assert {r["origin"] for r in rows}==set(expected)
            for r in rows:
                v=expected[r["origin"]]
                assert r["facility_population"]=="registry" and r["scenario"]=="compound" and r["threshold_minutes"]=="5"
                assert int(r["population"])==v["population"] and r["category"]==v["category"]
                for name,key in (("baseline_minutes","baseline_minutes"),("scenario_minutes","minutes")):
                    assert (r[name]=="" and v[key] is None) or (r[name]!="" and abs(float(r[name])-v[key])<1e-9)
            return len(rows)
        full=verify_export(expected_rows)
        page.locator("#status").select_option("lost_threshold")
        filtered=verify_export({k:v for k,v in expected_rows.items() if v["category"]=="lost_threshold"})
        for width,height in ((320,800),(390,844),(768,1024),(1440,1000)):
            page.set_viewport_size({"width":width,"height":height})
            assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
            if width<=760:
                for key in ("cohorts","speeds","roads","connections"):
                    page.locator("[data-research="+key+"]").click()
                    expect(page.locator("[data-panel="+key+"]")).to_be_visible()
                    assert page.locator("[data-panel="+key+"] .tablewrap").evaluate("e=>e.scrollWidth<=e.clientWidth+1")
        assert not errors,errors
        assert not network,network
        browser.close()
    result={"headline_comparisons":checks,"complete_export_rows":full,"filtered_export_rows":filtered,
            "viewport_widths":[320,390,768,1440],"keyboard_skip_and_threshold_focus":True,"page_errors":errors,"network_requests":network}
    (ROOT/"browser-release-verification.json").write_text(json.dumps(result,indent=2)+"\n")
    print("Exhaustive browser release verification:",json.dumps(result))
if __name__=="__main__":main()
