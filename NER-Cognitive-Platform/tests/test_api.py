"""Run:  python -m unittest discover tests -v"""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
os.environ["NO_BROWSER"] = "1"
import app as A


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        A.DB = os.path.join(tempfile.mkdtemp(), "test.db"); A.init_db(); cls.c = A.app.test_client()

    def test_flow(self):
        c = self.c
        self.assertEqual(c.get("/api/health").json["status"], "ok")
        self.assertEqual(c.get("/").status_code, 200)
        s = c.get("/api/dataset/summary").json
        self.assertEqual(s["info"]["raw_rows"], 2149)
        self.assertIn("states", c.get("/api/lasi/norms").json)
        self.assertIn("Maharashtra", c.get("/api/lasi/states").json["states"])
        u = c.post("/api/users", json={"name": "Test", "age": 70}).json
        r = c.post("/api/assessment", json={"user_id": u["id"], "scores": {"recall": .8, "attention": .7, "reaction": .6, "pattern": 1}}).json
        self.assertGreater(r["baseline"], 0); self.assertIn("peer_group", r["peer"])
        for _ in range(3):
            c.post("/api/sessions", json={"user_id": u["id"], "game": "matching", "difficulty": "easy", "correct": 6, "wrong": 0})
        self.assertEqual(c.get(f"/api/recommend?user_id={u['id']}").json["difficulty"]["matching"], "medium")
        self.assertEqual(c.get(f"/api/dashboard?user_id={u['id']}").json["total_sessions"], 3)
        self.assertEqual(c.get("/api/users/9999").status_code, 404)

    def test_sequence_model_readiness_endpoint(self):
        r = self.c.get("/api/sequence/summary")
        self.assertEqual(r.status_code, 200)
        self.assertIn(r.json.get("status"), ("not_enough_data", "trained", "error"))
        self.assertIn("readiness", r.json)
        if r.json.get("status") == "not_enough_data":
            self.assertIsNone(r.json.get("metrics"))

    def test_ann_endpoints(self):
        c = self.c
        summary = c.get("/api/ann/summary")
        self.assertEqual(summary.status_code, 200)
        self.assertEqual(summary.json["status"], "trained")
        metrics = summary.json["metrics"]
        for key in ("accuracy", "precision", "recall", "f1", "confusion_matrix", "train_rows", "test_rows"):
            self.assertIn(key, metrics)
        self.assertEqual(len(metrics["confusion_matrix"]), 2)
        payload = {
            "Age": 70, "MMSE": 20, "FunctionalAssessment": 5, "ADL": 4,
            "MemoryComplaints": 1, "BehavioralProblems": 0, "Confusion": 1,
            "Disorientation": 1, "DifficultyCompletingTasks": 1, "Forgetfulness": 1,
        }
        prediction = c.post("/api/ann/predict", json=payload)
        self.assertEqual(prediction.status_code, 200)
        self.assertIn(prediction.json["prediction"], (0, 1))
        self.assertIn("not a medical diagnosis", prediction.json["disclaimer"])
        self.assertEqual(c.post("/api/ann/predict", json={"Age": 70}).status_code, 400)

    def test_user_management(self):
        c = self.c
        a = c.post("/api/users", json={"name": "Asha", "age": 70}).json
        b = c.post("/api/users", json={"name": "Bimal", "age": 66}).json
        self.assertEqual(c.post("/api/users", json={"name": "  "}).status_code, 400)
        names = [u["name"] for u in c.get("/api/users").json]
        self.assertIn("Asha", names); self.assertIn("Bimal", names)      # adding Bimal did not remove Asha
        c.post("/api/assessment", json={"user_id": a["id"], "scores": {"recall": .8, "attention": .7, "reaction": .6, "pattern": 1}})
        self.assertIn("recall", c.get(f"/api/users/{a['id']}").json["subscores"])   # breakdown is stored in the database
        c.post("/api/sessions", json={"user_id": a["id"], "game": "word", "difficulty": "easy", "correct": 3, "wrong": 1})
        c.post("/api/sessions", json={"user_id": b["id"], "game": "word", "difficulty": "easy", "correct": 2, "wrong": 2})
        c.post("/api/people", json={"user_id": a["id"], "name": "Son", "img": "data:image/jpeg;base64,AAAA"})
        self.assertEqual(len(c.get(f"/api/people?user_id={a['id']}").json), 1)
        self.assertEqual(c.put(f"/api/users/{a['id']}", json={"emergency": "12345"}).json["emergency"], "12345")
        backup = c.get("/api/export").json
        c.post(f"/api/users/{a['id']}/clear")                              # clear data keeps the user
        cleared = c.get(f"/api/users/{a['id']}").json
        self.assertIsNone(cleared["baseline"])
        self.assertEqual(c.get(f"/api/dashboard?user_id={a['id']}").json["total_sessions"], 0)
        self.assertEqual(len(c.get(f"/api/people?user_id={a['id']}").json), 0)
        self.assertEqual(c.delete(f"/api/users/{a['id']}").status_code, 200)   # delete removes only that user
        self.assertEqual(c.get(f"/api/users/{a['id']}").status_code, 404)
        self.assertEqual(c.get(f"/api/dashboard?user_id={b['id']}").json["total_sessions"], 1)
        r = c.post("/api/import", json=backup).json                         # restore brings the deleted user back (new id)
        self.assertTrue(r["ok"]); self.assertIn("Asha", [u["name"] for u in c.get("/api/users").json])
        self.assertEqual(c.post("/api/import", json={"x": 1}).status_code, 400)

    def test_hard_level_is_locked_until_three_sessions_above_85(self):
        c = self.c
        u = c.post("/api/users", json={"name": "Hardtest", "age": 70}).json
        def play(game, diff, ok, bad):
            return c.post("/api/sessions", json={"user_id": u["id"], "game": game, "difficulty": diff, "correct": ok, "wrong": bad}).json
        def rec(game):
            r = c.get(f"/api/recommend?user_id={u['id']}").json
            return r["difficulty"][game], r["hard_unlocked"][game], r["hard_progress"][game]
        self.assertEqual(rec("stroop"), ("easy", False, 0))              # new player: never starts on hard
        for _ in range(3): play("stroop", "easy", 6, 0)                  # easy sessions never count toward hard
        self.assertEqual(rec("stroop")[:2], ("medium", False))
        play("stroop", "medium", 17, 3); play("stroop", "medium", 17, 3)  # 85.0% is NOT above 85%
        self.assertEqual(rec("stroop")[:2], ("medium", False))
        self.assertEqual(play("stroop", "hard", 6, 0)["difficulty"], "medium")   # hard cannot be forced while locked
        for _ in range(3): play("nback", "medium", 9, 1)                 # 90%, 3 in a row on medium
        self.assertEqual(rec("nback"), ("hard", True, 3))
        play("nback", "medium", 9, 1); play("nback", "medium", 5, 5)     # one bad session breaks the streak
        self.assertEqual(rec("nback")[:2], ("medium", False))
        for g in ("trail", "hanoi", "digitback"):                        # all five new games are known to the engine
            self.assertIn(g, c.get(f"/api/recommend?user_id={u['id']}").json["difficulty"])
        for _ in range(3): play("trail", "medium", 10, 0)
        self.assertEqual(play("trail", "hard", 6, 1)["difficulty"], "hard")      # earned hard is accepted
        self.assertEqual(rec("trail")[:2], ("hard", True))               # 6/7 = 86% on hard keeps it
        play("trail", "hard", 3, 5)                                       # struggling on hard -> steps back
        self.assertEqual(rec("trail")[:2], ("medium", False))


if __name__ == "__main__":
    unittest.main()
