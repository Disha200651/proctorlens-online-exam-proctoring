You are a senior full-stack engineer. Build "ProctorLens", a web-based online exam creation and proctoring platform for schools and institutions.

## 1. Tech stack
- Frontend: HTML5, CSS3, vanilla JavaScript (no frameworks). Responsive, clean UI inspired by Google Forms.
- Backend: Python 3.11+, Django 5 + Django REST Framework (REST APIs only; the frontend talks to the backend via fetch/AJAX).
- Database: MySQL 8 (use Django ORM and migrations).
- Auth: JWT (SimpleJWT) with role-based permissions (Admin, Teacher, Student).
- Video: browser MediaRecorder API, uploaded in chunks to the backend. Store files in local /media in dev, with a storage abstraction so S3 can be swapped in.
- Optional/extra: Redis + Celery for background tasks (auto-submit, video processing), django-cors-headers, python-decouple for .env settings, Docker + docker-compose.

## 2. User roles
1. Admin: manages teachers, students, classes/batches, and sees all exams and recordings.
2. Teacher: creates and manages exams, assigns them to classes/students, and reviews results and recordings.
3. Student: attempts assigned exams and views results.

## 3. Teacher features
- Create an exam in a Google Forms-like builder: title, description, instructions.
- Add MCQ questions (single correct answer) with 2-6 options, marks per question, optional negative marking, optional image per question, and mark the correct option.
- Add, edit, delete, duplicate, and reorder questions (drag and drop).
- Set the total exam duration (timer in minutes).
- Set the schedule: start date/time and end date/time (the window in which students may begin). Show times in the institution's timezone (Asia/Kolkata).
- Settings: shuffle questions, shuffle options, passing marks, show results immediately (yes/no), show answer key after submission (yes/no), max attempts (default 1), camera mandatory (yes/no).
- Preview mode: the teacher can take the exam exactly as a student would, without saving any attempt data.
- Publish/unpublish: assign to a class/batch or selected students. A published exam cannot have its questions edited once any student has started (show a warning).
- Teacher dashboard: list of exams (Draft/Scheduled/Live/Completed), per-exam stats (attempted, not attempted, average, highest, lowest), a student-wise results table, and each student's recording with a video player and event log (see section 5). Export results to CSV/Excel.

## 4. Student features
- Login and dashboard showing Upcoming, Live, and Completed exams.
- Before the exam: instructions page, system check (camera + microphone permission, internet check), consent checkbox for recording, then "Start Exam" (enabled only within the scheduled window).
- Exam rules:
  - Only ONE question is shown at a time.
  - Only a "Next" button; there is NO Previous button and no question navigator that allows going back. The last question shows "Submit".
  - Once Next is clicked, the answer is saved to the server and cannot be changed.
  - A visible countdown timer. The timer is server-authoritative: the server stores start time and end time, and the client syncs with it. A page refresh must not reset the timer.
  - A student who joins late gets only the remaining time, never beyond the exam end window.
  - Auto-submit when the time ends.
  - If the browser is refreshed or reconnects, resume from the current question, never an earlier one.
- After submission: a "Thank you" page, then the score/result and the answer key (correct vs. selected answers) if the teacher enabled it.
- Students can view past results and answer keys from the dashboard.

## 5. Proctoring and recording
- Camera (and mic) recording starts when the exam starts and stops on submit. Record in WebM using MediaRecorder, in 10-second chunks, uploaded to the backend as they are produced (so nothing is lost if the browser crashes). The backend merges the chunks into one file per attempt.
- If the camera is blocked or disconnected mid-exam: pause the exam, show a warning, and log the event.
- Log suspicious events with timestamps: tab switch / window blur, fullscreen exit, copy/paste/right-click attempts, camera off, multiple faces or no face detected (use face-api.js or MediaPipe, client side), internet disconnect.
- Force fullscreen during the exam. Disable right-click, copy, paste, and text selection on exam pages.
- Show the teacher a timeline of these events on the recording page, with a warning count and an optional auto-submit after N violations (configurable by the teacher).
- Teacher dashboard: a per-exam list of all students with a video player for each attempt, the flagged events, and a "mark as reviewed / suspicious" option.
- Note: camera access requires HTTPS (or localhost in development).

## 6. Database design (MySQL)
Design normalized tables with proper foreign keys and indexes, at minimum:
User (role), Institution, Class/Batch, StudentProfile, Exam, Question, Option, ExamAssignment, Attempt (status, started_at, ends_at, submitted_at, score), Answer, RecordingChunk/Recording, ProctorEvent, AuditLog.
Provide an ER diagram (Mermaid) and Django models.

## 7. API
Provide REST endpoints (versioned, /api/v1/), with serializers, permissions, pagination, and consistent error responses, for: auth (login, refresh, logout, change/reset password), user and class management, exam CRUD, questions CRUD and reorder, publish/unpublish, preview, student exam list, start attempt, get current question, submit answer and move next, submit exam, upload recording chunk, log proctor event, results, answer key, teacher dashboard stats, recordings list, and CSV export. Include Swagger/OpenAPI docs (drf-spectacular).

## 8. Security and integrity
- Never send correct answers to the client during the exam; deliver them only after submission and only if allowed.
- Serve only one question per API call, and enforce the "no going back" rule on the server (not just the UI).
- Server-side validation of time windows and attempt limits.
- Role-based access control; students can only access their own data, and recordings are accessible only to the teacher who owns the exam and to admins (use signed or authorized URLs).
- Password hashing, CSRF/CORS configuration, rate limiting on login, input validation, and protection against SQL injection and XSS.
- Consent and privacy: a recording consent notice and a configurable retention period (auto-delete recordings after N days).

## 9. Other requirements
- Email notifications (exam published, reminder before the exam, result available).
- Bulk student upload via CSV.
- Question import via CSV/Excel.
- Admin panel via Django admin for emergencies.
- Handle edge cases: network loss, double login on two devices (block it), browser crash, camera failure, clock manipulation on the client, and simultaneous submissions.
- Basic performance: indexed queries, pagination, and the ability to handle a few hundred concurrent students.
- Logging and an audit trail for key actions.
- Unit tests for the core logic (timer, one-way navigation, scoring) and API tests.

## 10. Deliverables
1. Folder structure (frontend/ and backend/).
2. Setup instructions (requirements.txt, .env.example, MySQL setup, migrations, run commands, Docker).
3. Complete code, module by module.
4. Database schema + ER diagram.
5. API documentation.
6. A README with a deployment guide (Nginx + Gunicorn + HTTPS).

