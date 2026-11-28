"""Data-quality tests for the pipeline.

Builds every table in an in-memory DuckDB database from data/*.csv
(running the generator first if the CSVs are missing), then checks that
the cleaning, modelling and KPI steps hold the rules they promise.

Run with:  pytest
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = ROOT / "sql"
DATA_DIR = ROOT / "data"
EXPORT_DIR = ROOT / "dashboard" / "data"


@pytest.fixture(scope="session")
def con():
    if not (DATA_DIR / "parcels.csv").exists() or not (DATA_DIR / "scan_events.csv").exists():
        subprocess.run([sys.executable, str(ROOT / "generator" / "generate.py")], check=True)

    db = duckdb.connect()  # in memory: the tests never touch data/parcels.duckdb
    cwd = os.getcwd()
    os.chdir(ROOT)  # the SQL files read data/*.csv relative to the repo root
    try:
        for sql_file in sorted(SQL_DIR.glob("*.sql")):
            db.execute(sql_file.read_text())
    finally:
        os.chdir(cwd)
    yield db
    db.close()


def scalar(con, query: str):
    return con.execute(query).fetchall()[0][0]


# --- Step 1: clean_scans -------------------------------------------------


def test_duplicates_removed(con):
    assert scalar(con, "SELECT COUNT(*) FROM clean_scans") < scalar(con, "SELECT COUNT(*) FROM raw_scans")
    dupes = scalar(
        con,
        """
        SELECT COUNT(*) FROM (
            SELECT parcel_id, event_type, hub, reason_code
            FROM clean_scans
            GROUP BY ALL
            HAVING COUNT(*) > 1
        )
        """,
    )
    assert dupes == 0


def test_every_scan_has_a_journey_step(con):
    assert scalar(con, "SELECT COUNT(*) FROM clean_scans WHERE step IS NULL") == 0


def test_scans_never_go_back_in_time(con):
    backwards = scalar(
        con,
        """
        SELECT COUNT(*) FROM (
            SELECT event_ts < LAG(event_ts) OVER (PARTITION BY parcel_id ORDER BY step) AS backwards
            FROM clean_scans
        )
        WHERE backwards
        """,
    )
    assert backwards == 0


def test_no_scan_before_pickup(con):
    early = scalar(
        con,
        """
        SELECT COUNT(*)
        FROM clean_scans s JOIN parcels p USING (parcel_id)
        WHERE s.event_ts < p.pickup_ts
        """,
    )
    assert early == 0


def test_every_parcel_picked_up_and_delivered_once(con):
    bad = scalar(
        con,
        """
        SELECT COUNT(*) FROM (
            SELECT parcel_id,
                   COUNT(*) FILTER (WHERE event_type = 'PICKUP')    AS pickups,
                   COUNT(*) FILTER (WHERE event_type = 'DELIVERED') AS deliveries
            FROM clean_scans
            GROUP BY parcel_id
        )
        WHERE pickups <> 1 OR deliveries <> 1
        """,
    )
    assert bad == 0


# --- Step 2: hub_visits and parcel_facts ---------------------------------


def test_one_fact_row_per_parcel(con):
    assert scalar(con, "SELECT COUNT(*) FROM parcel_facts") == scalar(con, "SELECT COUNT(*) FROM parcels")
    assert scalar(con, "SELECT COUNT(DISTINCT parcel_id) FROM parcel_facts") == scalar(
        con, "SELECT COUNT(*) FROM parcel_facts"
    )


def test_hub_dwell_is_complete_and_positive(con):
    assert scalar(con, "SELECT COUNT(*) FROM hub_visits WHERE dwell_hours IS NULL OR dwell_hours < 0") == 0


def test_transit_time_is_positive(con):
    assert scalar(con, "SELECT COUNT(*) FROM parcel_facts WHERE transit_hours IS NULL OR transit_hours <= 0") == 0


def test_late_flag_matches_hours_late_and_cause(con):
    inconsistent = scalar(
        con,
        """
        SELECT COUNT(*) FROM parcel_facts
        WHERE is_late <> (hours_late > 0)
           OR is_late = (delay_cause = 'ON_TIME')
        """,
    )
    assert inconsistent == 0


def test_delay_causes_are_known(con):
    causes = {row[0] for row in con.execute("SELECT DISTINCT delay_cause FROM parcel_facts").fetchall()}
    assert causes <= {"ON_TIME", "CUSTOMS", "WEATHER", "MISSED_CONNECTION", "HUB_CONGESTION", "OTHER"}


# --- Step 3: KPI tables and the dashboard export -------------------------


def test_delay_cause_shares_add_up_to_100(con):
    total = scalar(con, "SELECT SUM(pct_of_late) FROM kpi_delay_causes")
    assert total == pytest.approx(100, abs=0.5)  # each share is rounded to 0.1


def test_weekly_parcels_add_up_to_total(con):
    assert scalar(con, "SELECT SUM(parcels) FROM kpi_weekly") == scalar(con, "SELECT COUNT(*) FROM parcel_facts")


@pytest.mark.parametrize(
    "table", ["kpi_weekly", "kpi_weekday", "kpi_routes", "kpi_hub_dwell", "kpi_delay_causes"]
)
def test_dashboard_json_is_up_to_date(con, table):
    """The committed dashboard data must match what the pipeline builds now."""
    exported = json.loads((EXPORT_DIR / f"{table}.json").read_text())
    fresh = json.loads(con.sql(f"SELECT * FROM {table}").df().to_json(orient="records"))
    assert exported == fresh, f"dashboard/data/{table}.json is stale: rerun python run_pipeline.py"
