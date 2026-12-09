# Analytical contract

## Geography and source vintages

The core is a fixed bounding box in York (west -1.13, south 53.93, east -1.04, north 53.99); the routing buffer is -1.18,53.90,-0.99,54.02. Select complete 2021 output-area populations by the position of their population-weighted centroid. Do not call the result a City of York local-authority total. Roads and sites are taken from a current OSM extract, so the sources are not contemporaneous. The Environment Agency Flood Zone 3 footprint is a planning hazard dataset, not a historical observed event or a prediction of actual closure.

Project WGS84 coordinates into British National Grid (EPSG:27700). Use original OSM node identity as topology, not geometric line crossings; geometric crossings are not automatically junctions. Retain allowed major, minor and service roads, respecting basic access and one-way tags. Exclude ambiguous reversible roads and private/destination-only ways. No turn-restriction relations, traffic, signal delay, elevation or actual vehicle availability are represented.

The speed table is an explicit modeled road-class speed assumption, capped at parseable signed maximum speeds. Each consecutive OSM node pair is one physical segment, with one or two arcs according to direction. Metric lengths are used for travel weights. A road segment is blocked when its positive-length intersection with the hazard meets a scenario threshold. Touching only a polygon boundary at a point does not block it. Bridge exemption is a sensitivity assumption, not evidence of bridge safety.

## Population and sites

Join OA21CD exactly to the all-usual-residents TS001 OA column. Reject duplicates, missing joins, invalid populations or corrupt raw files. Preserve full OA population weights; never infer an individual's location. Snap demand and mapped primary-care sites to nearest road node, with limits of 500 m and 300 m respectively. Straight-line connectors at 4 km/h are a coarse access approximation, not verified footpaths; they may cross barriers. The compound scenario excludes connectors/points intersecting flood geometry. An unsnapped origin is unknown, not disconnected, and its population stays in the denominator. OSM sites are not a validated NHS provider register: categories, names, operating status, service eligibility and site capacity require further review. Nearby same-name feature duplicates are removed with explicit records.

## Outcomes and scenarios

A reverse multi-source Dijkstra traversal finds the shortest directed path from each origin to any active site, including site and origin connector cost. Site ID breaks exact ties. All scenarios use identical origins and population weights. Baseline, all positive-length exposures, at least 25% exposure, bridge exemption, and road-plus-connector loss are separate stress tests. Time thresholds are 10, 20 and 30 model minutes, not NHS standards. Loss is baseline within-threshold population minus scenario within-threshold population. Unknown origin, baseline unreachable, scenario disconnected, lost threshold, slower and unchanged are distinct outcomes. Report denominator, reachable-only mean travel time, physical segments and blocked length. Do not compare mean travel among different reachable cohorts without noting selection.

## Recovery experiment

Select at most 20 distinct candidate road nodes associated with underserved origins, ranking by population. Exclude existing site nodes, hazard-covered nodes and nodes with no open arc. Compute single-candidate shortest paths and greedily choose up to two hypothetical sites to maximize additional population within the threshold, breaking ties with capped population-weighted travel-minute reduction and then ID. This is not a global optimum and does not prove a building, staffing or land is available. A road node is a mathematical candidate location only. Capacity and queueing are not modeled.

## Verification and reuse

Source snapshots retain retrieval time, endpoint, query, size and SHA-256. Test the engine on an invented fixture and randomly generated directed networks against NetworkX forward routing. Raw inputs are kept separate to preserve provenance and licensing. OpenStreetMap data is under ODbL: https://www.openstreetmap.org/copyright. ONS/Ordnance Survey and Environment Agency information retain applicable source terms; verify release attribution before publication. No real-world result is accepted until successful source acquisition and source-specific validation, independent route checking, browser review and human acceptance.
