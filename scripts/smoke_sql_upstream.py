"""Exercise upstream SqlEngine on generated Parquet, without the UC server.

This is an isolated engine smoke test, NOT proof of UC authorization, MCP
transport, process-level time limits, or Vhin's application integration.
Run with the knowledge-demo environment; see docs/feasibility.md.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

UNITY_REVISION = "b71d00c6a4ce56a24d05c8c3d056de25d1f749cf"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unity-root", type=Path, required=True)
    args = parser.parse_args()
    root = args.unity_root.resolve()
    revision = subprocess.check_output(
        ["git", "-C", str(root), "rev-parse", "HEAD"], text=True
    ).strip()
    if revision != UNITY_REVISION:
        parser.error(f"expected Unity Ontology {UNITY_REVISION}, found {revision}")
    sys.path.insert(0, str(root / "examples/knowledge-demo/eval"))
    import duckdb
    from sql_tool import SqlEngine

    with TemporaryDirectory(prefix="vhin-sql-smoke-") as directory:
        fixture = Path(directory)
        orders = fixture / "orders"
        orders.mkdir()
        external = fixture / "external.csv"
        external.write_text("fixture\nnot_in_catalog\n", encoding="utf-8")
        with duckdb.connect() as connection:
            connection.execute(
                "COPY (SELECT * FROM (VALUES (1, 20), (2, 30), (3, 50)) "
                "t(id, amount)) TO ?",
                [str(orders / "sample.parquet")],
            )
        engine = SqlEngine.from_paths({"acme.sales.orders": orders})
        try:
            result = engine.query("SELECT sum(amount) AS total FROM acme.sales.orders")
            assert result.get("rows") == [[100]], result
            print("PASS: aggregation")
            for name, sql in (
                ("write", "DELETE FROM acme.sales.orders"),
                ("multiple statements", "SELECT 1; SELECT 2"),
                ("external CSV", f"SELECT * FROM read_csv_auto('{external}')"),
            ):
                result = engine.query(sql)
                assert "error" in result, (name, result)
                print(f"PASS: {name} denied")
            result = engine.query(
                "SELECT * FROM acme.sales.orders ORDER BY id", max_rows=2
            )
            assert result["row_count"] == 2 and result["truncated"] is True, result
            print("PASS: row limit")
        finally:
            engine.close()


if __name__ == "__main__":
    main()
