-- Step 2: one row per parcel (and one row per hub visit)
-- Input:  parcels, clean_scans (from step 1)
-- Output: hub_visits, parcel_facts

-- 2a. How long did each parcel wait at each hub?
CREATE OR REPLACE TABLE hub_visits AS
WITH visits AS (
    SELECT parcel_id,
           hub,
           MAX(CASE WHEN event_type = 'HUB_IN'  THEN event_ts END) AS hub_in_ts,
           MAX(CASE WHEN event_type = 'HUB_OUT' THEN event_ts END) AS hub_out_ts
    FROM clean_scans
    WHERE event_type IN ('HUB_IN', 'HUB_OUT')
    GROUP BY parcel_id, hub
)
SELECT *,
       date_diff('minute', hub_in_ts, hub_out_ts) / 60.0 AS dwell_hours
FROM visits;

-- 2b. One row per parcel: the key moments of its journey
CREATE OR REPLACE TABLE parcel_facts AS
WITH journey AS (
    SELECT parcel_id,
           MAX(CASE WHEN step = 5  THEN event_ts END) AS central_in_ts,
           MAX(CASE WHEN step = 6  THEN event_ts END) AS central_out_ts,
           MAX(CASE WHEN step = 9  THEN event_ts END) AS customs_hold_ts,
           MAX(CASE WHEN step = 10 THEN event_ts END) AS customs_release_ts,
           MAX(CASE WHEN step = 13 THEN event_ts END) AS delivered_ts,
           COALESCE(BOOL_OR(reason_code = 'WEATHER'), FALSE)           AS had_weather,
           COALESCE(BOOL_OR(reason_code = 'MISSED_CONNECTION'), FALSE) AS had_missed_connection
    FROM clean_scans
    GROUP BY parcel_id
),
facts AS (
    SELECT p.parcel_id,
           p.origin_hub,
           p.dest_hub,
           p.origin_hub || ' → ' || p.dest_hub                                AS route,
           p.service,
           p.pickup_ts,
           p.promised_ts,
           j.delivered_ts,
           dayname(p.pickup_ts)                                               AS pickup_weekday,
           date_trunc('week', p.pickup_ts)                                    AS pickup_week,
           j.central_in_ts IS NOT NULL                                        AS via_central_hub,
           j.customs_hold_ts IS NOT NULL                                      AS had_customs_hold,
           j.had_weather,
           j.had_missed_connection,
           date_diff('minute', p.pickup_ts, j.delivered_ts) / 60.0            AS transit_hours,
           date_diff('minute', j.central_in_ts, j.central_out_ts) / 60.0      AS central_dwell_hours,
           date_diff('minute', j.customs_hold_ts, j.customs_release_ts) / 60.0 AS customs_hours,
           j.delivered_ts > p.promised_ts                                     AS is_late,
           -- seconds, not minutes: a parcel a few seconds late is late, so hours_late must be > 0
           GREATEST(date_diff('second', p.promised_ts, j.delivered_ts), 0) / 3600.0 AS hours_late
    FROM parcels p
    JOIN journey j USING (parcel_id)
)
-- 2c. Why was it late? (first matching cause wins)
SELECT *,
       CASE
           WHEN NOT is_late             THEN 'ON_TIME'
           WHEN had_customs_hold        THEN 'CUSTOMS'
           WHEN had_weather             THEN 'WEATHER'
           WHEN had_missed_connection   THEN 'MISSED_CONNECTION'
           WHEN central_dwell_hours > 4 THEN 'HUB_CONGESTION'
           ELSE 'OTHER'
       END AS delay_cause
FROM facts;