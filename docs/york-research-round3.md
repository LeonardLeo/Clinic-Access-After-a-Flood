# York research, round three

The source revision 6b0bcfad0a50e04bea9f7506ef977f39c42e75f7 passed [validation run 19](https://github.com/LeonardLeo/Clinic-Access-After-a-Flood/actions/runs/48207125645). It retains the original broad facility experiment alongside two narrower facility populations. 27 automated unit tests passed, as did the offline Chromium checks at 1440, 768, 390 and 320 pixels.

## Facility screening

The two headerless 27-column ODS reports contain 15,787 prescribing-centre rows and 6,644 branch rows. The role and status filters select 6,551 ACTIVE RO76 GP practices nationally. Branches require an active GP parent, no legal-end date and no vaccination/COVID label. Of 51 mapped care features in the York buffer, 34 are doctor-tagged and 31 have a unique exact postcode match to the eligible ODS population. The narrower set is corroboration, not a complete or field-verified facility register.

## Matched recovery at five minutes

| Facility cohort | Baseline | Compound | Two candidates | Additional covered |
| --- | ---: | ---: | ---: | ---: |
| Broad reference | 129,261 | 118,173 | 120,782 | 2,609 |
| Doctor-tagged | 128,958 | 104,586 | 116,626 | 12,040 |
| ODS postcode-corroborated | 128,958 | 104,586 | 116,626 | 12,040 |

In the two narrower cohorts, 11,519 residents recover lost threshold access and 521 gain coverage that they lacked before disruption. The two-site greedy algorithm matches the exact coverage optimum in each of the 15 cohort/threshold shortlists. 3,165 zero/one/two-site subsets were checked across three cohorts and five thresholds. This is not a global geographical optimum.

## Infrastructure and network sensitivity

The 16 shortlisted OSM ways were tested singly and in all 120 pairs. The best five-minute pair reopens 194.647 m of modeled blocked segments on The Avenue and Rawcliffe Croft, recovering coverage for 630 residents. Best standalone gain is 317. There are 1,042 blocked ways overall, and the experiment does not cover every possible repair combination.

The weakly connected graph contains 130 components. The five baseline-isolated origins contain 1,483 residents. All have a hypothetical alternative snap to the largest component within 100 m; no invented connections were inserted. Removing all 428 boundary-crossing segments changes no baseline or compound cost for the narrower cohort. This is a truncation test, not a wider-area buffer validation.

## Independent computation

NetworkX reconciled 49,761 physical segment geometries, 10,700 broad-cohort origin/threshold comparisons and 1,957 route chains. SciPy independently reconciled 21,400 narrower-cohort comparisons, 3,914 route chains, 2,110 candidate subsets, 20 speed-threshold checks, 80 single-way threshold results, 600 pair-threshold results, five connectivity origins and ten boundary-threshold results. The independent local sparse-graph calculation also matched all 60 sampled output values and the best restoration pairs exactly.

Nine raw source hashes were reproduced from the downloaded validation artefact and pinned in the source lock. A subsequent source reconciliation gate checks national Census membership, local centroid coordinates, raw OSM node order and direction, and ODS postcode match sets. The corresponding newer revision requires its own workflow.

## Outstanding limitations

Travel times are uncalibrated scenario estimates. No turn restrictions, actual flood closures, waiting times, service eligibility, individual mobility or facility capacity are modelled. The ODS-correlated subset may omit eligible care locations. ONS V3 is used because V4 was inaccessible, and the sources have different vintages. The 3 and 5 minute thresholds are exploratory. No repair cost or clinic feasibility evidence is available. Workflow artefacts are not permanent source archives, and software licensing remains an author choice. The source lock does not solve data availability after artefact expiry.

The initial warm editorial styling was replaced by a distinct map-led GIS workbench. Further refinement of mobile research-table navigation and final committed README captures remain release tasks. Human acceptance has not been requested.
