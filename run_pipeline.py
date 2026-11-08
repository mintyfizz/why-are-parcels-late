"""Run the SQL files in order on the generated CSVs and export dashboard data.

TODO: load data/*.csv into DuckDB, run sql/*.sql in order,
export the KPI tables to dashboard/data/*.json
"""

from pathlib import Path

import duckdb

ROOT = Path(__file__).parent
SQL_DIR = ROOT / "sql"


def main() -> None:
    con = duckdb.connect(str(ROOT / "data" / "parcels.duckdb"))
    for sql_file in sorted(SQL_DIR.glob("*.sql")):
        print(f"Running {sql_file.name}")
        con.execute(sql_file.read_text())
    con.close()


if __name__ == "__main__":
    main()
