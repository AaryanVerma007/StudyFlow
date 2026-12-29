# StudyFlow

A personal assignment tracker and study planner built with Flask, MongoDB, HTML, CSS and vanilla JavaScript. It runs on your own computer. The UI, fonts, icons, PDF parsing and practice generation all work locally.

## Start on this Windows PC

1. Open `C:\Users\aarya\Coding File\StudyFlow` with **File → Open Folder** in any editor.
2. Double-click **Start StudyFlow.bat**. It starts the server and opens [StudyFlow](http://127.0.0.1:5050/) in your browser. Leave the terminal open while studying.
3. Choose **Create account**. To keep an older StudyFlow workspace, run **Link Existing Workspace.bat** in the project folder, expand **Bring in my existing StudyFlow data**, and enter the 15-minute code before registering. A blank code gives you a separate empty account. A workspace can be linked once. If you already created a blank account, sign out and register the old workspace using another email.
4. Use the sun or moon beside the bell to switch themes. StudyFlow remembers your choice in your student profile and in this browser.
5. Select **Professor** to use the free local model. The first question starts Qwen3 on this PC. No provider account, API key or manual model launch is needed.
6. To stop the server, press **Ctrl+C** in its terminal. Your data stays in MongoDB. On this PC, Windows desktop reminders run separately.

You can also start the configured environment directly from PowerShell.

```powershell
Set-Location -LiteralPath 'C:\Users\aarya\Coding File\StudyFlow'
.\.venv\Scripts\python.exe app.py
```

Open the local URL printed in the terminal. The HTML template needs the Flask API. A static preview extension cannot serve the application by itself.

## Accounts and recovery

Save the recovery code shown after registration in a safe place. Use **Forgot password?** with your email and that code. Resetting a password signs out every session for your account and replaces the code. While signed in, click your name and choose **Replace recovery code** to get a new one with your current password. Recovery works offline. There is no reset by email.

**Remember me** keeps this browser signed in for up to 30 days. Otherwise the cookie lasts for the browser session and expires on the server after 12 hours. Sign out through the profile menu on shared computers. StudyFlow hashes passwords with Argon2id. The browser receives a random HttpOnly session cookie. MongoDB stores only hashes of session tokens and recovery codes.

## Setup on another machine

Use Python 3.14, a running MongoDB Community Server or a MongoDB Atlas connection, and a current browser. This project was tested on Windows with Python 3.14. No Node.js build, AI key or mail service is required.

### Database

- **Windows** — Install MongoDB Community Server as a service. In Windows Services, start **MongoDB Server**. In PowerShell, check it with `Get-Service -Name MongoDB`. A separate Compass installation is optional.
- **Local server on another platform** — Start MongoDB using your platform's service manager, or run `mongod --dbpath ./data --bind_ip 127.0.0.1` in a separate terminal after creating the data directory.
- **Atlas** — Create a database user with read and write access to the intended database. Permit your computer's IP in the Atlas network settings. Put the connection string in your private `.env` and set `MONGO_DB` separately. With Atlas, the original uploaded documents, extracted text, answers and planner records are stored on that server.

The default MongoDB URI is `mongodb://127.0.0.1:27017/`. StudyFlow creates the database, indexes and collections on first use. Use a dedicated database name. The application never needs administrator credentials.

### Install and run

From the project root in PowerShell, use the following commands for a **fresh installation**.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe app.py
```

On macOS or Linux, use the equivalent commands.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env
.venv/bin/python app.py
```

The environment file is optional when using the defaults. Preserve an existing `.env` when updating the project. Create a new virtual environment when moving the folder to another computer.

| Variable | Default | Purpose |
| --- | --- | --- |
| `MONGO_URI` | `mongodb://127.0.0.1:27017/` | PyMongo connection URI, kept on the server |
| `MONGO_DB` | `studyflow` | Dedicated database name |
| `DEMO_DATA` | `true` | Seed examples only in the optional workspace available through the local linking script |
| `PORT` | `5050` | Local Flask port |
| `STUDYFLOW_AI` | `local` | `local` for free Qwen, `tools` for built-in study tools, or `openai` for opt-in cloud chat |
| `OPENAI_API_KEY` | Blank | Optional key used only when `STUDYFLOW_AI=openai` |
| `OPENAI_MODEL` | `gpt-5.4-mini` | Model for the optional cloud provider |

Register without a linking code for a private, empty workspace. Restart the server and any Windows reminder task after changing database settings. Existing environment variables take precedence. Keep `.env` and credentials private.

## Windows desktop reminders

Under **Settings**, enable **Show reminders** and **Windows desktop alerts**, save and reopen Settings. Use **Test desktop alert** to check the pop-up and sound. Choose **Remind me** when adding or editing a task. Choose **Off** to silence that task.

On this PC only the most recently signed-in account receives desktop alerts. Sign out to stop alerts for the active session. Choose **Remember me** for reminders across browser restarts. When that session expires, sign in again.

The Windows scheduled task **StudyFlow Desktop Reminders** starts when you sign in. It checks MongoDB about every five seconds, including after the browser and Flask close. It shows a desktop pop-up for 25 seconds with a short tone at your selected reminder time. An unfinished task gets one urgent warning with less than ten minutes remaining. If the first check is already inside that window, you get just the urgent warning. Simultaneous alerts share a tone. Completed and expired tasks are skipped.

The PC must be awake, your account signed in and the database reachable. Keep audio on to hear the beep. Pop-ups appear on the interactive desktop. They are temporary and are not stored in Windows Notification Center. A missed reminder can appear after waking if the deadline is still in the future.

On a new Windows installation, install Python with Tcl/Tk and set up the project first. Run the desired command in PowerShell from the project folder. **Enable** registers the task for the current user and starts it. **Disable** stops and removes the task. Disable it before moving the project, then enable it in the new folder.

```powershell
& '.\Desktop Reminders.ps1' Enable
& '.\Desktop Reminders.ps1' Status
# To remove the scheduled task, run the following command without the leading #.
# & '.\Desktop Reminders.ps1' Disable
```

If the status stays offline, check the MongoDB service, the Windows Task Scheduler entry and `reminder-worker.log` in this folder. When the worker is offline or desktop alerts are disabled, the open page handles urgent warnings and browser sound.

## Professor

Open **Professor** from the sidebar, or choose **Ask Professor** in a document or practice question. Select a course or document to narrow the conversation. Try “What is due first?” or “I have two hours today. Help me plan them.” Use the suggested buttons to open a task, check source pages or start practice. **Enter** sends a question. **Shift+Enter** adds a line. You can type a draft while the answer streams.

**History** lets you reopen or delete a saved chat. MongoDB keeps the ten most recently created conversations for this student. A new chat counts after the first completed exchange. Creating an eleventh automatically removes the earliest one. Reopening an old chat keeps its original creation date. **New chat** and changing the selected material start fresh without deleting earlier messages. If you remove a source, earlier chat text can still contain excerpts. Delete the conversation separately to remove that copy.

### Exam preparation and tutoring

Choose a course and use **Prepare for an Exam**. Edit the suggested message to include the exam date and available hours. Professor uses accessible notes, the syllabus, unfinished sessions, assignment deadlines and your results. The initial preview covers up to 14 days or 50 sessions. Use **Why this?** to see the budget and focus areas. Review changes, edit times and choose which resources to generate before **Approve**. **Reject** leaves the planner unchanged. Reopen a saved conversation to access completed materials or retry failed ones without booking the same sessions twice. A mock exam clock starts only when you start the test.

Try “Add an assignment called Report due tomorrow at 4 pm”, “Change priority to high for Report” or “Schedule a study session called Review tomorrow at 5 pm for 30 minutes”. Give the exact title when moving an existing session. Confirm the parsed date, time and subject in the preview. All times follow the computer's local clock.

**Tutor me** presents one question at a time. Try an answer for progressively stronger hints or choose **Explain now**. **My progress** reports performance based on recent completed quizzes and exams. **Review mistakes** uses previous incorrect answers. Under **Learning progress** in Practice, click a topic to retry it with revision enabled. Low confidence or a score below 70% puts a topic in Review. Strong requires at least two graded answers and 85% accuracy.

Click your name for **Learning preferences** and **AI privacy & documents**. Choose preferred study hours, duration, question types, difficulty, goals and the language and length of Professor’s explanations. You can disable personalization, clear preferences, and limit the documents that Professor uses. A course selection further narrows the allowed documents. Manual Practice selections remain under your direct control. Removing access does not erase earlier messages. Delete those from History.

### Free local model

**Local AI · Qwen3 4B** is the default for Professor and Practice. It works offline with the local MongoDB installation. A question or practice request starts a private model process on this PC. First startup can take about a minute. Follow-up replies usually arrive faster. StudyFlow stops the model after five minutes of inactivity to free memory. Check important details against the source pages.

The app uses [Qwen3 4B Instruct 2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) in [Unsloth's Q4_K_M GGUF format](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF). It runs with signed CPU and Vulkan components from [Ollama for Windows](https://github.com/ollama/ollama/releases/tag/v0.40.26). The server is restricted to this PC, starts in offline mode and uses a temporary credential generated by Flask. No other Ollama installation or account is needed. The optional AI files are in `local-ai/`, outside the web-accessible folder and excluded from Git.

On a new Windows x64 PC with Python 3.11 or newer, double-click **Setup Free AI.bat** once after setting up StudyFlow. This downloads about 2.57 GB, checks the file hashes and installs the components in this folder. Then reload StudyFlow. Internet access is needed for the initial download. Use a current GPU driver for faster replies. The runtime can also use the CPU. On other systems the planner and built-in study tools still work.

**Built-in tools · No AI** labels built-in planning, flashcards, notes and guided hints. These are available if the model is missing or unavailable. A failed local request never switches to a paid service. You can also set `STUDYFLOW_AI=tools` to disable model calls.

### Local document search

**Setup Free AI.bat** also installs the pinned, quantized [MiniLM-L6-v2 encoder](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) for semantic search. Run `.venv\Scripts\python.exe setup_search.py` to install just the search files. StudyFlow indexes uploaded documents by page and section, then ranks excerpts with keyword, abbreviation and semantic matches. Older files are indexed when used. With no encoder, keyword search still works. Restart after repairing a broken model installation. Each citation points to the extracted text so you can verify the original.

### Optional cloud chat

Cloud requests require both `STUDYFLOW_AI=openai` and `OPENAI_API_KEY` in the private `.env` file. Reload the page after changing these settings. Each account starts in local-only mode. To opt into cloud chat, switch off local-only mode in AI privacy and review the context shown before approving each request. This option may incur API charges. Cloud chat does not replace the local model required for interactive quizzes and explanations. In this mode, sending a question can share the question, up to four recent exchanges and relevant study data with OpenAI, including deadlines, planned study times, preferences, practice information and up to four text excerpts. Flask requests `store=false`. Uploading a PDF alone does not call the provider. No live weather source is configured.

## Try a complete study session

1. In **Documents**, download the sample PDF. The handout contains five concepts, two dated tasks and one unresolved deadline. Its dates are relative to the day you download it.
2. Choose **Upload Study Material**, select Computer Science or create a course using **+** beside My courses. Give the handout a display name and unit, then upload it.
3. Compare the suggested tasks with their page excerpts. Choose individual rows or use **Select All** and **Clear All**, edit a date or estimate, then select **Save selected**. Unresolved dates start unchecked. Selecting every suggestion includes those undated tasks, without inventing a date.
4. The planner opens on the first selected assignment's study day. Edit an assignment block to change its date, estimated minutes, priority or reminder. Completing that block marks the assignment complete.
5. In **Documents**, choose **Practice** on that PDF. Enter `graph`, select **Guided hints** or **Select All** and generate a set. Use **Study format** to switch between your chosen formats. Reveal both hints and the answer, then use the page reference to check the original text.
6. Choose **Download PDF** to export every item. To print a subset, expand **Choose PDF items** and use the individual checkboxes, **Clear All** or **Select All**. The count describes the current selection. The download icon in **Recent practice** always exports the complete set. Each PDF includes questions, hints, flashcard fronts and backs, answers, explanations and source references.

## How it works

- **My tasks → Add task** — Enter the assignment, course, deadline, priority, reminder and completion status. The existing automatic schedule reserves 30 minutes for a new assignment. You can adjust the block in the planner. Changing an assignment in My tasks preserves any existing study date and estimate.
- **Study planner → Add Session** — Specify a topic or activity, day, start time and duration in minutes. The course is optional. Each session reserves its own time. Flexible work is scheduled around these entries. Open a block to edit or delete it, or check it off to finish. Sessions stay separate from assignments and have no deadlines or reminders.

- **Dashboard and tasks** — Upcoming includes today's unfinished tasks until their deadlines. Overdue and completed are separate. Use the summary cards, course list, filters, sorting and **Ctrl+K** or **Cmd+K** search. Tasks without deadlines stay in the queue. The greeting cycles through local illustrations every nine seconds. It retains the landscape if an image fails or reduced motion is enabled.
- **Courses** — Open **My courses** and select **Remove Course** on the course card. Check the name and counts, then confirm or cancel. Removal permanently deletes the course, its tasks and reminders, its documents and practice sets using the course or its documents, including shared sets. If you move a task to a different course first, it stays but loses its link and excerpt from the deleted course.
- **Study plan** — Incomplete tasks are ordered by due date, due time and priority. Explicit study dates reserve time first. The planner fills daily blocks starting at the preferred time. Each task occupies one block. Oversize tasks and manually booked days can exceed the daily target. The planner flags conflicts, carries missed work forward, and recalculates when tasks change. Use smaller tasks for projects spread across several days.
- **Reminders** — The bell highlights upcoming and overdue tasks within their chosen window. It refreshes every 30 seconds while the page is active and when you return. Choose the due date, 1 or 3 hours, 1 or 2 days, 1 week, or Off. A date without a time runs through the end of that day. Times are local to your PC.
- **Urgent deadlines** — The app displays a warning with less than ten minutes left. While the Windows worker handles sound and desktop alerts, StudyFlow keeps its in-app warning visible. For browser fallback, click or tap in StudyFlow to allow audio. Select **Settings → Enable browser notifications** where supported. The in-app warning still works if you decline.
- **Oversized PDFs** — Files over the 10 MB limit display a link to [Adobe Acrobat’s PDF compressor](https://www.adobe.com/acrobat/online/compress-pdf.html). The link opens a separate site. Only you can choose a file there. For sensitive documents, compress locally. Select the smaller copy in StudyFlow and upload again.
- **Documents** — Each course has one syllabus and any number of named study files. Upload PDFs with selectable text, DOC (Word 97–2003), DOCX, JPG, JPEG or PNG. The limit is 10 MB per file, 120 pages or text sections and 500,000 characters. For scanned PDFs, StudyFlow renders pages with little selectable text and uses local Windows OCR. Images also use Windows OCR with the installed recognition languages. Word files use text extraction without launching Office. Page numbers for Word files refer to extracted sections. Check the text and deadline suggestions in View. The app stores new uploads and their text in MongoDB. Older records contain text only. Use Replace to add the original file, or Rename to update its display name and unit without losing results.
- **Practice → Study sets** — Choose a course or document, add an optional topic, select one or more formats and request 10, 20, 30 or a custom 1–50 items. The local model works in batches. Large requests can take several minutes. The app checks each accepted answer against its source and labels any text-based recall exercises added by the built-in tools. Short or very specific material may yield fewer distinct questions. Try a shorter topic or more detailed notes. The most recent 30 sets appear in Recent practice.
- **Question practice** — Choose a course, then select whole units, individual documents or all files. Choose Easy, Medium, Hard or adaptive Mixed difficulty and open Question types to filter the seven available formats. Numerical questions use explicit values in your notes. Short answers require the source phrase. Submit one answer at a time for feedback and optionally rate confidence. Recent question prompts and passages are excluded by default. Enable revision to include them again. After the last answer choose **Review Mistakes** or open a saved result later. A single question can use an exact missing phrase when there are no other answer choices.
- **Exam Prep** — Combine documents from multiple courses. Choose 10, 30, 90 or a custom 1–240 minutes. Request at least one question per selected document. **Start exam** starts the timer. Answers are saved as you work. Closing the window leaves the clock running. Reopen a test to resume it, submit early or view scores and explanations. The PC enforces the deadline and grades saved answers when time expires, including on next access after a restart.
- **Explanations** — Choose **Explain** on a file or select one or more sources in Practice. Review linked excerpts, highlighted key terms, examples when supported and self-check questions. Choose **Download Explanation PDF**. For lengthy material, request focused guides for individual topics. The most recent 30 guides appear in Saved explanations.
- Interactive questions, exams and guides require **local Qwen**. No paid API key is needed. Keep the tab open during generation. Check AI explanations against the cited excerpts, especially after OCR.
- **Deletion** — Removing or replacing a document removes linked practice sets, interactive sessions, exams and guides, including cross-course results. Tasks retain the saved source name, page and short excerpt until separately deleted.
- **Privacy** — The app restricts records to the signed-in account and listens on loopback. Keep the Windows account, database and application folder private. Anyone with direct access to MongoDB or the Python files can bypass application controls. This is a desktop installation, unsuitable for public exposure. Back up MongoDB separately from the project files.

## Project map

| File or folder | Contents |
| --- | --- |
| `app.py`, `launch.py`, `Start StudyFlow.bat` | Flask entry point and Windows browser launcher |
| `studyflow/__init__.py` | API, input validation, database access and error responses |
| `studyflow/accounts.py`, `static/js/account.js` | Authentication, recovery, privacy and learning settings |
| `studyflow/retrieval.py`, `studyflow/adaptive.py` | Passage indexing, semantic ranking and quiz diversity |
| `studyflow/coach.py`, `studyflow/workflow.py`, `static/js/coaching.js` | Intent classification, tutoring, proposals and explicit approval |
| `studyflow/professor.py`, `static/js/professor.js` | Course context, local tools, AI adapter and conversation UI |
| `studyflow/conversations.py`, `studyflow/practice.py` | Saved conversations, streamed replies and page-grounded practice |
| `studyflow/local_ai.py`, `Setup Free AI.bat`, `setup_local_ai.py` | On-demand Windows inference, model download and verification |
| `Desktop Reminders.ps1`, `reminder_worker.py`, `studyflow/desktop.py` | Windows sign-in task, pop-ups, sound and deadline checks |
| `studyflow/uploads.py`, `studyflow/ocr.ps1` | Word and image reading |
| `studyflow/assessments.py`, `studyflow/guides.py` | Interactive tests, server grading and detailed explanations |
| `studyflow/material.py` | PDF reading, deadline detection and study aids |
| `studyflow/exports.py`, `studyflow/fonts/` | Practice PDF layout and embedded DejaVu fonts with license |
| `studyflow/demo.py` | Indexes, seed data and downloadable sample handout |
| `templates/index.html` | Accessible application shell |
| `static/js/` | UI actions, views, dialogs, scheduling and reminder logic |
| `static/` | Styles, original illustrations, local fonts, icon sprite and licenses |
| `tests/` | PDF, practice, reminder, planner, Professor and MongoDB tests |

MongoDB uses `users` (profile and preferences), `courses` (name and color), `documents` (course files, units, pages and suggestions), `attempts` (answers and exam deadlines), `guides` (revision explanations), `tasks` (assignments), `sessions` (scheduled study blocks), `conversations` (chat context and messages), `practice` (saved questions and supporting excerpts) and `desktop` (worker heartbeat and test requests). Account IDs are random except for the optional linked workspace named `local`. The app also uses `accounts`, `logins`, `links`, `limits`, `chunks`, `proposals`, `previews` and `tutors`. Login, rate-limit, linking and cloud-preview records have expiry indexes.

The frontend loads `GET /api/state`. The endpoints under `/api/courses`, `/api/tasks`, `/api/documents`, `/api/practice`, `/api/attempts`, `/api/guides` and `/api/profile` manage records. The upload endpoint accepts multipart fields `course`, `kind`, `title`, `unit` and `file`. Only `POST /api/documents/<id>/review` saves imported tasks. Write requests include the `X-StudyFlow: 1` header. JSON errors use the `error` field.

## Verification and troubleshooting

The browser checks `GET /api/reminders` for unfinished tasks with reminders enabled. `GET /api/practice/<id>/pdf` returns the entire set as an attachment. Optional `?items=0,2` selects items by zero-based index. Course removal requires a DELETE request with the current course name in the JSON field `confirm`.

Run the test suite from the project root.

```powershell
$env:TEST_MONGO_URI = 'mongodb://127.0.0.1:27017/'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Integration tests use randomly named `studyflow_test_*` databases and drop those test databases on completion. Without `TEST_MONGO_URI`, only the unit tests run. Provider tests simulate local and cloud responses and require no API key.

- **Database connection failed** — Check the MongoDB service, port and URI, then select Try again. For Atlas, also check the allowed network and database user.
- **Port in use** — Close the previous server or choose a different `PORT` in `.env`.
- **Missing package** — Re-run the dependency installation using the project environment's Python.
- **No suggested deadlines** — Read the extracted text in Documents and add a manual task if needed.
- **Unclear date** — Check the original document before entering the date. A blank due date does not trigger reminders.

Inter and Manrope fonts are bundled under the SIL Open Font License. The Lucide icon subset and its license are in `static/`.
