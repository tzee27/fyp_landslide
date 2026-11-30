import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

import main
import incident_updates


class IncidentUpdateTests(unittest.TestCase):
    def test_cloud_leads_and_legacy_reviews(self):
        import json, sqlite3
        with TemporaryDirectory() as directory, patch('incident_updates.DATABASE',Path(directory)/'reviews.sqlite3'):
            with closing(sqlite3.connect(incident_updates.DATABASE)) as connection, connection:
                connection.execute('CREATE TABLE reviews (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
                connection.execute('INSERT INTO reviews VALUES (?, ?)',('legacy',json.dumps({
                    'occurrence_date':'2026-11-21','longitude':101.6,'latitude':4.6,
                    'location_evidence':'https://example.org/legacy','review_notes':'Legacy fixture',
                    'distinct_occurrence_reviewed':True})))
            incident_updates.sync_cloud_leads({'records':[{'id':'fixture','url':'https://example.org/cloud',
                'title':'Unverified fixture','source':'COOLR','source_id':'original','is_mock':0}]})
            pending,reviewed,_=incident_updates.read_updates()
            lead=next(r for r in pending if r['id']=='cloud:fixture')
            self.assertEqual(lead['sourceProvenance']['source_id'],'original')
            legacy=next(r for r in reviewed if r['id']=='legacy')
            self.assertIsNone(legacy['approvedAt'])
            self.assertIsNone(legacy['reportedAt'])

    def test_pending_and_reviewed_records_are_separate(self):
        client = TestClient(main.app, client=('127.0.0.1',50000))
        with TemporaryDirectory() as directory:
            path = Path(directory) / "reviews.sqlite3"
            with patch("incident_updates.DATABASE", path):
                before = client.get("/api/dashboard").json()
                lead = before["pendingUpdates"][0]
                self.assertFalse(path.exists())
                self.assertEqual(lead["kind"], "news-lead")
                self.assertIsNone(lead["coordinates"])
                self.assertNotIn(lead["id"], [record["id"] for record in before["incidents"]])
                url = "/api/incident-updates/" + lead["id"] + "/review"
                self.assertEqual(client.post(url, json={}).status_code, 422)
                review = {
                    "occurrence_date": "2026-11-21",
                    "longitude": 101.6,
                    "latitude": 4.6,
                    "location_evidence": "https://example.org/test-evidence",
                    "review_notes": "Synthetic test of the workflow only.",
                    "distinct_occurrence_reviewed": False,
                }
                self.assertEqual(client.post(url, json=review).status_code, 422)
                review["distinct_occurrence_reviewed"] = True
                self.assertEqual(client.post(url, json=review).status_code, 200)
                self.assertEqual(client.post(url, json=review).status_code, 409)
                after = client.get("/api/dashboard").json()
                self.assertNotIn(lead["id"], [record["id"] for record in after["pendingUpdates"]])
                self.assertEqual(after["incidents"][:-1], before["incidents"])
                added = after["incidents"][-1]
                self.assertEqual(added["kind"], "new-inventory")
                self.assertEqual(added["coordinates"], [101.6, 4.6])
                self.assertEqual(added["reviewNotes"], review["review_notes"])
                self.assertIsNotNone(added["approvedAt"])
                with patch("incident_updates.available_leads", return_value={}):
                    disappeared = client.get("/api/dashboard").json()
                retained = next(record for record in disappeared["incidents"] if record["id"] == lead["id"])
                self.assertEqual(retained, added)

    def test_outside_malaysia_is_rejected(self):
        client = TestClient(main.app, client=('127.0.0.1',50000))
        with TemporaryDirectory() as directory, patch("incident_updates.DATABASE", Path(directory)/"reviews.sqlite3"):
            response = client.post('/api/incident-updates/lead-ft185-2026-11-21/review', json={
                "occurrence_date": "2026-11-21", "longitude": 0, "latitude": 0,
                "location_evidence": "https://example.org/test-evidence",
                "review_notes": "Isolated boundary test", "distinct_occurrence_reviewed": True})
            self.assertEqual(response.status_code, 422)
