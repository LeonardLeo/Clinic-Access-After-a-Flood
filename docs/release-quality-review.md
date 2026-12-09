# Release quality review

The project is a historical-input spatial scenario study, not a live emergency-routing system. The five-dimensional acceptance rubric requires at least 18/20 and explicit human acceptance.

## Round one — research and analytical accuracy

Run 21 (48208485894) validated nine raw source files, 188,880 Census identifiers, 428 origins, 48,278 original road nodes, 49,761 road geometries, 92,245 directional arcs and 22,431 NHS ODS rows. The independent NetworkX and SciPy audits reconcile 32,100 origin/threshold comparisons, 5,871 route chains, 3,165 candidate subsets, all 20 speed-threshold results and 600 restoration-pair threshold results. Run 25 (48210798224) additionally reconciled every eligible segment and weight to the raw OSM extract, reconstructed all 32 flood features, independently checked 479 nearest-node snaps and identified the 17 origin and four facility connector exposures.

The 31 matched doctor features have distinct ODS codes. Thirty of those also have an OSM street name appearing in the normalized ODS address lines. Skelton Surgery is the remaining street-label discrepancy (OSM The Village; ODS Sy Giles Road). No site is silently removed. Excluding that site alone reduces five-minute baseline coverage from 128,958 to 128,275 and compound coverage from 104,586 to 103,352; loss changes from 24,372 to 24,923. This is conservative address-string corroboration and sensitivity, not verified operation or identity. Original and alternate cohorts retain the fixed population.

## Round two — interface and engineering

The original editorial look was rejected because it resembled Hospital Capacity Replay. The map-led workbench now uses a distinct cool-neutral and violet/cyan cartographic palette, layer controls, cohort selection, route inspection and map-first investigation. Run 23 (48209775065) passed all four Chromium viewport widths with stacked mobile research records, threshold controls, origin pagination and offline operation. The HTML payload was compressed losslessly from 38,206,920 to 9,613,270 bytes; independent decompression confirmed the full JSON bytes. The new bulk CSV covers all 32,100 origin/threshold rows. Run 25 passed the expanded release audit, verified 24 screenshots and produced six committed browser captures. An exhaustive 75-combination UI and download regression test has been added for the subsequent archived-source rerun.

## Round three — reproducibility and publication

Run 25 completed publication of six screenshots, public source subset and the separately licensed OSM-derived database. All 33 release-manifest entries and 24 PNG images were independently rechecked in the downloaded artifact. The national V3 originals are not republished in the permanent source archive: their exact pinned mirror and hashes are retained because the archived catalogue notice could not be retrieved. A complete offline input archive is included in the validated workflow package. CI checks all nine source file hashes and both metadata hashes and restores from the committed source subset when available. Run 28 (48211767610) completed the hosted archive-restoration regression. The nine source hashes, study SHA-256 and analytical CSV hash match the previous release manifest. The 75-combination browser check passed, with no page errors or external application requests. All four viewport widths (320, 390, 768 and 1440 pixels) passed. The release archive verified 34 files and 24 screenshots; six selected captures are committed with source and run provenance.

## Limitations retained

Uncalibrated modeled travel times, no observed flood event or turn restrictions, no verified full GP premises register, no capacity or equal-cost intervention comparison. Exploratory 3/5 minute thresholds and differing source vintages remain explicit. Mobile records are readable but long lists still require vertical scrolling. Formal screen-reader testing and testing in browsers other than Chromium are not completed. The author accepted the visual design and delegated software licensing and merge on 9 December 2026. Apache 2.0 applies to original software only; source-specific terms remain in force. The later bot publication commit 9c1f3e0 changes only screenshot captures and release manifests. Its PR-triggered run 30 reports action_required with no jobs; this is not an exact-head CI pass. No formal accessibility conformance is claimed.


## Release assessment

18.00/20: analytical 3.75, engineering 3.75, usefulness 3.25, visual 3.75, documentation 3.50. Preserve the approved design and the fixed study; do not interpret visual acceptance as medical, emergency-routing or formal accessibility certification.
