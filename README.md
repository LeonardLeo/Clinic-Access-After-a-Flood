# Clinic Access After a Flood

A flood can change the nearest reachable healthcare facility without moving a single clinic. This project models that change on a directed road network and investigates which hypothetical temporary clinics recover the most population coverage.

The initial real-data study is a bounding-box sample of York, England, with a larger routing buffer. The Environment Agency Flood Zone 3 footprint defines stress-test scenarios, not actual observed road closures. The application is not an emergency routing service.

## Research application

The offline map shows modelled baseline and disrupted routes, population-weighted outcomes, road segments removed by each scenario, and a two-site greedy intervention experiment. Inspect each origin and export filtered results. Compare 10, 20 and 30 minute thresholds, five road and connector scenarios, and baseline access on the same population cohort.

## Sources

- [OpenStreetMap](https://www.openstreetmap.org/copyright): mapped roads and doctors/clinics (ODbL).
- [Environment Agency Flood Map for Planning](https://environment.data.gov.uk/dataset/04532375-a198-476e-985e-0579a0a11b47): Flood Zone 3.
- [ONS output-area population-weighted centroids](https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/OA_December_2021_EW_PWC_V4/FeatureServer): 2021.
- [Nomis Census 2021 TS001](https://www.nomisweb.co.uk/census/2021/bulk): all usual residents by OA.

See [analytical contract](docs/methodology.md) for definitions, assumptions and limitations.

## Run

Python 3.11.

```bash
pip install -r requirements.txt
python -m clinic_access.acquire
python -m clinic_access.study --output results/york
```

Open results/york/index.html in a browser. Source acquisition uses public endpoints and can fail if a provider is unavailable. The program does not silently replace real inputs with invented data.

The independently labelled synthetic fixture is available for development:

```bash
python -m clinic_access.study --fixture --output results/fixture
python -m unittest discover -s tests -v
```

Open results/fixture/index.html. All fixture values, site locations and road names are invented. They are not York findings. The fixture verifies travel direction, disconnection, population accounting and intervention recovery.

The real-data release is under development. No actual flood outcome or travel-time accuracy is claimed.

