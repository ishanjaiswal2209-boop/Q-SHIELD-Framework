"""Flask API smoke/regression tests for the Q-SHIELD dashboard."""
import unittest

from dashboard.app import app


class TestDashboardAPI(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config.update(TESTING=True)

    def setUp(self):
        self.client = app.test_client()
        response = self.client.post("/api/reset", json={})
        self.assertEqual(response.status_code, 200)

    def test_dashboard_page_and_initial_state(self):
        page = self.client.get("/")
        state = self.client.get("/api/state")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Q-SHIELD", page.data)
        self.assertEqual(state.status_code, 200)
        self.assertIn(state.json["bb84_backend"], ("statistical", "qiskit"))
        self.assertGreater(state.json["n_qubits"], 0)

    def test_step_updates_round_and_messages(self):
        state = self.client.post("/api/step", json={"n": 2})
        self.assertEqual(state.status_code, 200)
        self.assertEqual(state.json["round"], 2)
        self.assertEqual(state.json["counters"]["accepted"], 6)

    def test_invalid_config_is_rejected_without_mutation(self):
        before = self.client.get("/api/state").json
        response = self.client.post("/api/config", json={"mode": "invalid", "error": 0.4})
        self.assertEqual(response.status_code, 400)
        after = self.client.get("/api/state").json
        self.assertEqual(after["mode"], before["mode"])
        self.assertEqual(after["channel"]["error"], before["channel"]["error"])

    def test_invalid_step_is_rejected(self):
        for body in ({"n": "bad"}, {"n": 1.5}, {"n": True}):
            response = self.client.post("/api/step", json=body)
            self.assertEqual(response.status_code, 400)

    def test_reset_preserves_channel_configuration(self):
        configured = self.client.post(
            "/api/config",
            json={"error": 0.07, "eve_fraction": 0.3, "link_up": False},
        )
        self.assertEqual(configured.status_code, 200)
        reset = self.client.post("/api/reset", json={})
        self.assertEqual(reset.status_code, 200)
        self.assertAlmostEqual(reset.json["channel"]["error"], 0.07)
        self.assertAlmostEqual(reset.json["channel"]["eve_fraction"], 0.3)
        self.assertFalse(reset.json["channel"]["link_up"])

    def test_malformed_json_gets_client_error(self):
        response = self.client.post(
            "/api/config", data="not-json", content_type="application/json"
        )
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
