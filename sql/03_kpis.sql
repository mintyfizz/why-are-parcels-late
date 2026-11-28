-- Step 3: KPI tables for the dashboard
-- Input:  parcel_facts, hub_visits (from step 2)
-- Output: kpi_* tables, exported to dashboard/data/*.json by run_pipeline.py

-- Chart 1: on-time % per week
CREATE OR REPLACE TABLE kpi_weekly AS
SELECT strftime(pickup_week, '%Y-%m-%d')                  AS week_start,
       COUNT(*)                                           AS parcels,
       ROUND(100 * AVG(CASE WHEN is_late THEN 0 ELSE 1 END), 1) AS pct_on_time
FROM parcel_facts
GROUP BY pickup_week
ORDER BY pickup_week;

-- The headline: late % by pickup weekday
CREATE OR REPLACE TABLE kpi_weekday AS
SELECT pickup_weekday                                     AS weekday,
       COUNT(*)                                           AS parcels,
       ROUND(100 * AVG(is_late::INT), 1)                  AS pct_late
FROM parcel_facts
GROUP BY pickup_weekday, isodow(pickup_ts)
ORDER BY isodow(pickup_ts);

-- Chart 2: the 10 worst express routes
CREATE OR REPLACE TABLE kpi_routes AS
SELECT route,
       COUNT(*)                                           AS parcels,
       ROUND(100 * AVG(is_late::INT), 1)                  AS pct_late,
       ROUND(MEDIAN(transit_hours), 1)                    AS median_transit_hours
FROM parcel_facts
WHERE service = 'EXPRESS'
GROUP BY route
ORDER BY pct_late DESC, route  -- tie-break so the top 10 is the same on every run
LIMIT 10;

-- Chart 3: where parcels wait longest
CREATE OR REPLACE TABLE kpi_hub_dwell AS
SELECT hub,
       COUNT(*)                                           AS visits,
       ROUND(AVG(dwell_hours), 1)                         AS avg_dwell_hours,
       ROUND(QUANTILE_CONT(dwell_hours, 0.95), 1)         AS p95_dwell_hours
FROM hub_visits
GROUP BY hub
ORDER BY p95_dwell_hours DESC, hub;  -- AMS and BRU tie on p95

-- Chart 4: why late parcels were late
CREATE OR REPLACE TABLE kpi_delay_causes AS
SELECT delay_cause,
       COUNT(*)                                           AS late_parcels,
       ROUND(100 * COUNT(*) / SUM(COUNT(*)) OVER (), 1)   AS pct_of_late
FROM parcel_facts
WHERE is_late
GROUP BY delay_cause
ORDER BY late_parcels DESC;
