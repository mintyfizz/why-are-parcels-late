"""Generate a synthetic month of express parcels and their scan events.

Outputs:
    data/parcels.csv      one row per parcel (route, service, promised delivery)
    data/scan_events.csv  one row per scan (pickup, hub_in, hub_out, customs, out_for_delivery, delivered)

TODO (your turn):
    - build realistic routes between hubs (e.g. BRU, LEJ, EMA, CDG, AMS)
    - add delay causes: weather, customs hold, overloaded hub, missed connection
    - add data problems on purpose: duplicate scans, out-of-order timestamps
"""

import numpy as np
import pandas as pd

SEED = 42
N_PARCELS = 50_000
HUBS = ["BRU", "LEJ", "EMA", "CDG", "AMS"]


def main() -> None:
    rng = np.random.default_rng(SEED)
    # Start here.
    print(f"Generating {N_PARCELS} parcels across hubs {HUBS} (seed={SEED})")


if __name__ == "__main__":
    main()
