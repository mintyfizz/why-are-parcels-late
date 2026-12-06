# Why are parcels late?

[![Tests](https://github.com/mintyfizz/why-are-parcels-late/actions/workflows/tests.yml/badge.svg)](https://github.com/mintyfizz/why-are-parcels-late/actions/workflows/tests.yml)

Where delays happen in an express delivery network, and what causes them.

> **1 in 3 late parcels was stuck in UK customs, and parcels picked up on a Monday are 2.3× as likely to arrive late.**

**[View the live dashboard →](https://mintyfizz.github.io/why-are-parcels-late/)**

![Dashboard](docs/images/dashboard-light.png)

## The question

An express network promises next-day delivery. Some parcels miss that promise.
This project follows every parcel through its scan events (pickup → hub → customs → delivery)
to find which routes, hubs and causes are behind late deliveries.

## Key findings

One month, 50,000 parcels, 86.8% delivered on time.

| Finding | Number |
|---|---|
| Late parcels held at UK customs | **33.8%** of all late parcels, the #1 cause |
| Monday pickups delivered late | **24.7%**, vs 10.6% on other weekdays (weekend backlog at the central hub) |
| Worst express routes | the **top 6 all go through the UK hub (EMA)**, each about 30% late |
| Slowest hub | EMA: the slowest 5% of visits last **22.5 h or more**, vs about 8–10 h elsewhere |
| Weekly dips | on-time falls to 82–83% in the weeks with storm days (2, 27 and 28 October) |

**Delay causes (share of late parcels):** customs 33.8% · hub congestion 23.5% · weather 21.9% · missed connection 11.4% · other 9.4%

## How it works

```mermaid
flowchart LR
    A[generator/generate.py<br/>50,000 parcels<br/>428,544 raw scans] --> B[01_clean_scans.sql<br/>remove duplicates<br/>fix wrong clocks]
    B --> C[02_parcel_facts.sql<br/>one row per parcel<br/>transit time, late flag, cause]
    C --> D[03_kpis.sql<br/>5 KPI tables]
    D --> E[dashboard/<br/>static page on GitHub Pages]
```

1. **Generate** a realistic month of parcels and scan events, including the messy parts of a real feed: about 1% duplicate scans and scanners with wrong clocks.
2. **Clean** the feed: 4,243 duplicate scans removed, 1,376 wrong timestamps corrected by putting every scan back in journey order.
3. **Model** one row per parcel: transit time, time spent waiting at each hub, late or on time, and the main delay cause.
4. **Summarise** into KPI tables and export them as JSON.
5. **Show** the answer on a static page, republished automatically by GitHub Actions on every change.

## Project structure

```
generator/generate.py      synthetic parcels + scan events
sql/01_clean_scans.sql     dedupe, journey order, fix wrong clocks
sql/02_parcel_facts.sql    parcel-level facts and hub visits
sql/03_kpis.sql            KPI tables for the dashboard
run_pipeline.py            runs the SQL steps and exports dashboard/data/*.json
checks.py                  sanity checks on row counts and results
tests/test_pipeline.py     pytest data-quality tests for every step
dashboard/                 the live page (HTML + exported JSON)
```

## Run it yourself

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python generator/generate.py      # creates data/*.csv
python run_pipeline.py            # builds the tables, exports dashboard/data/*.json
python checks.py                  # verifies the results
pytest                            # data-quality tests (no duplicates, scans in time order, one row per parcel, dashboard JSON up to date)
cd dashboard && python -m http.server 8000   # open http://localhost:8000
```

The generator uses a fixed seed, so you get exactly the same numbers.

The same `pytest` suite runs on GitHub Actions for every push and pull request (`.github/workflows/tests.yml`), so a change that breaks a cleaning rule or leaves the dashboard JSON out of date fails the build.

## Dark mode

The dashboard follows your system theme.

![Dashboard in dark mode](docs/images/dashboard-dark.png)

---

The data is synthetic: it is generated to resemble an express network, not taken from any company.
