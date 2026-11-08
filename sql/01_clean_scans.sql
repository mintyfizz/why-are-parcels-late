-- Step 1: clean the raw scan feed
-- Input:  data/parcels.csv, data/scan_events.csv (messy)
-- Output: table clean_scans (one correct scan per step, in journey order)

-- 1a. Load the raw files
CREATE OR REPLACE TABLE parcels AS
SELECT * FROM read_csv_auto('data/parcels.csv');

CREATE OR REPLACE TABLE raw_scans AS
SELECT * FROM read_csv_auto('data/scan_events.csv');

-- 1b. Remove duplicate scans
--     A parcel can only be scanned once per event, hub and reason.
--     If there are copies, keep the latest timestamp (a wrong clock is always too early).
CREATE OR REPLACE TABLE deduped_scans AS
SELECT * EXCLUDE (rn)
FROM (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY parcel_id, event_type, hub, reason_code
               ORDER BY event_ts DESC
           ) AS rn
    FROM raw_scans
)
WHERE rn = 1;

-- 1c. Give every scan its place in the journey (1 = pickup ... 13 = delivered)
CREATE OR REPLACE TABLE ordered_scans AS
SELECT s.*,
       p.pickup_ts,
       CASE
           WHEN s.event_type = 'PICKUP'                                              THEN 1
           WHEN s.event_type = 'HUB_IN'  AND s.hub = p.origin_hub                    THEN 2
           WHEN s.reason_code = 'WEATHER'                                            THEN 3
           WHEN s.event_type = 'HUB_OUT' AND s.hub = p.origin_hub                    THEN 4
           WHEN s.event_type = 'HUB_IN'  AND s.hub NOT IN (p.origin_hub, p.dest_hub) THEN 5
           WHEN s.event_type = 'HUB_OUT' AND s.hub NOT IN (p.origin_hub, p.dest_hub) THEN 6
           WHEN s.reason_code = 'MISSED_CONNECTION'                                  THEN 7
           WHEN s.event_type = 'HUB_IN'  AND s.hub = p.dest_hub                      THEN 8
           WHEN s.event_type = 'CUSTOMS_HOLD'                                        THEN 9
           WHEN s.event_type = 'CUSTOMS_RELEASE'                                     THEN 10
           WHEN s.event_type = 'HUB_OUT' AND s.hub = p.dest_hub                      THEN 11
           WHEN s.event_type = 'OUT_FOR_DELIVERY'                                    THEN 12
           WHEN s.event_type = 'DELIVERED'                                           THEN 13
       END AS step
FROM deduped_scans s
JOIN parcels p USING (parcel_id);

-- 1d. Fix wrong clocks
--     A scan can't happen before the step before it, or before pickup.
--     So each scan's time = the latest time seen so far in the journey.
CREATE OR REPLACE TABLE clean_scans AS
WITH fixed AS (
    SELECT *,
           GREATEST(
               MAX(event_ts) OVER (
                   PARTITION BY parcel_id
                   ORDER BY step
                   ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW
               ),
               pickup_ts
           ) AS fixed_ts
    FROM ordered_scans
)
SELECT scan_id,
       parcel_id,
       step,
       event_type,
       hub,
       reason_code,
       fixed_ts             AS event_ts,
       fixed_ts <> event_ts AS ts_was_fixed
FROM fixed;