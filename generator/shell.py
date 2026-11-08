import duckdb
con = duckdb.connect("data/parcels.duckdb")
con.sql("SELECT COUNT(*) FROM raw_scans").show()                         # 428,544
con.sql("SELECT COUNT(*) FROM clean_scans").show()                       # 424,301 (4,243 duplicates removed)
con.sql("SELECT COUNT(*) FROM clean_scans WHERE step IS NULL").show()    # 0
con.sql("SELECT COUNT(*) FROM clean_scans WHERE ts_was_fixed").show() 
con.sql("SELECT COUNT(*), ROUND(AVG(is_late::INT)*100,1) AS pct_late FROM parcel_facts").show()
con.sql("SELECT delay_cause, COUNT(*) AS n FROM parcel_facts GROUP BY 1 ORDER BY 2 DESC").show()
con.sql("SELECT pickup_weekday, ROUND(AVG(is_late::INT)*100,1) AS pct_late FROM parcel_facts GROUP BY 1 ORDER BY 2 DESC").show()# about 1,400 wrong clocks fixed