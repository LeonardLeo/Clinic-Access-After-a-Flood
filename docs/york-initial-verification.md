# Initial York verification

Validated build: 0e19c74fc7ceb924a22626bd24e26ba5c9f5391e. [Workflow run 7](https://github.com/LeonardLeo/Clinic-Access-After-a-Flood/actions/runs/48199186901). Independent checks were performed on the downloaded source snapshot and exported results.

## Source and network checks

- Seven raw file hashes verified.
- 188,880 national output-area codes reconcile exactly to Census 2021 TS001, including 428 local codes and 130,962 residents.
- ONS V4 centroid access failed. The archived official V3 dataset was recovered from JessArkesden/EV_charging at commit 68d38f0b4eb6d03e75575dcb390013b1335d270e. Source acquisition records the mirror URL and hashes. Equivalence to V4 is not asserted.
- 49,761 physical road segments checked geometrically; 92,245 directed arcs. 428 segments have an endpoint outside the requested buffer because complete OSM ways are returned.
- 6,420 origin/threshold comparisons and 1,957 route chains independently reconciled using NetworkX.
- All five baseline no-route origins (1,483 residents) snap to weakly connected components with no mapped care site. Direction alone does not account for these failures.

## Scenario results

| Scenario | Reachable origins | Residents within 20 min |
|---|---:|---:|
| Baseline | 423 | 129,479 |
| Full exposure | 383 | 118,708 |
| Partial exposure | 385 | 119,271 |
| Bridge sensitivity | 383 | 118,708 |
| Compound | 383 | 118,708 |

The 10, 20 and 30-minute threshold totals are identical. The compound scenario produces no additional loss relative to full exposure. All reachable journeys in the initial model are shorter than six minutes.

Exploratory thresholds were calculated after inspecting the original results:

| Scenario | Within 3 min | Within 5 min |
|---|---:|---:|
| Baseline | 113,452 | 129,261 |
| Full exposure | 95,585 | 118,173 |
| Partial exposure | 95,898 | 118,736 |
| Bridge sensitivity | 96,592 | 118,173 |
| Compound | 95,585 | 118,173 |

These are exploratory calculations rather than pre-specified success criteria. They motivate sensitivity testing of speed, access connectors, facility eligibility and the study boundary.

## Candidate verification

For each of 10, 20 and 30 minutes, the independent coverage calculation examined all 211 subsets of zero, one or two sites from the 20-candidate shortlist. The selected two sites recover coverage for 2,609 residents, matching the exact shortlist optimum. This is not a proof of optimality over all possible geographical locations, nor an assessment of site feasibility.

## Boundaries of inference

The 51 healthcare locations are mapped doctors and clinics, not a verified NHS GP practice list. The model does not establish whether a person is eligible for, or can receive, treatment at any particular site. Straight-line access connectors and assumed road speeds are not measured journeys. Hazard overlap is a scenario closure rule, not evidence that a road was actually flooded or closed. The study is not suitable for emergency route planning. The subsequent automated verification and interface changes require their own successful workflow.
