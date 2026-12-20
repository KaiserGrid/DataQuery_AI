from unittest.mock import MagicMock, patch

import io
import pandas as pd
import pytest

from ai_engine import AIEngine
from app import create_app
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
# DataManager: Materialization, Collision Safety, Relationships & Excel
# ---------------------------------------------------------------------------
def test_materialization_and_relationships(tmp_path):
    dm = DataManager(tmp_path)
    sid = dm.create_session()
    try:
        c_csv = tmp_path / "customers.csv"
        o_csv = tmp_path / "orders.csv"
        c_csv.write_text("id,name,region\n1,Alice,West\n2,Bob,East\n")
        o_csv.write_text("id,customer_id,amount,order_date\n10,1,250.5,2024-01-10\n11,2,400.0,2025-03-05\n")

        assert "customers" in dm.load_file_from_path(sid, c_csv, "customers.csv")
        assert "orders" in dm.load_file_from_path(sid, o_csv, "orders.csv")
        assert "customers_2" in dm.load_file_from_path(sid, c_csv, "customers.csv")

        schema = dm.get_schema(sid)
        assert schema["customers"]["row_count"] == 2
        rels = dm.detect_relationships(schema)
        assert any(
            r["left_table"] == "orders" and r["right_table"] == "customers"
            for r in rels
        )
        dm.delete_table(sid, "customers_2")
        assert "customers_2" not in dm.get_schema(sid)
    finally:
        dm.cleanup_all_sessions()


def test_excel_multisheet_ingestion(tmp_path):
    dm = DataManager(tmp_path)
    sid = dm.create_session()
    try:
        xlsx_path = tmp_path / "multi.xlsx"
        with pd.ExcelWriter(xlsx_path) as writer:
            pd.DataFrame({"id": [1, 2], "val": [10, 20]}).to_excel(writer, sheet_name="Sheet One", index=False)
            pd.DataFrame({"id": [1, 2], "label": ["a", "b"]}).to_excel(writer, sheet_name="Sheet Two", index=False)
        tables = dm.load_file_from_path(sid, xlsx_path, "multi.xlsx")
        assert {"sheet_one", "sheet_two"}.issubset(tables.keys())
        rows = dm.execute_query(sid, 'SELECT SUM("val") AS s FROM "sheet_one"')
        assert rows[0]["s"] == 30
    finally:
        dm.cleanup_all_sessions()


# ---------------------------------------------------------------------------
# Universal AI Provider Config (API Key Masking + Retry + Fallback)
# ---------------------------------------------------------------------------
def test_provider_config_and_key_masking(tmp_path):
    cfg_path = tmp_path / "config" / "provider.json"
    ai = AIEngine(cfg_path)
    assert ai.config.provider == "rules"

    ai.save_config(
        {
            "provider": "vllm",
            "base_url": "http://127.0.0.1:8001/v1",
            "model": "Qwen/Qwen2.5-Coder-7B",
            "api_key": "sk-super-secret-1234",
        }
    )
    pub = ai.get_status()["config"]
    assert pub["provider"] == "vllm"
    assert pub["has_api_key"] is True
    assert "sk-super-secret" not in pub["api_key_masked"]
    assert pub["api_key_masked"].endswith("1234")

    # Reload persists config from disk
    ai2 = AIEngine(cfg_path)
    assert ai2.config.api_key == "sk-super-secret-1234"

    # Saving without api_key preserves saved key; clear_api_key removes it
    ai2.save_config({"provider": "vllm", "base_url": "http://127.0.0.1:8001/v1", "model": "other"})
    assert ai2.config.api_key == "sk-super-secret-1234"
    ai2.save_config({"provider": "rules", "clear_api_key": True})
    assert ai2.config.api_key == ""


def test_openai_compatible_provider_with_retry(tmp_path):
    dm = DataManager(tmp_path)
    sid = dm.create_session()
    ai = AIEngine(tmp_path / "provider.json")
    ai.save_config(
        {
            "provider": "llamacpp",
            "base_url": "http://127.0.0.1:8080/v1",
            "model": "local-sql",
        }
    )

    try:
        csv_p = tmp_path / "sales.csv"
        csv_p.write_text("region,revenue\nWest,100\nEast,250\n")
        dm.load_file_from_path(sid, csv_p, "sales.csv")
        schema = dm.get_schema(sid)

        # First call returns invalid column -> EXPLAIN fails -> retry returns valid SQL
        bad_resp = MagicMock()
        bad_resp.raise_for_status = MagicMock()
        bad_resp.json.return_value = {
            "choices": [{"message": {"content": '```sql\nSELECT "bad_col" FROM "sales"\n```'}}]
        }
        good_resp = MagicMock()
        good_resp.raise_for_status = MagicMock()
        good_resp.json.return_value = {
            "choices": [{"message": {"content": '```sql\nSELECT SUM("revenue") AS total FROM "sales"\n```'}}]
        }

        with patch("ai_engine.requests.post", side_effect=[bad_resp, good_resp]):
            res = ai.generate_sql_detailed(
                schema, "total revenue", validator=lambda s: dm.explain_sql(sid, s)
            )
            assert res.provider == "llamacpp:local-sql"
            assert "repaired" in res.explanation
            rows = dm.execute_query(sid, res.sql)
            assert rows[0]["total"] == 350
    finally:
        dm.cleanup_all_sessions()


# ---------------------------------------------------------------------------
# Flask End-to-End API & UI Tests
# ---------------------------------------------------------------------------
def test_flask_app_end_to_end(tmp_path):
    app = create_app(
        storage_path=tmp_path / "sessions",
        provider_config_path=tmp_path / "config" / "provider.json",
    )
    app.config["TESTING"] = True

    with app.test_client() as client:
        # UI renders cleanly
        page = client.get("/")
        assert page.status_code == 200
        assert b"DataQuery AI" in page.data

        # Health & provider endpoints
        assert client.get("/health").json["status"] == "ok"
        prov = client.get("/api/provider").json
        assert prov["success"] is True
        assert set(["rules", "ollama", "llamacpp", "vllm", "openai_compatible"]).issubset(
            prov["presets"].keys()
        )

        # Create session & upload CSV
        sid = client.post("/api/sessions").json["session_id"]
        up = client.post(
            f"/api/sessions/{sid}/upload",
            data={"files": (io.BytesIO(b"id,dept,salary\n1,Ops,90000\n2,Ops,110000\n3,Eng,130000\n"), "staff.csv")},
            content_type="multipart/form-data",
        )
        assert up.status_code == 200
        assert "staff" in up.json["tables"]

        # Schema GET + PUT override
        assert client.get(f"/api/sessions/{sid}/schema").json["success"] is True
        client.put(
            f"/api/sessions/{sid}/schema",
            json={"schema_overrides": {"staff": {"columns": {"salary": {"semantic_type": "numeric", "description": "Annual Pay"}}}}},
        )
        sch = client.get(f"/api/sessions/{sid}/schema").json["schema"]
        sal_col = next(c for c in sch["staff"]["columns"] if c["name"] == "salary")
        assert sal_col["description"] == "Annual Pay"

        # NL query via built-in DuckDB rules
        q = client.post(f"/api/sessions/{sid}/query", json={"query": "total salary by dept"})
        assert q.status_code == 200
        assert q.json["success"] is True
        assert q.json["row_count"] == 2

        # Direct SQL security guard
        bad = client.post(f"/api/sessions/{sid}/sql", json={"sql": "DROP TABLE staff"})
        assert bad.status_code == 400
        assert bad.json["success"] is False

        good = client.post(f"/api/sessions/{sid}/sql", json={"sql": 'SELECT COUNT(*) AS n FROM "staff"'})
        assert good.status_code == 200
        assert good.json["data"][0]["n"] == 3

        # Cleanup
        assert client.delete(f"/api/sessions/{sid}").status_code == 200
