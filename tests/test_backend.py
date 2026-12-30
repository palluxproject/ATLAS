"""
Backend tests. The World Bank API is replaced with made-up values, so these
run offline and never touch atlas.db.

    pip install httpx
    python -m unittest discover -s tests -v
"""
import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import jwt
import requests

_tmp = tempfile.TemporaryDirectory()
os.environ["ATLAS_DATABASE_PATH"] = os.path.join(_tmp.name, "test.db")

from fastapi.testclient import TestClient  # noqa: E402

# main.py loads .env, so the test settings are applied after importing it.
with patch.dict(os.environ, {"ATLAS_JWT_SECRET": "x" * 64}), \
        patch("dotenv.load_dotenv"):
    from app.main import app  # noqa: E402

SECRET = "test-secret-" + "0" * 40


def fake_world_bank(url, params=None, timeout=None):
    """China has no government debt data; 2010 is missing for everyone."""
    code = url.split("/country/")[1].split("/")[0]
    indicator = url.split("/indicator/")[1]
    date = str(params["date"])

    if ":" in date:
        start, end = map(int, date.split(":"))
        years = range(min(end, 2024), start - 1, -1)
    else:
        years = [int(date)]

    rows = []
    for year in years:
        value = float((year * 7 + len(code + indicator) * year % 13) % 23)
        if year == 2010 or (code == "CHN" and indicator.startswith("GC.")):
            value = None
        rows.append({
            "country": {"value": code},
            "countryiso3code": code,
            "indicator": {"value": indicator},
            "date": str(year),
            "value": value
        })

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            return [{}, rows]

    return Response()


class BackendTests(unittest.TestCase):

    def setUp(self):
        for p in (
            patch.dict(os.environ, {
                "ATLAS_JWT_SECRET": SECRET,
                "ATLAS_DATABASE_PATH": os.path.join(_tmp.name, "test.db")
            }),
            patch("requests.get", fake_world_bank)
        ):
            p.start()
            self.addCleanup(p.stop)

        self.client = TestClient(app)

    def login(self, email):
        body = {"email": email, "password": "correct-horse"}
        self.client.post("/auth/register", json=body)
        token = self.client.post("/auth/login", json=body).json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    def test_registration_and_password_hashing(self):
        body = {"email": "New@Example.com", "password": "correct-horse"}
        first = self.client.post("/auth/register", json=body)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.json()["email"], "new@example.com")
        self.assertNotIn("password_hash", first.json())
        self.assertEqual(self.client.post("/auth/register", json=body).status_code, 409)

        conn = sqlite3.connect(os.environ["ATLAS_DATABASE_PATH"])
        stored = conn.execute(
            "SELECT password_hash FROM users WHERE email = 'new@example.com'"
        ).fetchone()[0]
        conn.close()
        self.assertNotIn("correct-horse", stored)

        short = {"email": "a@b.com", "password": "short"}
        self.assertEqual(self.client.post("/auth/register", json=short).status_code, 422)

        wrong = {"email": "new@example.com", "password": "wrong-password"}
        self.assertEqual(self.client.post("/auth/login", json=wrong).status_code, 401)

    def test_protected_routes(self):
        for path in ("/", "/health", "/countries", "/simulations", "/auth/me"):
            self.assertIn(self.client.get(path).status_code, (401, 403), path)

        bad = {"Authorization": "Bearer not-a-token"}
        self.assertEqual(self.client.get("/health", headers=bad).status_code, 401)

        headers = self.login("me@example.com")
        me = self.client.get("/auth/me", headers=headers)
        self.assertEqual(me.json()["email"], "me@example.com")

    def test_expired_token_and_logout(self):
        headers = self.login("out@example.com")

        expired = jwt.encode({
            "sub": "1",
            "jti": "old",
            "exp": datetime.now(timezone.utc) - timedelta(minutes=1)
        }, SECRET, algorithm="HS256")
        response = self.client.get(
            "/health", headers={"Authorization": f"Bearer {expired}"}
        )
        self.assertEqual(response.status_code, 401)

        self.assertEqual(self.client.post("/auth/logout", headers=headers).status_code, 200)
        self.assertEqual(self.client.get("/auth/me", headers=headers).status_code, 401)

    def test_country_information(self):
        headers = self.login("country@example.com")

        data = self.client.get("/countries/chn", headers=headers).json()
        self.assertEqual(data["country_name"], "China")
        self.assertEqual(len(data["indicators"]), 7)
        debt = data["indicators"]["government_debt"]
        self.assertEqual((debt["available"], debt["value"]), (False, None))
        self.assertEqual(data["indicators"]["gdp"]["year"], 2024)

        one_year = self.client.get("/countries/IND?year=2010", headers=headers).json()
        self.assertFalse(one_year["indicators"]["gdp"]["available"])

        self.assertEqual(
            self.client.get("/countries/XYZ", headers=headers).status_code, 404
        )

    def test_history(self):
        headers = self.login("history@example.com")
        url = "/economic-data/IND/inflation/history"

        data = self.client.get(
            url + "?start_year=2008&end_year=2012", headers=headers
        ).json()
        self.assertEqual([d["year"] for d in data["data"]], [2008, 2009, 2011, 2012])
        self.assertEqual(data["missing_years"], [2010])

        backwards = self.client.get(
            url + "?start_year=2012&end_year=2008", headers=headers
        )
        self.assertEqual(backwards.status_code, 400)

    def test_comparisons_with_missing_data(self):
        headers = self.login("compare@example.com")

        for _ in range(2):  # uncached, then cached
            data = self.client.get(
                "/analysis/indicator/government_debt?year=2023", headers=headers
            ).json()
            self.assertEqual(data["unavailable"], ["CHN"])
            self.assertEqual(len(data["results"]), 4)

        self.assertEqual(self.client.get(
            "/economic-data/CHN/government_debt?year=2023", headers=headers
        ).status_code, 404)

        for path in ("/economic-data/gdp/comparison", "/analysis/gdp/ranking",
                     "/analysis/gdp/gap", "/economic-data/IND",
                     "/economic-data/IND/gdp"):
            self.assertEqual(
                self.client.get(path, headers=headers).status_code, 200, path
            )

        for path in ("/analysis/gdp/ranking?year=2010", "/analysis/gdp/gap?year=2010"):
            self.assertEqual(
                self.client.get(path, headers=headers).status_code, 404, path
            )

    def test_simulations_are_saved_and_private(self):
        alice = self.login("alice@example.com")
        bob = self.login("bob@example.com")

        body = {"commodity": "crude_oil", "percentage_change": 10,
                "countries": ["IND", "Japan"]}
        created = self.client.post("/simulations", json=body, headers=alice)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.json()["countries"], ["India", "Japan"])
        url = f"/simulations/{created.json()['id']}"

        listed = self.client.get("/simulations", headers=alice).json()["simulations"]
        self.assertEqual(len(listed), 1)
        self.assertEqual(
            self.client.get(url, headers=alice).json()["results"],
            created.json()["results"]
        )

        self.assertEqual(
            self.client.get("/simulations", headers=bob).json()["simulations"], []
        )
        self.assertEqual(self.client.get(url, headers=bob).status_code, 404)
        self.assertEqual(self.client.delete(url, headers=bob).status_code, 404)

        self.assertEqual(self.client.delete(url, headers=alice).status_code, 204)
        self.assertEqual(self.client.get(url, headers=alice).status_code, 404)

        body["countries"] = ["Narnia"]
        self.assertEqual(
            self.client.post("/simulations", json=body, headers=alice).status_code, 400
        )

    def test_model_performance(self):
        headers = self.login("model@example.com")
        response = self.client.get("/analysis/model-performance", headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertIn("rmse", response.json()["India"]["inflation_change"])

    def test_world_bank_failure(self):
        headers = self.login("down@example.com")

        with patch("requests.get", side_effect=requests.ConnectionError):
            response = self.client.get("/countries/IND", headers=headers)

        self.assertEqual(response.status_code, 502)


if __name__ == "__main__":
    unittest.main()
