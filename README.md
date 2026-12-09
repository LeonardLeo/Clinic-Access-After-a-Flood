# Clinic Access After a Flood

A road closure can change the nearest reachable healthcare facility without moving a single clinic. This project models that change on a directed road network, then compares temporary care locations with restoring selected road connections.

The study covers a bounding-box sample of York, England, with a larger routing buffer. Flood Zone 3 defines hypothetical road-disruption scenarios. It is a planning hazard layer, not a record of a dated flood or actual road closures.

## York research workbench

The offline application supports three facility populations, five disruption scenarios, five travel thresholds, origin-level route inspection, layer controls, temporary care experiments and road restoration comparisons. The map distinguishes newly disconnected routes from threshold losses. All comparisons retain the same 2021 population denominator.

<!-- SCREENSHOTS_START -->

![York workbench desktop map](docs/screenshots/desktop-viewport.png)

Map data © OpenStreetMap contributors ([ODbL](https://www.openstreetmap.org/copyright)); Environment Agency, ONS and Ordnance Survey.

![Sensitivity and infrastructure experiments](docs/screenshots/desktop-research.png)

[Tablet](docs/screenshots/tablet-viewport.png) · [Mobile map](docs/screenshots/mobile-viewport.png) · [Mobile facility comparison](docs/screenshots/mobile-research-cohorts.png) · [Mobile roads](docs/screenshots/mobile-research-roads.png) · [Capture provenance](docs/screenshots/manifest.json)

<!-- SCREENSHOTS_END -->

### Findings

The validated [run 19](https://github.com/LeonardLeo/Clinic-Access-After-a-Flood/actions/runs/48207125645) contains 428 output-area origins representing 130,962 residents, 49,761 physical road segments and 92,245 directed arcs. The broader 51-feature care population includes specialist clinics. A narrower doctor-tagged group contains 34 mapped features, of which 31 have a unique postcode match to an eligible NHS ODS practice or branch record.

At the exploratory five-minute threshold, the postcode-corroborated cohort reaches 128,958 residents under baseline conditions and 104,586 after compound disruption. Two hypothetical candidate sites reach an additional 12,040 residents. Of these, 11,519 recover threshold access lost in the disruption and 521 had a pre-existing threshold gap. The best shortlisted pair of road ways recovers 630 residents, but repair costs and clinic feasibility are not modelled.

These are scenario estimates, not measured travel times or verified patient outcomes. The candidate search is limited to the evaluated shortlist. The [round-three research record](docs/york-research-round3.md) documents the independent checks, original assumptions and outstanding limitations.

## Sources

- [OpenStreetMap](https://www.openstreetmap.org/copyright): road ways, nodes and mapped care features. ODbL attribution applies.
- [Environment Agency Flood Map for Planning](https://environment.data.gov.uk/dataset/04532375-a198-476e-985e-0579a0a11b47): Flood Zone 3.
- ONS 2021 output-area population-weighted centroids (V3 archived shapefile, identified in the manifest; V4 access failed).
- [Nomis Census 2021 TS001](https://www.nomisweb.co.uk/census/2021/bulk): usual residents.
- [NHS England ODS Data Search and Export](https://www.odsdatasearchandexport.nhs.uk/): epraccur and ebranchs.

Raw source acquisition, retrieval timestamps and hashes are recorded separately. The [snapshot lock](data/snapshot-lock.json) identifies the nine exact files used for the fixed study. The original data owners retain their respective source rights. See [data attribution and distribution](docs/source-attribution.md). The code's software licence is a separate author decision.

## Reproduce

Python 3.11. The release workflow archives the frozen public inputs and OSM-derived graph under `data/frozen/`. The national ONS V3 originals remain at their pinned public mirror, rather than being republished here. Restore the archive and retrieve only the three missing pinned originals with the command below. A complete offline input archive is also included in the successful workflow artefact. Keep that archive for reproduction without network access.

```bash
pip install -r requirements.txt -r requirements-dev.txt
python -m clinic_access.snapshot restore
python -m unittest discover -s tests -v
python -m clinic_access.study --output results/york --registry results/registry
python -m clinic_access.verify --root results/york
python -m clinic_access.verify_research --root results/york
python -m clinic_access.verify_sources
```

Open `results/york/index.html` in a recent Chrome, Edge, Firefox or Safari browser. The complete embedded payload uses lossless gzip compression; no server or network is needed. The independent source lock rejects a different snapshot. The acquisition scripts can obtain a new public-source snapshot for exploration, but a refreshed study needs separate validation and must not be treated as the frozen York experiment.

An invented network verifies known routes, disconnection and recovery:

```bash
python -m clinic_access.study --fixture --output results/fixture
python -m clinic_access.verify --root results/fixture
python -m clinic_access.verify_research --root results/fixture
```

See the [analytical contract](docs/methodology.md) and [initial York findings](docs/york-initial-verification.md). The real-data release is still under development. It is not a live flood map, an emergency routing service or a clinical recommendation.
