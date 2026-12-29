"""First-run examples and a text-based handout for trying the upload flow."""
from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from textwrap import wrap

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from .material import suggestions

COURSES = [
    ("Computer Science", "violet", "Data Structures", [
        "A stack is a linear data structure that removes the most recently added element first.",
        "A queue is a collection that removes elements in the order in which they arrived.",
        "A binary tree is a hierarchy in which each node has at most two children.",
        "A hash table uses a hash function to map a key to a storage location.",
        "Breadth-first search explores all neighbors of a node before visiting the next level.",
        "Recursion is a technique in which a function calls itself on a smaller instance of a problem."
    ]),
    ("Mathematics", "blue", "Calculus Essentials", [
        "A derivative measures the instantaneous rate of change of a function.",
        "A definite integral represents the signed area between a curve and the horizontal axis over an interval.",
        "A critical point is a point in the domain where the derivative vanishes or does not exist.",
        "A tangent line is a line that matches the slope of a differentiable curve at a point."
    ]),
    ("Psychology", "orange", "Memory and Attention", [
        "Working memory is the system that temporarily holds and manipulates information during a task.",
        "Selective attention is the process of focusing on a stimulus while filtering distractions.",
        "Retrieval practice involves recalling information from memory to strengthen later recall.",
        "The spacing effect describes how learning improves when study sessions are distributed over time."
    ]),
    ("Physics", "green", "Forces and Motion", [
        "Velocity is the rate of change of position with respect to time.",
        "Acceleration measures the rate of change of velocity with respect to time.",
        "Inertia is the tendency of an object to resist changes in its velocity.",
        "Momentum is the product of the mass and velocity of an object."
    ])
]

# title, course, deadline offset, minutes, priority, optional time
TASKS = [
    ("Data Structures Assignment", 0, 0, 60, "high", "23:59"),
    ("Calculus Problem Set", 1, 0, 45, "medium", "23:59"),
    ("Cognitive Psychology Essay", 2, 1, 90, "high", ""),
    ("Physics Lab Report", 3, 2, 60, "medium", ""),
    ("Algorithm Analysis Quiz", 0, 3, 30, "low", ""),
    ("Linear Algebra Worksheet", 1, 4, 45, "medium", ""),
    ("Memory and Attention Notes", 2, 5, 30, "low", ""),
    ("Mechanics Revision", 3, 6, 50, "medium", ""),
    ("Graph Theory Exercises", 0, 8, 45, "low", ""),
    ("Limits Worksheet", 1, -1, 30, "high", ""),
]
DONE = ["Array Exercises", "Integration Quiz", "Perception Notes", "Kinematics Diagram",
        "Sorting Lab", "Continuity Worksheet", "Learning Journal", "Energy Exercises",
        "Binary Tree Diagram", "Vectors Tutorial", "Reading Reflection", "Forces Quiz"]


def sample_pdf():
    out = BytesIO()
    pdf = canvas.Canvas(out, pagesize=A4)
    pdf.setTitle("StudyFlow | Networks and Graphs")
    def line(x, y, text, size=12, color="#2B2943", bold=False):
        pdf.setFillColor(HexColor(color))
        pdf.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        pdf.drawString(x, y, text)
    pdf.setFillColor(HexColor("#F0EEFF"))
    pdf.rect(0, 670, 596, 172, fill=1, stroke=0)
    line(52, 784, "STUDYFLOW    /    COMPUTER SCIENCE", 11, "#6548D8", True)
    line(52, 730, "Networks and Graphs", 30, bold=True)
    line(52, 699, "Lecture notes and coursework", 13)
    line(52, 620, "Key concepts", 18, bold=True)
    y = 584
    for text in [
        "A graph is a collection of vertices and edges that represents relationships between objects.",
        "A vertex is a single point in a graph that represents an object such as a city.",
        "An edge is a connection between two vertices, such as a road between cities.",
        "A path is a sequence of vertices connected by edges.",
        "A weighted graph assigns a numerical cost to each edge, such as the distance between cities."
    ]:
        for sentence in wrap(text, 82):
            line(52, y, sentence)
            y -= 18
        y -= 14
    line(52, 312, "Coursework", 18, bold=True)
    for i, (name, days) in enumerate([("Graph Traversal Assignment", 3), ("Networks Quiz", 7)]):
        due = date.today() + timedelta(days=days)
        line(52, 275-i*34, f"{name} - Due {due:%B %d, %Y} at 5:00 PM", 12, bold=True)
    line(52, 207, "Routing Project - Due date TBD", 12, bold=True)
    line(52, 76, "StudyFlow     /     Sample course handout", 10, "#67647B")
    line(522, 76, "01", 10, "#67647B")
    pdf.showPage()
    pdf.save()
    return out.getvalue()


def initialize(db, demo):
    db.attempts.create_index([("user", 1), ("created", -1)])
    db.guides.create_index([("user", 1), ("created", -1)])
    db.sessions.create_index([("user", 1), ("planned", 1)])
    db.conversations.create_index([("user", 1), ("created", -1)])
    db.courses.create_index([("user", 1), ("key", 1)], unique=True)
    db.tasks.create_index([("user", 1), ("due", 1), ("done", 1)])
    db.documents.create_index([("user", 1), ("course", 1)])
    db.practice.create_index([("user", 1), ("created", -1)])
    if db.users.find_one({"_id": "local"}):
        return
    now = datetime.now(timezone.utc).isoformat()
    if demo and not any(db[c].find_one({"user": "local"}) for c in ("courses", "tasks", "documents")):
        for i, (name, color, title, notes) in enumerate(COURSES):
            course = f"course-{i}"
            db.courses.insert_one(dict(_id=course, user="local", name=name, key=name.casefold(), color=color))
            pages = ["\n".join(notes)]
            db.documents.insert_one(dict(_id=f"notes-{i}", user="local", course=course, name=title + ".txt",
                                         pages=pages, count=1, created=now, suggestions=suggestions(pages)))
        completed = [(name, i % 4, -1 - i, 30, "medium", "") for i, name in enumerate(DONE)]
        for index, (title, i, offset, minutes, priority, time) in enumerate(TASKS + completed):
            due = (date.today() + timedelta(days=offset)).isoformat()
            db.tasks.insert_one(dict(_id=f"demo-{index}", user="local", title=title, course=f"course-{i}",
                                     due=due, time=time, minutes=minutes, priority=priority, reminder=1440,
                                     done=index >= len(TASKS), source=None, created=now, planned=""))
    db.users.insert_one(dict(_id="local", name="Alex Morgan" if demo else "Student", hasDemo=demo,
                             defaultReminder=1440, reminders=True, dailyMinutes=180, start="16:00"))


def remove_examples(db):
    """Target only reserved seed IDs. Keep any course a student has started using."""
    owner = {"user": "local"}
    # A user may have replaced a sample through the library. Preserve that upload.
    reserved = [f"notes-{i}" for i in range(len(COURSES))]
    notes = db.documents.distinct("_id", {**owner, "_id":{"$in":reserved}, "hasOriginal":{"$ne":True}})
    tasks = [f"demo-{i}" for i in range(len(TASKS) + len(DONE))]
    db.tasks.delete_many({**owner, "_id": {"$in": tasks}})
    db.practice.delete_many({**owner, "documents": {"$in": notes}})
    db.attempts.delete_many({**owner, "documents": {"$in": notes}})
    db.guides.delete_many({**owner, "documents": {"$in": notes}})
    db.documents.delete_many({**owner, "_id": {"$in": notes}})
    for i in range(len(COURSES)):
        course = f"course-{i}"
        if not any(c.find_one({**owner, "course": course}) for c in (db.tasks, db.documents, db.sessions)):
            db.courses.delete_one({**owner, "_id": course})
    db.users.update_one({"_id": "local"}, {"$set": {"hasDemo": False}})
