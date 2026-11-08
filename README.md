# Why are parcels late?

A small analysis of an express delivery network: **where delays happen, and what causes them.**

> **Key finding:** _coming soon — one sentence with the main result goes here._

**Live dashboard:** _coming soon (GitHub Pages)_

## The question

An express network promises next-day delivery. Some parcels miss that promise.
This project traces every parcel through its scan events (pickup → hub → customs → delivery)
to find which routes, hubs and causes are responsible for late deliveries.

## How it works

1. **Generate** a realistic month of parcels and scan events (`generator/`)
2. **Clean and model** the data with SQL: deduplicate scans, compute transit times, flag late parcels (`sql/`)
3. **Show** the answer on a simple public page with four charts (`dashboard/`)

## Charts

- On-time delivery % per week
- Slowest routes
- Where parcels wait longest (hub dwell time)
- Top causes of delay

## Run it yourself

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python generator/generate.py      # creates data/*.csv
python run_pipeline.py            # builds the tables and exports dashboard/data/*.json
open dashboard/index.html
```

The data is synthetic: it is generated to resemble an express network, not taken from any company.
