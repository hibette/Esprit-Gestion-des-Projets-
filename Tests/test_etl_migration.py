import unittest
import sqlite3
import tempfile
import os
from datetime import datetime, date
from scripts.migrate_sqlite_to_postgres import (
    parse_date,
    parse_datetime,
    parse_boolean,
    transform_rows,
    extract_table_data,
    resolve_postgres_url,
    run_migration
)

class TestETLMigration(unittest.TestCase):
    def test_parse_boolean(self):
        self.assertTrue(parse_boolean(1))
        self.assertTrue(parse_boolean("1"))
        self.assertTrue(parse_boolean("true"))
        self.assertTrue(parse_boolean("True"))
        self.assertTrue(parse_boolean("yes"))
        self.assertFalse(parse_boolean(0))
        self.assertFalse(parse_boolean("0"))
        self.assertFalse(parse_boolean("false"))
        self.assertFalse(parse_boolean("no"))
        self.assertIsNone(parse_boolean(None))

    def test_parse_date(self):
        d1 = parse_date("2025-06-15")
        self.assertEqual(d1, date(2025, 6, 15))
        d2 = parse_date("15/06/2025")
        self.assertEqual(d2, date(2025, 6, 15))
        self.assertIsNone(parse_date(None))
        self.assertIsNone(parse_date(""))

    def test_parse_datetime(self):
        dt1 = parse_datetime("2025-06-15 14:30:00")
        self.assertEqual(dt1, datetime(2025, 6, 15, 14, 30, 0))
        dt2 = parse_datetime("2025-06-15T14:30:00.123456")
        self.assertEqual(dt2, datetime(2025, 6, 15, 14, 30, 0, 123456))
        self.assertIsNone(parse_datetime(None))

    def test_transform_rows(self):
        rows = [
            {
                "id": 1,
                "username": "stagiaire1",
                "is_verified": 1,
                "created_at": "2025-01-10 09:00:00"
            },
            {
                "id": 2,
                "username": "stagiaire2",
                "is_verified": 0,
                "created_at": "2025-01-12 11:15:00"
            }
        ]
        transformed = transform_rows("user", rows)
        self.assertEqual(len(transformed), 2)
        self.assertTrue(transformed[0]["is_verified"])
        self.assertFalse(transformed[1]["is_verified"])
        self.assertIsInstance(transformed[0]["created_at"], datetime)
        self.assertEqual(transformed[0]["created_at"], datetime(2025, 1, 10, 9, 0, 0))

    def test_dry_run_with_temporary_sqlite(self):
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
            temp_db_path = tf.name

        try:
            conn = sqlite3.connect(temp_db_path)
            cur = conn.cursor()
            cur.execute("""
                CREATE TABLE user (
                    id INTEGER PRIMARY KEY,
                    username TEXT,
                    email TEXT,
                    password TEXT,
                    role TEXT,
                    is_verified INTEGER,
                    created_at TEXT
                )
            """)
            cur.execute("""
                INSERT INTO user (id, username, email, password, role, is_verified, created_at)
                VALUES (1, 'alice', 'alice@esprit.tn', 'hash123', 'stagiaire', 1, '2025-02-01 10:00:00')
            """)
            conn.commit()
            conn.close()

            # Test dry-run
            success = run_migration(
                sqlite_path=temp_db_path,
                postgres_url="postgresql://fake:fake@localhost:5432/fake",
                dry_run=True
            )
            self.assertTrue(success)
        finally:
            if os.path.exists(temp_db_path):
                os.remove(temp_db_path)

    def test_resolve_postgres_url_fallback(self):
        url = resolve_postgres_url("postgresql://user:pass@testhost:5432/testdb")
        self.assertEqual(url, "postgresql://user:pass@testhost:5432/testdb")
