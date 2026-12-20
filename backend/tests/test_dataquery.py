import io
import pandas as pd
import pytest
from fastapi.testclient import TestClient

import main as app_main
from ai_engine import AIEngine
from data_manager import DataManager, validate_readonly_sql


# ---------------------------------------------------------------------------
# SQL Read-Only Safety Guard
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM orders LIMIT 10",
        "SELECT count(*) FROM orders;",
        "WITH cte AS (SELECT 1 AS a) SELECT * FROM cte",
        "SELECT 'DROP TABLE users' AS note FROM orders",
        "DESCRIBE orders",
    ],
)
def test_validate_readonly_allows_safe_sql(sql):
    cleaned = validate_readonly_sql(sql)
    assert cleaned.upper().startswith(("SELECT", "WITH", "DESCRIBE"))


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE orders",
        "DELETE FROM orders WHERE id = 1",
        "INSERT INTO orders VALUES (1)",
        "SELECT * FROM orders; DROP TABLE orders",
        "ATTACH 'evil.db' AS e",
        "COPY orders TO '/tmp/out.csv'",
        "CREATE TABLE hack (id INT)",
        "   ",
    ],
)
def test_validate_readonly_blocks_unsafe_sql(sql):
    with pytest.raises(ValueError):
        validate_readonly_sql(sql)


# ---------------------------------------------------------------------------
# DataManager: Materialization, Collision Safety, Multi-Table Relationships
# ---------------------------------------------------------------------------
def test_materialization_and_relationships(tmp_path):
    dm = DataManager(str(tmp_path))
    sid = dm.create_session()
    try:
        customers_csv = tmp_path / "customers.csv"
        orders_csv = tmp_path / "orders.csv"
        customers_csv.write_text("id,name,region\n1,Alice,West\n2,Bob,East\n")
        orders_csv.write_text("id,customer_id,amount,order_date\n10,1,250.5,2024-01-10\n11,2,400.0,2025-03-05\n")

        t1 = dm.load_file_from_path(sid, customers_csv, "customers.csv")
        t2 = dm.load_file_from_path(sid, orders_csv, "orders.csv")
        # Upload same name again -> collision-safe suffix
        t3 = dm.load_file_from_path(sid, customers_csv, "customers.csv")

        assert "customers" in t1
        assert "orders" in t2
        assert "customers_2" in t3

        schema = dm.get_schema(sid)
        assert schema["customers"]["row_count"] == 2
        assert schema["orders"]["row_count"] == 2

        rels = dm.detect_relationships(sid, schema)
        assert any(
            r["left_table"] == "orders"
            and r["left_column"] == "customer_id"
            and r["right_table"] == "customers"
            and r["right_column"] == "id"
            for r in rels
        )

        # Delete duplicate table
        dm.delete_table(sid, "customers_2")
        assert "customers_2" not in dm.get_schema(sid)
    finally:
        dm.cleanup_all_sessions()


def test_excel_multisheet_ingestion(tmp_path):
    dm = DataManager(str(tmp_path))
    sid = dm.create_session()
    try:
        xlsx_path = tmp_path / "multi.xlsx"
        with pd.ExcelWriter(xlsx_path) as writer:
            pd.DataFrame({"id": [1, 2], "val": [10, 20]}).to_excel(writer, sheet_name="Sheet One", index=False)
            pd.DataFrame({"id": [1, 2], "label": ["a", "b"]}).to_excel(writer, sheet_name="Sheet Two", index=False)

        tables = dm.load_file_from_path(sid, xlsx_path, "multi.xlsx")
        assert "sheet_one" in tables
        assert "sheet_two" in tables
        rows = dm.execute_query(sid, 'SELECT SUM("val") AS s FROM "sheet_one"')
        assert rows[0]["s"] == 30
    finally:
        dm.cleanup_all_sessions()


# ---------------------------------------------------------------------------
# AI Engine: Schema-Aware NL2SQL + Multi-Table JOIN + Value Matching
# ---------------------------------------------------------------------------
def test_nl2sql_rules_and_joins(tmp_path):
    dm = DataManager(str(tmp_path))
    ai = AIEngine()
    ai.ollama_available = False  # force deterministic test of rules
    ai.model_loaded = False

    sid = dm.create_session()
    try:
        c_csv = tmp_path / "customers.csv"
        o_csv = tmp_path / "orders.csv"
        c_csv.write_text("id,name,region\n1,Alice,West\n2,Bob,East\n3,Cara,West\n")
        o_csv.write_text("id,customer_id,revenue,order_date\n1,1,100,2023-05-01\n2,2,500,2024-06-01\n3,3,300,2024-07-01\n")
        dm.load_file_from_path(sid, c_csv, "customers.csv")
        dm.load_file_from_path(sid, o_csv, "orders.csv")

        schema = dm.get_schema(sid)
        rels = dm.detect_relationships(sid, schema)
        conn = dm.get_connection(sid)

        # Scalar avg
        res = ai.generate_sql_detailed(schema, "average revenue in orders", rels, conn, lambda s: dm.explain_sql(sid, s))
        rows = dm.execute_query(sid, res.sql)
        assert rows[0]["avg_revenue"] == 300.0

        # Data-grounded categorical filter (no hardcoded department names!)
        res_west = ai.generate_sql_detailed(schema, "show customers in West", rels, conn, lambda s: dm.explain_sql(sid, s))
        rows_west = dm.execute_query(sid, res_west.sql)
        assert len(rows_west) == 2

        # Multi-table JOIN
        res_join = ai.generate_sql_detailed(schema, "join orders and customers", rels, conn, lambda s: dm.explain_sql(sid, s))
        assert "INNER JOIN" in res_join.sql.upper()
        joined = dm.execute_query(sid, res_join.sql)
        assert len(joined) == 3

        # Top N
        res_top = ai.generate_sql_detailed(schema, "top 2 orders by revenue", rels, conn, lambda s: dm.explain_sql(sid, s))
        top_rows = dm.execute_query(sid, res_top.sql)
        assert len(top_rows) == 2
        assert top_rows[0]["revenue"] == 500
    finally:
        dm.cleanup_all_sessions()


# ---------------------------------------------------------------------------
# FastAPI End-to-End API Tests
# ---------------------------------------------------------------------------
def test_api_end_to_end():
    with TestClient(app_main.app) as client:
        h = client.get("/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"

        es = client.get("/engine/status")
        assert es.status_code == 200
        assert es.json()["rules"]["available"] is True

        sid = client.post("/sessions").json()["session_id"]

        csv_bytes = io.BytesIO(b"id,department,salary\n1,Ops,90000\n2,Ops,110000\n3,Eng,130000\n")
        up = client.post(
            f"/sessions/{sid}/upload",
            files={"file": ("staff.csv", csv_bytes, "text/csv")},
        )
        assert up.status_code == 200
        assert "staff" in up.json()["tables"]

        # Schema GET + PUT override persistence
        sch = client.get(f"/sessions/{sid}/schema")
        assert sch.status_code == 200
        assert sch.json()["success"] is True

        put = client.put(
            f"/sessions/{sid}/schema",
            json={"schema_overrides": {"staff": {"columns": {"salary": {"semantic_type": "numeric", "description": "Annual Pay"}}}}},
        )
        assert put.status_code == 200
        sch2 = client.get(f"/sessions/{sid}/schema").json()["data_schema"]
        sal_col = next(c for c in sch2["staff"]["columns"] if c["name"] == "salary")
        assert sal_col["description"] == "Annual Pay"

        # NL query
        q = client.post(
            f"/sessions/{sid}/query",
            json={"session_id": sid, "query": "total salary by department"},
        )
        assert q.status_code == 200
        body = q.json()
        assert body["success"] is True
        assert body["row_count"] == 2

        # Direct SQL blocked for DROP
        bad = client.post(f"/sessions/{sid}/sql", json={"sql": "DROP TABLE staff"})
        assert bad.json()["success"] is False

        # Direct SQL allowed for SELECT
        good = client.post(f"/sessions/{sid}/sql", json={"sql": 'SELECT COUNT(*) AS n FROM "staff"'})
        assert good.json()["success"] is True
        assert good.json()["data"][0]["n"] == 3

        assert client.delete(f"/sessions/{sid}").status_code == 200
