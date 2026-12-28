"""Tests using a made-up History database. Run: python -m unittest discover tests"""
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import browser_history_collector as bhc  # noqa: E402


class CollectorTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.db = os.path.join(self.dir, "History")
        self.when = datetime(2026, 1, 15, 9, 30)
        # Keep this connection open so the rows stay in the -wal file, as they
        # do while a browser is running.
        self.conn = sqlite3.connect(self.db)
        self.addCleanup(self.conn.close)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("CREATE TABLE urls (id INTEGER, url TEXT, title TEXT, visit_count INTEGER)")
        self.conn.execute("CREATE TABLE visits (url INTEGER, visit_time INTEGER)")
        self.conn.execute("INSERT INTO urls VALUES (1, 'https://Example.com/a', 'Example', 2)")
        for moment in (self.when, self.when - timedelta(days=2)):
            self.conn.execute("INSERT INTO visits VALUES (1, ?)", (bhc.local_to_chrome_us(moment),))
        self.conn.commit()

    def collect(self, start, end):
        with mock.patch.object(bhc, "build_remote_path", return_value=self.db):
            return bhc.collect_history("DEMO-PC01", "demo", "Edge", start, end, lambda _m: None)

    def test_reads_wal_rows_and_filters_by_local_time(self):
        self.assertTrue(os.path.getsize(self.db + "-wal") > 0)
        hour = timedelta(hours=1)
        rows, total = self.collect(self.when - hour, self.when + hour)
        self.assertEqual(total, 2)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["VisitTime"], "2026-01-15 09:30:00")
        self.assertEqual(rows[0]["Domain"], "example.com")

    def test_time_round_trip(self):
        back = bhc.chrome_us_to_local(bhc.local_to_chrome_us(self.when))
        self.assertEqual(back.replace(tzinfo=None), self.when)

    def test_paths(self):
        path = bhc.build_remote_path("DEMO-PC01", "demo", "Chrome")
        self.assertTrue(path.startswith(r"\\DEMO-PC01\C$\Users\demo\AppData"))
        for pc, user in ((r"pc\share", "demo"), ("pc", r"..\other"), ("pc", ".."), ("", "demo")):
            with self.assertRaises(ValueError):
                bhc.build_remote_path(pc, user, "Chrome")


if __name__ == "__main__":
    unittest.main()
