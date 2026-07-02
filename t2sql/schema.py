"""Introspects the SQLite schema: tables, columns/types, FKs, sample values."""

import sqlite3


def introspect(conn: sqlite3.Connection) -> dict:
    schema: dict = {}
    tables = [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")]
    for t in tables:
        cols = conn.execute(f"PRAGMA table_info({t})").fetchall()
        fks = conn.execute(f"PRAGMA foreign_key_list({t})").fetchall()
        # Sample values for low-cardinality text columns (disambiguation context)
        samples = {}
        for c in cols:
            if c[2] == "TEXT":
                vals = [r[0] for r in conn.execute(
                    f"SELECT DISTINCT {c[1]} FROM {t} LIMIT 5")]
                if len(vals) <= 5:
                    samples[c[1]] = vals
        schema[t] = {
            "columns": {c[1]: c[2] for c in cols},
            "foreign_keys": [{"column": fk[3], "references": f"{fk[2]}.{fk[4]}"} for fk in fks],
            "sample_values": samples,
        }
    return schema


if __name__ == "__main__":
    import json
    from data.seed import build_db
    print(json.dumps(introspect(build_db()), indent=2))
