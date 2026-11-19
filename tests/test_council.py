from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch

import app
from src.council import Council, MAX_AGENTS, MAX_ROUNDS
from src.council_git import FixError, git, safe_path


KEY = "operator-test-" + "o" * 32
REPO = "example/council-fixture"


class Model:
    def __init__(self):
        self.active = self.high_water = 0
        self.calls = []
        self.lock = threading.Lock()
        self.slow_pair = threading.Barrier(2)
        self.enabled = True

    def available(self):
        return self.enabled

    def __call__(self, instruction, payload, *, draft=False):
        if draft:
            return {"summary": "Correct the greeting", "edits": [
                {"path": "main.py", "old": "broken", "new": "fixed"}]}
        with self.lock:
            self.active += 1
            self.high_water = max(self.active, self.high_water)
            self.calls.append(payload)
        self.slow_pair.wait(timeout=3)
        with self.lock:
            self.active -= 1
        return "The recorded greeting needs review."


class TestCouncil(unittest.TestCase):
    def setUp(self):
        workspace = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(workspace)
        self.db_path = self.root / "mission-control.db"
        self.enterContext(patch.object(app, "DB", self.db_path))
        self.enterContext(patch.object(app, "ROOT", self.root))
        self.checkout = self.root / "source"
        self.checkout.mkdir()
        git(self.checkout, "init")
        git(self.checkout, "remote", "add", "origin", "https://github.com/" + REPO + ".git")
        (self.checkout / "main.py").write_bytes(b"print('broken')\n")
        git(self.checkout, "add", "main.py")
        self.commit_source()
        self.base = git(self.checkout, "rev-parse", "HEAD").decode().strip()
        (self.root / ".council.json").write_text(json.dumps({
            "operator_key": KEY, "projects": {REPO: {
                "checkout": str(self.checkout), "paths": ["main.py"]}}
        }), encoding="utf-8")
        with closing(app.db()) as c, c:
            c.execute("DELETE FROM projects")
            c.execute("INSERT INTO projects(id,name,repo,status,blocker) VALUES(1,?,?,?,?)",
                      ("Test project", REPO, "Blocked", "Greeting is broken"))
        self.model = Model()
        self.pool = self.enterContext(ThreadPoolExecutor(max_workers=MAX_AGENTS))

    def commit_source(self):
        git(self.checkout, "-c", "user.name=Test", "-c", "user.email=test@example.com",
            "-c", "commit.gpgsign=false", "commit", "-m", "Fixture")

    def council(self):
        return Council(app.db, self.root, model=self.model)

    def finish_rounds(self, council):
        for _ in range(MAX_ROUNDS):
            self.assertTrue(council.step(self.pool))
        self.assertFalse(council.step(self.pool))

    def row(self):
        with closing(app.db()) as c:
            return dict(c.execute("SELECT * FROM council_runs ORDER BY id DESC LIMIT 1").fetchone())

    def test_four_agent_roles_four_rounds_and_no_duplicates_after_reopen(self):
        council = self.council()
        self.finish_rounds(council)
        self.assertGreaterEqual(self.model.high_water, 2)
        self.assertLessEqual(self.model.high_water, 4)
        self.assertEqual(len(self.model.calls), 16)
        self.assertTrue(all(p["previous_round"] for p in self.model.calls[4:]))
        self.assertEqual(self.row()["status"], "needs review")
        self.assertFalse(self.council().step(self.pool))
        self.assertEqual(self.row()["rounds"], 4)

    def test_unavailable_model_does_not_consume_rounds(self):
        self.model.enabled = False
        self.assertFalse(self.council().step(self.pool))
        self.assertEqual(self.row()["rounds"], 0)
        self.assertEqual(self.row()["status"], "queued")

    def test_new_blocker_supersedes_active_run(self):
        council = self.council()
        council.step(self.pool)
        with closing(app.db()) as c, c:
            c.execute("UPDATE projects SET blocker='Different issue' WHERE id=1")
        council.step(self.pool)
        with closing(app.db()) as c:
            rows = c.execute("SELECT blocker,rounds,status FROM council_runs ORDER BY id").fetchall()
        self.assertEqual([tuple(row) for row in rows],
                         [("Greeting is broken", 1, "superseded"), ("Different issue", 1, "queued")])

    def test_path_escape_and_credential_paths_rejected(self):
        for path in ("../main.py", "dir/../../file", "C:/main.py", ".git/config",
                     "dir\\main.py", "NUL.txt", "dir./main.py", ".env"):
            self.assertFalse(safe_path(path), path)

    def serve(self):
        server = app.create_server(0, model=self.model)
        self.addCleanup(server.server_close)
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        self.addCleanup(worker.join, 3)
        self.addCleanup(server.shutdown)
        self.base_url = "http://127.0.0.1:" + str(server.server_port)
        return server.council

    def request(self, path, payload=None, *, token=True, key=None, expect=200, origin=None):
        headers = {"Content-Type": "application/json"}
        if token:
            headers["X-Mission-Token"] = app.TOKEN
        if key:
            headers["X-Council-Key"] = key
        if origin:
            headers["Origin"] = origin
        request = urllib.request.Request(self.base_url + "/api/" + path, headers=headers,
                                         data=None if payload is None else json.dumps(payload).encode())
        try:
            response = urllib.request.urlopen(request, timeout=8)
        except urllib.error.HTTPError as exc:
            response = exc
        with response:
            self.assertEqual(response.code, expect)
            return json.load(response)

    def draft(self, council):
        self.finish_rounds(council)
        self.request("council/draft", {"id": 1, "paths": ["main.py"]}, key=KEY)
        self.assertTrue(council.step(self.pool))
        proposal = self.request("council/proposal", {"id": 1}, key=KEY)
        self.assertEqual(proposal["base"], self.base)
        self.assertIn("+print('fixed')", proposal["diff"])
        self.assertFalse((self.root / ".council-checkouts").exists())
        return proposal

    def test_http_approval_and_local_fix_with_exact_commit_receipt(self):
        council = self.serve()
        self.request("council", token=False, expect=403)
        self.request("council", origin="https://invalid.example", expect=403)
        self.request("council/draft", [], key=KEY, expect=400)
        proposal = self.draft(council)
        self.assertEqual(len(self.request("council/1")["rounds"]), 4)
        self.request("council/proposal", {"id": 1}, expect=403)
        self.request("council/approve", {"id": 1, "candidate_id": proposal["candidate_id"]}, expect=403)
        self.request("council/approve", {"id": 1, "candidate_id": "other"}, key=KEY, expect=409)
        payload = {"id": 1, "candidate_id": proposal["candidate_id"]}
        for action in ("merge", "deploy", "deployment", "submit", "submission", "spend", "spending"):
            self.request("council/" + action, payload, key=KEY, expect=403)
        self.request("council/approve", payload, key=KEY)
        self.request("council/approve", payload, key=KEY, expect=409)
        self.assertTrue(council.step(self.pool))
        receipt = self.request("council/proposal", {"id": 1}, key=KEY)["receipt"]
        target = Path(receipt["checkout"])
        self.assertEqual(git(target, "rev-parse", "HEAD^").decode().strip(), self.base)
        self.assertEqual(git(target, "rev-parse", "HEAD").decode().strip(), receipt["commit"])
        self.assertEqual(git(target, "branch", "--show-current").decode().strip(), receipt["branch"])
        self.assertEqual(git(target, "remote"), b"")
        self.assertEqual(git(self.checkout, "branch", "--list", "council/*"), b"")
        self.assertEqual((target / "main.py").read_bytes(), b"print('fixed')\n")
        self.assertEqual((self.checkout / "main.py").read_bytes(), b"print('broken')\n")
        evidence = {"id": 1, "commit": "wrong", "evidence": "fixture test passed"}
        self.request("council/verify", evidence, key=KEY, expect=409)
        evidence["commit"] = receipt["commit"]
        self.request("council/verify", evidence, key=KEY)
        self.request("council/verify", evidence, key=KEY, expect=409)
        self.assertEqual(self.request("state")["projects"][0]["status"], "Blocked")

    def test_approval_fails_closed_when_git_head_moves(self):
        council = self.serve()
        proposal = self.draft(council)
        self.request("council/approve", {"id": 1, "candidate_id": proposal["candidate_id"]}, key=KEY)
        (self.checkout / "main.py").write_bytes(b"print('new upstream')\n")
        git(self.checkout, "add", "main.py")
        self.commit_source()
        self.assertTrue(council.step(self.pool))
        self.assertEqual(self.row()["fix_status"], "error")
        self.assertIn("HEAD changed", self.row()["fix_error"])
        self.assertFalse((self.root / ".council-checkouts").exists())

    def test_approval_rejected_for_superseded_blocker(self):
        council = self.serve()
        proposal = self.draft(council)
        with closing(app.db()) as c, c:
            c.execute("UPDATE projects SET blocker='Different issue' WHERE id=1")
        self.request("council/approve", {"id": 1, "candidate_id": proposal["candidate_id"]}, key=KEY, expect=409)
        self.assertFalse((self.root / ".council-checkouts").exists())

    def test_restart_never_replays_approved_write_in_progress_or_allocates_fifth_round(self):
        council = self.council()
        self.finish_rounds(council)
        with closing(app.db()) as c, c:
            c.execute("UPDATE council_runs SET status='investigating',fix_status='applying'")
            c.execute("UPDATE council_rounds SET findings=NULL WHERE number=4")
        council = self.council()
        council.stop.set()
        council.start()
        council.worker.join(3)
        self.assertEqual(self.row()["fix_status"], "error")
        self.assertEqual(self.row()["status"], "needs review")
        self.assertFalse(council.step(self.pool))
        self.assertEqual(len(self.model.calls), 16)
