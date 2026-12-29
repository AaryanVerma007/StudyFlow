"""Integration tests run only when a dedicated local test server is requested."""

from io import BytesIO
import re
import os
import unittest
from uuid import uuid4
from unittest.mock import patch
from zipfile import ZipFile

from pymongo import MongoClient
from pypdf import PdfReader
from studyflow import create_app
from studyflow.demo import sample_pdf


@unittest.skipUnless(os.getenv("TEST_MONGO_URI"), "Set TEST_MONGO_URI to enable integration tests")
class ApiTests(unittest.TestCase):
    # The deterministic parser and export checks never need to start a model.
    def setUp(self):
        name = "studyflow_test_" + uuid4().hex
        uri = os.environ["TEST_MONGO_URI"]
        connection = MongoClient(uri, serverSelectionTimeoutMS=3000)
        self.addCleanup(connection.close)
        self.addCleanup(connection.drop_database, name)
        self.app = create_app(
            dict(TESTING=True, MONGO_URI=uri, MONGO_DB=name, DEMO_DATA=False, STUDYFLOW_AI="tools")
        )
        self.client = self.app.test_client()
        self.client.environ_base["HTTP_X_STUDYFLOW"] = "1"
        from studyflow.demo import initialize
        from studyflow.accounts import legacy_code

        initialize(connection[name], False)
        code = legacy_code(connection[name]).splitlines()[2]
        data = dict(
            name="Test User",
            email="local@example.test",
            password="fixture-password",
            confirm="fixture-password",
            link=code,
        )
        self.assertEqual(self.client.post("/api/auth/register", json=data).status_code, 200)
        self.assertEqual(self.state()["tasks"], [])
        self.addCleanup(self.app.extensions["mongo"].close)
        self.course = self.client.post("/api/courses", json=dict(name="Science", color="blue")).json["id"]
        self.task = dict(
            title="Report",
            course=self.course,
            due="2029-12-15",
            time="12:45",
            priority="high",
            reminder=60,
            minutes=30,
            done=False,
        )

    def state(self):
        return self.client.get("/api/state").get_json()

    def test_session_is_not_a_deadline(self):
        task = dict(self.task)
        task.pop("minutes")
        self.assertEqual(self.client.post("/api/tasks", json=task).status_code, 201)
        self.assertEqual(self.state()["tasks"][0]["minutes"], 30)
        session = dict(title="Mock exam", course=self.course, minutes=47, planned="2030-06-19", start="14:25")
        self.assertEqual(self.client.post("/api/sessions", json=session | dict(start="")).status_code, 400)
        for bad in (dict(minutes=0), dict(planned=""), dict(planned="2030-04-31")):
            self.assertEqual(self.client.post("/api/sessions", json=session | bad).status_code, 400)
        key = self.client.post("/api/sessions", json=session).json["id"]
        saved = self.state()["sessions"][0]
        self.assertEqual(saved["planned"], "2030-06-19")
        self.assertFalse({"due", "time", "priority", "reminder"} & set(saved))
        self.assertEqual(len(self.state()["tasks"]), 1)
        self.assertEqual(len(self.client.get("/api/reminders").json["tasks"]), 1)
        self.client.patch("/api/sessions/" + key, json={"done": True})
        self.assertTrue(self.state()["sessions"][0]["done"])
        self.assertFalse(self.state()["tasks"][0]["done"])
        self.client.delete("/api/courses/" + self.course, json=dict(confirm="Science"))
        self.assertEqual(self.state()["sessions"], [])

    def test_course_and_task_lifecycle(self):
        self.assertEqual(
            self.client.post("/api/courses", json=dict(name="science", color="blue")).status_code, 409
        )
        for invalid in (
            dict(minutes=-10),
            dict(priority="urgent"),
            dict(due="2029-02-29"),
            dict(reminder=True),
            dict(title="  "),
            dict(course={"$ne": None}),
        ):
            self.assertEqual(self.client.post("/api/tasks", json=self.task | invalid).status_code, 400)
        identity = self.client.post("/api/tasks", json=self.task).json["id"]
        task = "/api/tasks/" + identity
        course = "/api/courses/" + self.course
        self.assertEqual(self.client.delete(course).status_code, 409)
        self.client.put(task, json=self.task | {"minutes": 50})
        self.client.patch(task, json={"done": True})
        saved = self.state()["tasks"][0]
        self.assertTrue(saved["done"])
        self.assertEqual(saved["minutes"], 50)
        self.assertEqual(self.client.delete(task).status_code, 200)
        self.assertEqual(self.client.delete(course, json={"confirm": "Science"}).status_code, 200)

    def test_course_removal(self):
        other = self.client.post("/api/courses", json=dict(name="Other", color="green")).json["id"]
        db = self.app.extensions["mongo"][self.app.config["MONGO_DB"]]
        db.documents.insert_many(
            [
                dict(_id=key, user="local", course=course, name="notes", pages=[], suggestions=[])
                for key, course in [("science", self.course), ("other", other)]
            ]
        )
        db.practice.insert_many(
            [
                dict(_id=key, user="local", course=course, documents=documents, items=[])
                for key, course, documents in [
                    ("both", "", ["science", "other"]),
                    ("first", self.course, ["science"]),
                    ("keep", other, ["other"]),
                ]
            ]
        )
        db.tasks.insert_many(
            [
                dict(self.task, _id="moved", user="local", course=other, source={"document": "science"}),
                dict(self.task, _id="mine", user="local"),
                dict(self.task, _id="complete", user="local", done=True),
            ]
        )
        url = "/api/courses/" + self.course
        self.assertEqual(self.client.delete(url, json={"confirm": "Other"}).status_code, 409)
        self.assertEqual(len(self.state()["courses"]), 2)
        self.assertEqual(self.client.delete(url, json={"confirm": "Science"}).status_code, 200)
        state = self.state()
        for collection, identifier in (
            ("courses", other),
            ("documents", "other"),
            ("practice", "keep"),
            ("tasks", "moved"),
        ):
            self.assertEqual([r["_id"] for r in state[collection]], [identifier])
        self.assertIsNone(state["tasks"][0]["source"])
        self.assertEqual(self.client.delete(url, json={"confirm": "Science"}).status_code, 404)

    def test_practice_export(self):
        self.client.post(
            "/api/documents", data=dict(course=self.course, file=(BytesIO(sample_pdf()), "networks.pdf"))
        )
        formats = ["questions", "cards", "explain", "hints"]
        data = dict(course=self.course, mode="questions", formats=formats, topic="graph")
        self.assertEqual(self.client.post("/api/practice", json=data | {"formats": []}).status_code, 400)
        session = self.client.post("/api/practice", json=data).json
        self.assertEqual(session["formats"], formats)
        url = "/api/practice/" + session["_id"] + "/pdf"
        response = self.client.get(url)
        self.assertEqual(response.mimetype, "application/pdf")
        self.assertIn("Science_graph_Practice.pdf", response.headers["Content-Disposition"])

        def extract(response):
            pages = PdfReader(BytesIO(response.data)).pages
            return re.sub(r"\s+", " ", " ".join(p.extract_text() for p in pages))

        text = extract(response)
        self.assertIn("Flashcards & explanations", text)
        for item in session["items"]:
            for fragment in (
                item["prompt"],
                item["front"],
                item["answer"],
                item["explanation"],
                *item["hints"],
            ):
                self.assertIn(fragment, text)
        subset = extract(self.client.get(url + "?items=0"))
        self.assertNotIn(session["items"][1]["prompt"], subset)
        for indices in ("", "-1", "999", "1,xyz"):
            self.assertEqual(self.client.get(url + "?items=" + indices).status_code, 400)

    def test_reminder_feed(self):
        for changes in ({}, {"done": True}, {"reminder": -1}, {"due": "", "time": ""}):
            self.client.post("/api/tasks", json=self.task | changes)
        self.assertEqual(len(self.client.get("/api/reminders").json["tasks"]), 1)
        self.client.put("/api/profile", json=self.state()["profile"] | {"reminders": False})
        self.assertEqual(self.client.get("/api/reminders").json["tasks"], [])

    def test_document_to_practice(self):
        def upload(data, name):
            return self.client.post(
                "/api/documents", data=dict(course=self.course, file=(BytesIO(data), name))
            )

        self.assertEqual(upload(b"fake", "fake.pdf").status_code, 422)
        self.assertEqual(upload(b"xyz", "file.exe").status_code, 400)
        # Exercise Flask's multipart limit without spooling a large test body to disk.
        limit = self.app.config["MAX_CONTENT_LENGTH"]
        self.app.config["MAX_CONTENT_LENGTH"] = 1024
        try:
            self.assertEqual(upload(b"0" * 2048, "big.pdf").status_code, 413)
        finally:
            self.app.config["MAX_CONTENT_LENGTH"] = limit
        identity = upload(sample_pdf(), "networks.pdf").json["id"]
        self.assertEqual(upload(sample_pdf(), "networks.pdf").json["id"], identity)
        self.assertEqual(self.state()["tasks"], [])
        doc = "/api/documents/" + identity
        item = self.client.get(doc).json["suggestions"][0]
        review = dict(tasks=[self.task | dict(title="Edited title", index=0, due=item["due"])])
        self.assertEqual(self.client.post(doc + "/review", json=review).json["saved"], 1)
        self.assertEqual(self.client.post(doc + "/review", json=review).json["saved"], 0)
        task = self.state()["tasks"][0]
        self.assertEqual(task["title"], "Edited title")
        self.assertEqual(task["source"]["excerpt"], item["excerpt"])
        for mode in ("questions", "cards", "hints", "explain"):
            data = dict(course=self.course, document=identity, mode=mode, topic="graph", revision=True)
            response = self.client.post("/api/practice", json=data)
            self.assertEqual(response.status_code, 201)
            self.assertIn("vertices", response.json["items"][0]["explanation"])
        self.assertEqual(
            self.client.post("/api/practice", json=data | {"topic": "unrelated"}).status_code, 422
        )
        self.client.delete(doc)
        self.assertEqual(self.state()["practice"], [])
        self.assertEqual(self.state()["tasks"][0]["source"]["name"], "networks.pdf")

    def test_sample_cleanup_keeps_student_data(self):
        from studyflow.demo import initialize

        name = "studyflow_test_" + uuid4().hex
        client = self.app.extensions["mongo"]
        self.addCleanup(client.drop_database, name)
        db = client[name]
        initialize(db, True)
        db.tasks.insert_one({**self.task, "user": "local", "course": "course-0", "_id": "mine"})
        db.documents.insert_one(dict(user="local", course="course-1", _id="upload"))
        from studyflow.demo import remove_examples

        remove_examples(db)
        self.assertEqual(db.courses.count_documents({}), 2)
        self.assertEqual(db.tasks.count_documents({}), 1)
        self.assertEqual(db.documents.count_documents({}), 1)
        self.assertTrue(db.tasks.find_one({"_id": "mine"}))

    def upload_unit(self, unit="Unit 1", kind="material", course=None):
        document = BytesIO()
        with ZipFile(document, "w") as archive:
            archive.writestr(
                "word/document.xml",
                """<w:document xmlns:w="urn:word">
            <w:body><w:p><w:t>A graph is a collection of vertices and edges.</w:t></w:p>
            <w:p><w:t>A vertex is a point in a graph.</w:t></w:p></w:body></w:document>""",
            )
        document.seek(0)
        return self.client.post(
            "/api/documents",
            data=dict(
                course=course or self.course,
                kind=kind,
                title=unit + " Notes",
                unit=unit,
                file=(document, "reading.docx"),
            ),
        )

    def test_library_replace_and_remove(self):
        syllabus = self.upload_unit(kind="syllabus").json["id"]
        self.assertEqual(self.upload_unit(kind="syllabus").status_code, 409)
        key = self.upload_unit().json["id"]
        path = "/api/documents/" + key
        self.assertEqual(len(self.state()["documents"]), 2)
        self.assertNotIn("content", self.client.get(path).json)
        self.assertTrue(self.client.get(path + "/file").data.startswith(b"PK"))
        self.client.patch(path, json=dict(title="Graph notes", unit="Graphs"))
        self.assertEqual(self.client.get(path).json["unit"], "Graphs")
        for name in ("audio.mp3", "video.mp4", "renamed.png", "renamed.doc", "renamed.docx"):
            bad = self.client.put(path, data=dict(course=self.course, file=(BytesIO(b"invalid"), name)))
            self.assertIn(bad.status_code, (400, 422))
        self.assertEqual(self.client.get(path).json["title"], "Graph notes")
        self.client.post("/api/practice", json=dict(course=self.course, mode="cards", document=key))
        self.assertTrue(self.state()["practice"])
        saved = self.client.put(
            path, data=dict(course=self.course, unit="Unit 2", file=(BytesIO(sample_pdf()), "new.pdf"))
        )
        self.assertEqual(saved.json["id"], key)
        self.assertEqual(self.client.get(path).json["unit"], "Unit 2")
        self.assertEqual(self.state()["practice"], [])
        self.client.delete(path)
        self.assertEqual([d["_id"] for d in self.state()["documents"]], [syllabus])

    def test_count_and_missing_ai(self):
        key = self.upload_unit().json["id"]
        data = dict(course=self.course, mode="cards", documents=[key], kind="quiz", revision=True)
        for n in (0, 51, 1.5, False, "10"):
            self.assertEqual(self.client.post("/api/practice", json=data | dict(count=n)).status_code, 400)
        for n in (10, 20, 30, 50):
            result = self.client.post("/api/practice", json=data | dict(count=n)).json
            self.assertIn("of " + str(n), result["notice"])
        self.assertEqual(self.client.post("/api/practice", json=data | dict(count=1)).json["count"], 1)
        self.assertEqual(self.client.post("/api/attempts", json=data | dict(count=2)).status_code, 503)
        self.assertEqual(self.client.post("/api/guides", json=data).status_code, 503)

    def create_attempt(self, kind="quiz"):
        a = self.upload_unit().json["id"]
        b = self.upload_unit("Unit 2").json["id"]
        records = [
            dict(
                answer=term,
                prompt="Define " + term,
                explanation="Explain " + term,
                context="Text about " + term,
                filename="reading.docx",
                page=1,
                document=doc,
            )
            for term, doc in (("graph", a), ("vertex", b))
        ]
        with patch("studyflow.build_practice", return_value=(records, "local-ai", "")):
            result = self.client.post(
                "/api/attempts",
                json=dict(course=self.course, kind=kind, documents=[a, b], count=2, minutes=1),
            )
        self.assertEqual(result.status_code, 201)
        return result.json, "/api/attempts/" + result.json["_id"]

    def test_quiz_feedback_and_mistakes(self):
        quiz, path = self.create_attempt()
        self.assertNotIn("answer", quiz["items"][0])
        wrong = quiz["items"][0]["options"].index("vertex")
        data = dict(action="answer", index=0, value=wrong)
        self.assertEqual(self.client.patch(path, json=data | dict(index=1)).status_code, 409)
        row = self.client.patch(path, json=data).json
        self.assertFalse(row["items"][0]["correct"])
        self.assertEqual(row["items"][0]["answer"], "graph")
        self.assertNotIn("answer", row["items"][1])
        self.assertEqual(self.client.patch(path, json=data).status_code, 409)
        right = row["items"][1]["options"].index("vertex")
        row = self.client.patch(path, json=data | dict(index=1, value=right)).json
        self.assertEqual(row["score"], 1)
        self.assertTrue(row["items"][1]["correct"])
        self.assertEqual(self.client.get(path).json["answers"], [wrong, right])
        self.assertNotIn("items", self.state()["attempts"][0])
        self.client.delete("/api/documents/" + quiz["documents"][0])
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_exam_start_save_submit_and_expire(self):
        db = self.app.extensions["mongo"][self.app.config["MONGO_DB"]]
        for expired in (False, True):
            ready, path = self.create_attempt("exam")
            self.assertEqual(ready["items"], [])
            started = self.client.patch(path, json=dict(action="start")).json
            self.assertAlmostEqual(started["ends"] - started["serverTime"], 60, delta=3)
            data = dict(action="answer", index=0, value=started["items"][0]["options"].index("graph"))
            row = self.client.patch(path, json=data).json
            self.assertNotIn("answer", row["items"][0])
            if expired:
                db.attempts.update_one({"_id": ready["_id"]}, {"$set": {"ends": 1}})
                row = self.client.patch(path, json=data | dict(index=1)).json
            else:
                row = self.client.patch(path, json=dict(action="submit")).json
            self.assertEqual(row["status"], "finished")
            self.assertEqual(row["score"], 1)
            self.assertEqual(row["expired"], expired)
            self.assertIsNone(row["answers"][1])
            self.assertTrue(row["items"][1]["explanation"])
            db.attempts.update_one({"_id": ready["_id"]}, {"$set": {"user": "other"}})
            self.assertEqual(self.client.get(path).status_code, 404)
            self.assertEqual(self.client.delete(path).status_code, 404)

    def test_explanation_pdf_and_source_scope(self):
        key = self.upload_unit().json["id"]
        data = dict(course=self.course, documents=[key])
        self.app.config["STUDYFLOW_AI"] = "local"
        guide = dict(
            items=[
                dict(
                    source="S1",
                    term="graph",
                    explanation="A graph is a collection of vertices and edges. Each vertex is a point.",
                    recall="What is a graph?",
                    example="",
                )
            ]
        )
        with (
            patch("studyflow.installed", return_value=True),
            patch("studyflow.local_ai.generate", return_value=guide),
        ):
            result = self.client.post("/api/guides", json=data)
        self.assertEqual(result.status_code, 201, result.json)
        path = "/api/guides/" + result.json["_id"]
        pdf = self.client.get(path + "/pdf")
        self.assertIn("Science_Unit_1_Explanation.pdf", pdf.headers["Content-Disposition"])
        page = PdfReader(BytesIO(pdf.data)).pages[0].extract_text()
        for phrase in ("Science", "Unit 1", "reading.docx", "vertices"):
            self.assertIn(phrase, page)
        db = self.app.extensions["mongo"][self.app.config["MONGO_DB"]]
        db.documents.update_one({"_id": key}, {"$set": {"user": "other"}})
        self.assertEqual(self.client.get("/api/documents/" + key + "/file").status_code, 404)
        self.assertEqual(self.client.post("/api/guides", json=data).status_code, 404)
        db.guides.update_one({"_id": result.json["_id"]}, {"$set": {"user": "other"}})
        self.assertEqual(self.client.get(path + "/pdf").status_code, 404)

    def test_independent_sessions(self):
        for start in ("08:15", "13:20"):
            r = self.client.post(
                "/api/sessions", json=dict(planned="2029-05-22", title="Study", minutes=40, start=start)
            )
            self.assertEqual(r.status_code, 201)
        self.assertEqual({s["start"] for s in self.state()["sessions"]}, {"08:15", "13:20"})
        self.assertEqual(self.state()["tasks"], [])

    def test_perfect_quiz(self):
        quiz, path = self.create_attempt()
        for i, term in enumerate(("graph", "vertex")):
            value = quiz["items"][i]["options"].index(term)
            row = self.client.patch(path, json=dict(action="answer", index=i, value=value)).json
            self.assertTrue(row["items"][i]["correct"])
        self.assertEqual(row["score"], row["count"])

    def test_cleanup_preserves_replaced_example_and_archives_old_scope(self):
        db = self.app.extensions["mongo"][self.app.config["MONGO_DB"]]
        db.documents.insert_one(
            dict(_id="notes-0", course=self.course, user="local", name="Old.txt", pages=["Old"])
        )
        db.conversations.insert_one(
            dict(
                _id="older",
                user="local",
                scope=dict(course=self.course, document="notes-0", practice="", index=0),
                messages=[],
            )
        )
        path = "/api/documents/notes-0"
        r = self.client.put(
            path,
            data=dict(
                course=self.course, title="New notes", unit="Unit 3", file=(BytesIO(sample_pdf()), "new.pdf")
            ),
        )
        self.assertEqual(r.status_code, 200)
        self.assertTrue(self.client.get("/api/conversations/older").json["scope"]["archived"])
        from studyflow.demo import remove_examples

        remove_examples(db)
        self.assertEqual(self.client.get(path).json["title"], "New notes")

    def test_guide_rejects_unrelated_detail(self):
        from studyflow.guides import supported_sentences

        text = "A weighted graph assigns a numerical cost to each edge."
        related = "Each edge in the graph has a numerical cost."
        result = supported_sentences(
            related
            + " The graph uses Dijkstra's algorithm. Each edge has cost 10. The edge is mentioned in S1.",
            text,
        )
        self.assertEqual(result, related)

    def test_exam_retries_missing_source(self):
        from studyflow.practice import build

        docs = [
            dict(
                _id="a",
                name="a.docx",
                pages=[
                    "A queue is a collection of elements in arrival order. A stack is a collection of elements in reverse order."
                ],
            ),
            dict(
                _id="b",
                name="b.docx",
                pages=[
                    "A derivative is the rate of change of a function. A tangent is a line that touches the curve at a point."
                ],
            ),
        ]

        def first_file_only(instruction, data, schema):
            items = []
            for source, line in data["passages"].items():
                if len(data["passages"]) > 2 and "collection" not in line:
                    continue
                answer = line.split()[1]
                items.append(
                    dict(
                        source=source,
                        answer=answer,
                        question="What term fits " + line.split(" is ")[1],
                        front=line.split(" is ")[1],
                        explanation=line,
                        hint1="Consider the definition.",
                        hint2="Think about its use.",
                    )
                )
            return dict(items=items)

        with patch("studyflow.local_ai.generate", side_effect=first_file_only):
            # Force a retry on the second source when the first call returns two from A.
            docs[1]["pages"][0] += (
                " A gradient is a vector of partial derivatives. An integral is the signed area under a curve."
            )
            items, _, notice = build(docs, "", True, 2, True)
        self.assertEqual({item["document"] for item in items}, {"a", "b"})
        self.assertEqual(len(items), 2)
        self.assertEqual(notice, "")
