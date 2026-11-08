import duckdb
con = duckdb.connect("data/parcels.duckdb")
con.sql("SELECT COUNT(*) FROM raw_scans").show()                         # 428,544
con.sql("SELECT COUNT(*) FROM clean_scans").show()                       # 424,301 (4,243 duplicates removed)
con.sql("SELECT COUNT(*) FROM clean_scans WHERE step IS NULL").show()    # 0
con.sql("SELECT COUNT(*) FROM clean_scans WHERE ts_was_fixed").show()    # about 1,400 wrong clocks fixed