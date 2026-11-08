"""Generate a synthetic month of express parcels and their scan events.

Outputs:
    data/parcels.csv      one row per parcel (route, service, pickup, promised delivery)
    data/scan_events.csv  one row per scan, like the raw feed a carrier's systems produce

The network:
    Parcels are picked up on weekday afternoons, sorted at the origin hub,
    flown overnight (via the central hub LEJ when neither end is LEJ),
    and delivered by courier the next morning.

Hidden problems (the analysis should rediscover these):
    1. LEJ_BACKLOG  - Monday-night congestion at the central hub (weekend backlog)
    2. CUSTOMS      - parcels to/from the UK hub (EMA) are sometimes held at customs
    3. WEATHER      - three days with storms that ground evening flights
    4. MISSED_CONNECTION - a small share of parcels miss their onward flight

Data quality problems (the cleaning step should fix these):
    - ~1% duplicate scans (the same scan sent twice)
    - ~0.5% scans with a wrong clock (timestamp shifted backwards)
"""

from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42
N_PARCELS = 50_000
MONTH_START = datetime(2026, 10, 1)
DAYS_IN_MONTH = 31

HUBS = ["BRU", "LEJ", "EMA", "CDG", "AMS"]
CENTRAL_HUB = "LEJ"  # parcels between two other hubs are sorted here
UK_HUB = "EMA"  # routes touching this hub go through customs

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def hours(x: float) -> timedelta:
    return timedelta(hours=float(x))


# ---------------------------------------------------------------------------
# Step 1: parcels
# ---------------------------------------------------------------------------
def make_parcels(rng: np.random.Generator, n: int) -> pd.DataFrame:
    origin = rng.choice(HUBS, size=n)
    dest = rng.choice(HUBS, size=n)

    # A parcel never goes from a hub to itself: re-draw until all differ.
    same = origin == dest
    while same.any():
        dest[same] = rng.choice(HUBS, size=same.sum())
        same = origin == dest

    service = rng.choice(["EXPRESS", "ECONOMY"], p=[0.7, 0.3], size=n)

    # Pickups only on weekdays, between 14:00 and 19:00.
    weekdays = [d for d in range(DAYS_IN_MONTH) if (MONTH_START + timedelta(days=d)).weekday() < 5]
    day = rng.choice(weekdays, size=n)
    minute = rng.integers(14 * 60, 19 * 60, size=n)
    pickup = pd.Timestamp(MONTH_START) + pd.to_timedelta(day, unit="D") + pd.to_timedelta(minute, unit="m")

    # EXPRESS: next day by 12:00 (= pickup day + 36h). ECONOMY: day + 2 by 18:00 (+66h).
    promise_hours = np.where(service == "EXPRESS", 36, 66)
    promised = pickup.normalize() + pd.to_timedelta(promise_hours, unit="h")

    return pd.DataFrame(
        {
            "parcel_id": [f"P{i:06d}" for i in range(n)],
            "origin_hub": origin,
            "dest_hub": dest,
            "service": service,
            "pickup_ts": pickup,
            "promised_ts": promised,
        }
    )


# ---------------------------------------------------------------------------
# Step 2: scan events, one parcel at a time
# ---------------------------------------------------------------------------
def make_events(rng: np.random.Generator, parcels: pd.DataFrame) -> pd.DataFrame:
    weather_days = set(int(d) for d in rng.choice(DAYS_IN_MONTH, size=3, replace=False))
    rows = []

    for p in parcels.itertuples(index=False):
        t = p.pickup_ts.to_pydatetime()
        pickup_day = (t - MONTH_START).days

        def scan(event: str, hub: str, ts: datetime, reason: str | None = None) -> None:
            rows.append((p.parcel_id, event, hub, ts, reason))

        # Pickup and origin hub
        scan("PICKUP", p.origin_hub, t)
        t += hours(rng.uniform(0.5, 1.5))
        scan("HUB_IN", p.origin_hub, t)
        t += hours(rng.uniform(1.0, 2.0))

        if pickup_day in weather_days:  # storm grounds the evening flights
            scan("EXCEPTION", p.origin_hub, t, "WEATHER")
            t += hours(rng.uniform(4, 9))
        scan("HUB_OUT", p.origin_hub, t)
        last_hub = p.origin_hub

        # Central hub sort (only when neither end is the central hub)
        if CENTRAL_HUB not in (p.origin_hub, p.dest_hub):
            t += hours(rng.uniform(1.0, 1.5))
            scan("HUB_IN", CENTRAL_HUB, t)
            dwell = rng.uniform(1.5, 2.5)
            if p.pickup_ts.weekday() == 0 and rng.random() < 0.7:  # Monday-night backlog
                dwell += rng.uniform(5, 10)
            t += hours(dwell)
            scan("HUB_OUT", CENTRAL_HUB, t)
            last_hub = CENTRAL_HUB

        # Onward flight to destination
        t += hours(rng.uniform(0.5, 1.0))
        if rng.random() < 0.03:
            scan("EXCEPTION", last_hub, t, "MISSED_CONNECTION")
            t += hours(rng.uniform(10, 14))
        t += hours(rng.uniform(1.0, 1.5))
        scan("HUB_IN", p.dest_hub, t)

        # Customs for UK routes
        if UK_HUB in (p.origin_hub, p.dest_hub) and rng.random() < 0.15:
            scan("CUSTOMS_HOLD", p.dest_hub, t + hours(0.25), "CUSTOMS")
            t += hours(rng.uniform(18, 30))
            scan("CUSTOMS_RELEASE", p.dest_hub, t)

        t += hours(rng.uniform(0.5, 1.0))
        scan("HUB_OUT", p.dest_hub, t)

        # Couriers leave between 07:00 and 08:30; anything later waits for tomorrow.
        courier = t.replace(hour=7, minute=0, second=0, microsecond=0) + hours(rng.uniform(0, 1.5))
        if courier < t:
            courier += timedelta(days=1)
        scan("OUT_FOR_DELIVERY", p.dest_hub, courier)
        scan("DELIVERED", p.dest_hub, courier + hours(rng.uniform(0.5, 4.0)))

    events = pd.DataFrame(rows, columns=["parcel_id", "event_type", "hub", "event_ts", "reason_code"])
    events["event_ts"] = events["event_ts"].dt.floor("s")
    return events


# ---------------------------------------------------------------------------
# Step 3: make the data messy, like a real feed
# ---------------------------------------------------------------------------
def add_data_problems(rng: np.random.Generator, events: pd.DataFrame) -> pd.DataFrame:
    # ~1% duplicate scans
    dupes = events.sample(frac=0.01, random_state=SEED)

    # ~0.5% scans with a wrong device clock (1-3 hours too early)
    events = events.copy()
    skewed = events.sample(frac=0.005, random_state=SEED + 1).index
    shift = pd.to_timedelta(rng.uniform(1, 3, size=len(skewed)), unit="h").floor("s")
    events.loc[skewed, "event_ts"] = events.loc[skewed, "event_ts"] - shift

    messy = pd.concat([events, dupes], ignore_index=True)
    messy = messy.sample(frac=1, random_state=SEED + 2).reset_index(drop=True)  # feeds arrive unordered
    messy.insert(0, "scan_id", [f"S{i:07d}" for i in range(len(messy))])
    return messy


def main() -> None:
    rng = np.random.default_rng(SEED) # initialize the random number generator with the seed
    DATA_DIR.mkdir(exist_ok=True) # create the data directory if it doesn't exist

    parcels = make_parcels(rng, N_PARCELS)
    events = make_events(rng, parcels)
    events = add_data_problems(rng, events)

    parcels.to_csv(DATA_DIR / "parcels.csv", index=False)
    events.to_csv(DATA_DIR / "scan_events.csv", index=False)

    # Quick sanity check (on the messy data, so only a rough number)
    delivered = events[events["event_type"] == "DELIVERED"].drop_duplicates("parcel_id")
    merged = delivered.merge(parcels, on="parcel_id")
    late_share = (merged["event_ts"] > merged["promised_ts"]).mean()

    print(f"parcels:     {len(parcels):>9,}")
    print(f"scan events: {len(events):>9,}")
    print(f"late (rough): {late_share:.1%}")
    print(f"written to {DATA_DIR}")


if __name__ == "__main__":
    main()
