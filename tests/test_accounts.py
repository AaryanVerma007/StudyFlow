"""Regression checks use real MongoDB, no production records and no network AI calls."""

import os
import unittest
from uuid import uuid4
from unittest.mock import patch
from pymongo import MongoClient

from studyflow import create_app, accounts, adaptive, retrieval
from studyflow.demo import sample_pdf
from io import BytesIO


@unittest.skipUnless(os.getenv("TEST_MONGO_URI"), "Set TEST_MONGO_URI for local integration tests")
class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        name = "studyflow_test_" + uuid4().hex
        uri = os.environ["TEST_MONGO_URI"]
        connection = MongoClient(uri, serverSelectionTimeoutMS=3000)
        self.addCleanup(connection.close)
        self.addCleanup(connection.drop_database, name)
        self.db = connection[name]
        self.app = create_app(
            dict(TESTING=True, MONGO_URI=uri, MONGO_DB=name, DEMO_DATA=False, STUDYFLOW_AI="tools")
        )
        self.first = self.client()
        self.second = self.client()
        self.assertEqual(self.second.get("/api/state").status_code, 401)
        self.addCleanup(self.app.extensions["mongo"].close)
        self.credentials = dict(
            email="one@example.test",
            name="First",
            password="a long password",
            confirm="a long password",
            remember=True,
        )
        reg = self.first.post("/api/auth/register", json=self.credentials)
        self.assertIn("Max-Age=2592000", reg.headers["Set-Cookie"])
        self.recovery = reg.json["recovery"]
        self.course = self.first.post("/api/courses", json=dict(name="Science", color="blue")).json["id"]

    def client(self):
        c = self.app.test_client()
        c.environ_base["HTTP_X_STUDYFLOW"] = "1"
        return c

    def upload(self):
        return self.first.post(
            "/api/documents", data=dict(course=self.course, file=(BytesIO(sample_pdf()), "facts.pdf"))
        ).json["id"]

    def test_owner_scoping(self):
        doc = self.upload()
        self.assertGreater(self.db.chunks.count_documents({"document": doc}), 0)
        msg = self.first.post("/api/professor", json=dict(message="Hello")).json
        self.assertEqual(
            self.second.post(
                "/api/auth/register", json=self.credentials | dict(email="two@example.test")
            ).status_code,
            200,
        )
        self.assertFalse(self.second.get("/api/state").json["courses"])
        self.assertEqual(
            self.second.post("/api/courses", json=dict(name="Science", color="blue")).status_code, 200
        )
        for route in [
            "documents/" + doc,
            "documents/" + doc + "/file",
            "conversations/" + msg["conversation"],
        ]:
            self.assertEqual(self.second.get("/api/" + route).status_code, 404)
        self.assertEqual(
            self.second.delete("/api/courses/" + self.course, json={"confirm": "Science"}).status_code, 404
        )
        self.assertEqual(
            self.second.patch("/api/documents/" + doc, json=dict(title="Other")).status_code, 404
        )
        self.assertEqual(
            self.second.post(
                "/api/attempts", json=dict(kind="exam", documents=[doc], count=1, minutes=3)
            ).status_code,
            404,
        )
        self.assertEqual(
            self.second.post(
                "/api/professor", json=dict(message="Explain this document", document=doc)
            ).status_code,
            404,
        )
        self.assertEqual(self.second.put("/api/privacy", json=dict(documents=[doc])).status_code, 400)
        self.assertEqual(self.first.get("/api/documents/" + doc).status_code, 200)
        self.assertEqual(self.first.get("/api/state", headers={"X-Workspace": "another"}).status_code, 401)

    def test_change_password_revokes_sessions_and_rotates_code(self):
        user = self.db.accounts.find_one({"email": self.credentials["email"]})
        self.assertTrue(user["password"].startswith("$argon2"))
        self.assertNotEqual(user["recovery"], self.recovery)
        reset = dict(
            email=user["email"],
            recovery=self.recovery,
            password="replacement pass",
            confirm="replacement pass",
        )
        self.assertTrue(self.second.post("/api/auth/recover", json=reset).json["recovery"])
        self.assertEqual(self.second.post("/api/auth/recover", json=reset).status_code, 400)
        self.assertEqual(self.first.get("/api/state").status_code, 401)
        self.assertEqual(self.first.post("/api/auth/login", json=self.credentials).status_code, 400)
        self.assertEqual(self.first.post("/api/auth/login", json=reset).status_code, 200)
        self.assertEqual(self.first.get("/api/state").json["courses"][0]["_id"], self.course)
        self.first.post("/api/auth/logout", json={})
        self.assertEqual(self.first.get("/api/state").status_code, 401)

    def test_workspace_code_required_and_single_use(self):
        self.assertNotEqual(self.first.get("/api/state").json["profile"]["_id"], "local")
        reg = self.credentials | dict(email="two@example.test", link="invalid")
        self.assertEqual(self.second.post("/api/auth/register", json=reg).status_code, 400)
        reg["link"] = accounts.legacy_code(self.db).splitlines()[2]
        self.assertEqual(self.second.post("/api/auth/register", json=reg).status_code, 200)
        self.assertEqual(self.second.get("/api/state").json["profile"]["_id"], "local")
        self.assertEqual(
            self.client().post("/api/auth/register", json=reg | dict(email="three@example.test")).status_code,
            400,
        )

    def test_reject_and_check_new_conflict_at_approval(self):
        def propose():
            data = dict(
                course=self.course,
                message="Schedule a study session called Review on 2099-01-10 at 17:00 for 30 minutes",
            )
            return "/api/proposals/" + self.first.post("/api/professor", json=data).json["proposal"]["_id"]

        rejected = propose()
        self.assertEqual(self.first.post(rejected, json={"action": "reject"}).json["status"], "rejected")
        self.assertEqual(self.first.post(rejected, json={"action": "approve"}).status_code, 409)
        a, b = propose(), propose()
        self.assertFalse(self.first.get("/api/state").json["sessions"])
        self.assertEqual(self.first.post(a, json={"action": "approve"}).json["status"], "approved")
        self.assertEqual(self.first.post(b, json={"action": "approve"}).status_code, 409)
        self.assertEqual(self.first.post(a, json={"action": "approve"}).status_code, 409)
        self.assertEqual(len(self.first.get("/api/state").json["sessions"]), 1)

    def test_cloud_context_one_use_only(self):
        self.app.config.update(STUDYFLOW_AI="openai", OPENAI_API_KEY="offline-test-value")
        self.first.put("/api/privacy", json=dict(personalize=True, localOnly=False, documents=[]))
        with patch(
            "studyflow.professor.ask_provider", return_value=dict(answer="Hello", sources=[], actions=[])
        ) as provider:
            ask = lambda **extra: self.first.post("/api/professor", json={"message": "Hello", **extra}).json
            before = ask()
            self.assertIn("preview", before)
            self.assertFalse(provider.called)
            self.assertIn("preview", ask(approval=before["approval"], message="Something else"))
            self.assertFalse(provider.called)
            token = ask()["approval"]
            self.assertEqual(ask(approval=token)["answer"], "Hello")
            self.assertIn("preview", ask(approval=token))
            provider.assert_called_once()

    def test_topic_privacy_and_missing_material(self):
        doc = self.upload()
        self.first.put("/api/privacy", json=dict(personalize=True, localOnly=True, documents=[]))
        self.assertEqual(
            self.first.post(
                "/api/professor", json=dict(message="Explain my notes", document=doc)
            ).status_code,
            403,
        )
        args = dict(
            kind="quiz", course=self.course, documents=[doc], topic="Deep ocean octopus migration", count=1
        )
        missing = self.first.post("/api/attempts", json=args)
        self.assertEqual(missing.status_code, 422)
        self.assertIn("Try", missing.json["error"])
        self.assertEqual(self.first.post("/api/attempts", json=args | dict(topic="")).status_code, 503)
        self.assertEqual(self.db.attempts.count_documents({}), 0)

    def test_task_changes_require_consent(self):
        def propose(message):
            resp = self.first.post("/api/professor", json=dict(message=message, course=self.course)).json
            return "/api/proposals/" + resp["proposal"]["_id"]

        create = propose("Add an assignment called Essay")
        self.assertFalse(self.db.tasks.find_one({}))
        self.assertEqual(self.first.post(create, json=dict(action="approve")).status_code, 200)
        task = self.db.tasks.find_one({})
        self.assertEqual(task["priority"], "medium")
        change = propose("Change priority to high for " + task["title"])
        self.assertEqual(self.db.tasks.find_one({})["priority"], "medium")
        self.assertEqual(self.first.post(change, json=dict(action="approve")).status_code, 200)
        self.assertEqual(self.db.tasks.find_one({})["priority"], "high")
        self.assertFalse(self.db.sessions.find_one({}))


class AdaptiveTests(unittest.TestCase):
    def test_duplicate_and_paraphrase(self):
        first = dict(context="A cache stores frequently used information.", prompt="What does a cache store?")
        guard = adaptive.Diversity(dict(history=[first]))
        self.assertTrue(guard.blocked(first["context"]))
        self.assertFalse(guard.fresh(dict(first, prompt="What does a cache store!")))
        if retrieval.vectors(["memory"]) is not None:
            self.assertFalse(guard.fresh(dict(first, prompt="What is stored in a cache?")))
        self.assertTrue(guard.fresh(dict(context="Stars emit light.", prompt="What do stars emit?")))

    def test_seven_formats_and_single_source_label(self):
        from studyflow import assessments

        rows = []
        for n, kind in enumerate(adaptive.TYPES):
            row = dict(
                document="one",
                context=f"Term{n} enables {n + 1} steps.",
                answer="Term" + str(n),
                prompt="Find the term.",
            )
            self.assertTrue(adaptive.annotate(row, kind, "Hard"))
            rows.append(row)
        questions = assessments.questions(rows)
        self.assertEqual([r["type"] for r in questions], list(adaptive.TYPES))
        self.assertEqual(questions[-1]["answer"], "7")
        self.assertEqual(questions[1]["options"], ["True", "False"])
        self.assertEqual(assessments.questions(rows[:1])[0]["type"], "short")
        self.assertIn("Find the term.", assessments.questions(rows[3:4])[0]["prompt"])

    def test_search_fallback_uses_matched_sentences(self):
        from studyflow.practice import build

        text = "A queue is a collection that removes items in order of arrival."
        doc = dict(_id="ref", name="handout.pdf", pages=["Cover", text], _spans=[(2, text)])
        items, method, notice = build([doc], "How does a queue remove items?", False, 1)
        self.assertEqual(method, "extractive")
        self.assertEqual(items[0]["page"], 2)
        self.assertIn("queue", items[0]["explanation"])
        self.assertIn("Local AI", notice)
