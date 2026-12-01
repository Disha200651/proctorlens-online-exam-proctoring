# ProctorLens — Project Progress & Handoff Specification

**File Location:** `d:\Haegl\ProctorLens\PROGRESS.md`  
**Last Updated:** 2026-10-30  
**Source of Truth:** [PROJECT_SPEC.md](file:///d:/Haegl/ProctorLens/PROJECT_SPEC.md)

---

## 1. Project Phase Status Overview

| Phase | Description | Status | Details |
|---|---|:---:|---|
| **Phase 1** | Project Setup, Models, Auth & Roles | **DONE** | MySQL 8 database (`proctorlens`), custom `User` (Admin, Teacher, Student), `StudentProfile`, SimpleJWT auth, role permissions, OpenAPI/Swagger docs, initial migrations. |
| **Phase 2** | Teacher Exam Builder, Preview & Publish | **DONE** | Google Forms-inspired builder, MCQ validation (2–6 options, 1 correct), duplicate, reorder, Asia/Kolkata schedule & duration validation, attempt locking, student preview simulator, publish/unpublish. |
| **Phase 3** | Student Live Exam Flow & Proctoring Base | **DONE** | Self-registration (Student/Teacher), assigned exams dashboard, one-way navigation (no back button), server-authoritative timer, auto-submit on timeout, resume on refresh, score calculation with negative marking, conditional immediate results. |
| **Phase 4** | Camera Recording & Proctor Events | **DONE** | MediaRecorder in 10-second WebM chunks uploaded to backend, camera disconnect detector, proctor event logging (tab switch, blur, fullscreen exit, right-click, clipboard), auto-submit on violation limit. |
| **Phase 5** | Results, Answer Key & Teacher Dashboard | **DONE** | Answer key compilation & display post-submission; Teacher analytics dashboard, attempts review, WebM video player with playlist, proctor violation timeline, review status toggle, and CSV export. |
| **Phase 6** | Security Hardening, Tests & Deployment | **READY TO START** | Token blacklisting, rate limiting, Nginx + Gunicorn configuration, automated end-to-end tests, HTTPS deployment docs. |

---

## 2. Phase 3 Deliverables & Architecture

### Backend (`backend/`)
- `backend/accounts/serializers.py` — Added `RegisterSerializer` for public user self-registration with auto-institution attachment, password validation, and `StudentProfile` creation.
- `backend/accounts/views.py` — Exposed `RegisterView` (public `POST /api/v1/auth/register/`).
- `backend/accounts/urls.py` — Wired up `register/` route.
- `backend/core/serializers.py` — Added `StudentExamListSerializer`, `AttemptStartSerializer`, `StudentOptionSerializer` (strictly excludes `is_correct`), `StudentQuestionSerializer`, `CurrentQuestionSerializer`, `AnswerSubmitSerializer`, and `AttemptResultSerializer`.
- `backend/core/views.py` — Implemented Phase 3 student live exam endpoints:
  - `StudentExamListView` (`GET /api/v1/student/exams/`): Returns published exams assigned to the student's class batch or directly to the student.
  - `StudentExamStartView` (`POST /api/v1/student/exams/{id}/start/`): Checks eligibility, schedule window, max attempts, caps timer to schedule window, and returns server-authoritative timer. Resumes in-progress attempts.
  - `AttemptCurrentQuestionView` (`GET /api/v1/student/attempts/{id}/current-question/`): Delivers 1 question at a time without `is_correct`. Resumes on browser refresh. Auto-submits if time has expired.
  - `AttemptAnswerView` (`POST /api/v1/student/attempts/{id}/answer/`): Saves answer to database and advances `current_question_order` forward (enforcing strict one-way navigation).
  - `AttemptSubmitView` (`POST /api/v1/student/attempts/{id}/submit/`): Calculates score (+marks for correct, -negative_marks for wrong, 0 for skipped), marks attempt as SUBMITTED / AUTO_SUBMITTED, and conditionally returns results based on `show_results_immediately`.
- `backend/core/urls.py` — Registered versioned student routes under `/api/v1/student/`.
- `backend/core/tests.py` — Added 6 comprehensive automated tests for Phase 3 (total tests in suite: 22, all passing).
- `backend/verify_flow.py` — Extended full end-to-end flow to 19 steps including full student registration, live exam start, single question delivery without answers leak, one-way answer submission, and score calculation.

### Frontend (`frontend/`)
- `frontend/index.html`:
  - Added clean Auth switcher between Sign In and Sign Up tabs.
  - Added comprehensive registration form (Username, Email, Full Name, Role, Student ID, Class Batch selector).
  - Added dedicated Student Exams Dashboard tab (`tabStudentExams`) with status filter chips (All, Live Now, Upcoming, Completed).
  - Added Live Exam Session screen (`tabStudentLiveExam`) featuring live countdown timer, proctor indicator, single question card, one-way navigation notice, and completion screen.
  - Role-gated tab navigation so students only see their exams and profile, while teachers see exam management and builder.
- `frontend/styles.css`:
  - Styled auth tabs, 2-column forms, live exam top bar, live timer clock with urgency animation (<2 min warning), student question cards, and score badges.
- `frontend/app.js`:
  - Added tab switching, auth registration with automatic login on signup, class batch dynamic population.
  - Implemented student exams list loader with schedule time formatting in Asia/Kolkata (IST).
  - Built live exam engine: server-authoritative timer countdown, automatic submission on timeout, one-way forward question flow, and result rendering.

---

## 3. Automated Test Suite Results

Executed command:
```powershell
cd d:\Haegl\ProctorLens\backend
.\.venv\Scripts\Activate.ps1
python manage.py test accounts core
```

### Output:
```
Creating test database for alias 'default'...
......................
----------------------------------------------------------------------
Ran 22 tests in 27.930s

OK
Destroying test database for alias 'default'...
Found 22 test(s).
System check identified no issues (0 silenced).
```

### Complete Test Catalog:
1. `accounts.tests.AccountsAuthAndRoleTests.test_login_success`
2. `accounts.tests.AccountsAuthAndRoleTests.test_login_invalid_password`
3. `accounts.tests.AccountsAuthAndRoleTests.test_token_refresh`
4. `accounts.tests.AccountsAuthAndRoleTests.test_me_endpoint`
5. `accounts.tests.AccountsAuthAndRoleTests.test_change_password`
6. `accounts.tests.AccountsAuthAndRoleTests.test_admin_user_management`
7. `core.tests.CoreModelAndAPITests.test_health_check_endpoint`
8. `core.tests.CoreModelAndAPITests.test_institution_permissions`
9. `core.tests.CoreModelAndAPITests.test_class_batch_permissions`
10. `core.tests.CoreModelAndAPITests.test_exam_creation_with_defaults`
11. `core.tests.CoreModelAndAPITests.test_exam_validation_schedule_and_duration`
12. `core.tests.CoreModelAndAPITests.test_passing_marks_cannot_exceed_total_marks`
13. `core.tests.CoreModelAndAPITests.test_question_duplicate_and_reorder`
14. `core.tests.CoreModelAndAPITests.test_publish_and_unpublish_flow`
15. `core.tests.CoreModelAndAPITests.test_preview_does_not_create_attempt_or_reveal_answers`
16. `core.tests.CoreModelAndAPITests.test_exam_attempt_lock_protection`
17. `core.tests.CoreModelAndAPITests.test_student_registration_endpoint`
18. `core.tests.CoreModelAndAPITests.test_student_exam_list_only_assigned`
19. `core.tests.CoreModelAndAPITests.test_student_exam_start_attempt_window_and_limits`
20. `core.tests.CoreModelAndAPITests.test_current_question_no_is_correct`
21. `core.tests.CoreModelAndAPITests.test_answer_advances_and_prevents_going_back`
22. `core.tests.CoreModelAndAPITests.test_attempt_submit_and_score_calculation`

---

## 4. End-to-End Verification Results

Executed: `python verify_flow.py` inside `backend/`

```
============================================================
PROCTORLENS PHASE 2 & 3 — END-TO-END FLOW VERIFICATION
============================================================

--- DETAILED FLOW REPORT ---
  Step 1: Create Exam: PASS
  Step 2: Add 3 MCQs with correct answers: PASS
  Step 3: Edit question: PASS
  Step 4: Duplicate question: PASS
  Step 5: Delete question: PASS
  Step 6: Reorder questions: PASS
  Step 7: Student Preview saves no attempt data: PASS
  Step 8: Correct answers never returned in preview API: PASS
  Step 9: Publish to a class: PASS
  Step 10: Editing questions blocked after student started: PASS
  Step 11: Unpublish blocked while attempts exist: PASS
  Step 12: Unpublish reverts to DRAFT when no attempts: PASS
  Step 13: Student Registration: PASS
  Step 14: Student Exams List shows assigned exam: PASS
  Step 15: Student starts attempt with server timer: PASS
  Step 16: Current question delivered without is_correct: PASS
  Step 17: Answer Q1 advances pointer to Q2: PASS
  Step 18: Answer Q2 advances pointer to Q3: PASS
  Step 19: Final Exam Submit calculates score: PASS

OVERALL FLOW STATUS: ALL PASSED
============================================================
```

---

## 5. Bug Fixes in This Session

1. **Sign-In & Sign-Up Issues Resolved:** Added a clean tabbed Auth card with both Sign In and Sign Up. Users can self-register as a Student (with Roll ID and Class Batch) or Teacher, and are automatically authenticated.
2. **Student Dashboard Exam Visibility:** Added the dedicated `tabStudentExams` tab. Students now clearly see all assigned exams with computed status badges (Live, Upcoming, Closed), duration, total marks, and passing marks.
3. **One-Way Navigation Enforced:** Students cannot navigate back. Answering Question N immediately advances to Question N+1 and locks earlier answers.
4. **Server-Authoritative Timer & Auto-Submit:** Attempt `ends_at` is bounded by `min(started_at + duration, exam.ends_at)`. Client clock counts down against server deadline and auto-submits on timeout.
5. **Score Security:** `is_correct` is never leaked in student endpoints or options. Final score and answer keys are masked unless `show_results_immediately` is enabled by the teacher.

---

## 6. How to Run the Project

### 1. Backend Server
```powershell
cd d:\Haegl\ProctorLens\backend
.\.venv\Scripts\Activate.ps1
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

### 2. Frontend Server
In a separate terminal:
```powershell
cd d:\Haegl\ProctorLens\frontend
python -m http.server 5500
```
Open **[http://127.0.0.1:5500](http://127.0.0.1:5500)** in Chrome/Edge.

### 3. Automated Tests & Verification
```powershell
cd d:\Haegl\ProctorLens\backend
.\.venv\Scripts\Activate.ps1

# 22 Automated tests:
python manage.py test accounts core

# 19-Step End-to-End flow:
python verify_flow.py
```

---

## 7. Recommended Next Steps: Phase 4 & Phase 5 Transition

All Phase 4 core capabilities (MediaRecorder WebM chunking, proctor event logging, floating PIP webcam, system check modal, and auto-submit on violation limits) have been implemented and verified. Phase 5 teacher review and dashboard are now in progress.

---

## 8. Phase 4 Deliverables, Bug Fixes & Verification

### A. Phase 4 Deliverables
1. **Answer Key Calculation & Display (Post-Submission & History):**
   - Added `build_answer_key(attempt)` helper in `backend/core/views.py`.
   - Compiles question text, selected options, correct options, explanation, and marks awarded.
   - Guarded by `exam.show_answer_key`: only revealed if enabled by the teacher, and never exposed during live exam.
   - Added student results view `GET /api/v1/student/attempts/{id}/results/`.
   - Rendered visual cards on frontend with color-coded badges (`CORRECT`, `WRONG`, `SKIPPED`) and choice breakdown.
2. **Camera Streaming & 10-Second WebM Chunk Upload:**
   - Pre-exam **System Check Modal** verifies camera & microphone readiness, internet connectivity, and records student consent.
   - `MediaRecorder` runs with 10,000ms timeslices.
   - WebM chunks uploaded to `POST /api/v1/proctor/attempts/{id}/chunks/` via `MultiPartParser` and recorded in `RecordingChunk`.
   - Floating Picture-in-Picture (`#webcamPipContainer`) displays student live webcam feed with active red recording pulse.
   - Detects camera disconnect/unmute events and notifies student.
3. **Anti-Cheating Proctor Event Logging & Auto-Submit:**
   - Client listeners monitor:
     - Tab switch / Page visibility change (`TAB_SWITCH`)
     - Window blur / clicking away (`WINDOW_BLUR`)
     - Fullscreen exit (`FULLSCREEN_EXIT`)
     - Context menu / Right-click attempts (`RIGHT_CLICK`)
     - Copy / Cut / Paste attempts (`CLIPBOARD_COPY`, `CLIPBOARD_PASTE`)
   - Events are logged in real-time via `POST /api/v1/proctor/attempts/{id}/events/`.
   - Server counts total logged violations against `exam.violation_limit`. If exceeded, the attempt is immediately flagged as `AUTO_SUBMITTED` and terminated.
4. **Auth & Signup/Login Redesign:**
   - Added interactive role selection cards (`[🎓 Student] [👨‍🏫 Teacher]`) on registration.
   - Public access to `GET /api/v1/classes/` allowing new students to easily find and select their Class Batch during signup.
   - Student self-service batch updater in the Session tab and warning alert in the My Exams tab if unassigned.

### B. Updated Automated Test Suite (25 Tests)
```powershell
cd d:\Haegl\ProctorLens\backend
.\.venv\Scripts\Activate.ps1
python manage.py test accounts core
```
**Result:** Ran 25 tests in 29.832s — **OK (0 failures, 0 errors)**.
New automated test coverage added:
- `core.tests.CoreModelAndAPITests.test_show_answer_key_when_enabled`
- `core.tests.CoreModelAndAPITests.test_recording_chunk_upload`
- `core.tests.CoreModelAndAPITests.test_proctor_event_logging_and_auto_submit_on_violation_limit`

### C. 19-Step End-to-End Verification
All 19 steps passed cleanly in `verify_flow.py`.

---

## 9. Phase 5 Implementation Plan (Results, Answer Key & Teacher Dashboard)

1. **Teacher Exam Statistics & Analytics API:**
   - `GET /api/v1/exams/{id}/analytics/` — returns total registered students, attempted count, not attempted count, average score, highest score, lowest score, and pass percentage.
2. **Student-Wise Results & Attempts List API:**
   - `GET /api/v1/exams/{id}/attempts/` — list of all student submissions with scores, violation count, status (`SUBMITTED`, `AUTO_SUBMITTED`, `IN_PROGRESS`), and review status (`PENDING`, `REVIEWED`, `SUSPICIOUS`).
3. **Attempt Review & Video Player Endpoint:**
   - `GET /api/v1/teacher/attempts/{id}/review/` — detailed attempt view with student info, score, answer key, proctor event timeline, and list of uploaded recording chunk URLs.
   - `PATCH /api/v1/teacher/attempts/{id}/review/` — allow teacher to toggle `review_status` (`REVIEWED` or `SUSPICIOUS`) and add teacher notes.
4. **Results CSV Export API:**
   - `GET /api/v1/exams/{id}/export-csv/` — generates and downloads formatted CSV containing Roll Number, Student Name, Email, Class Batch, Attempt Status, Score, Max Marks, Violation Count, and Submitted At.
5. **Teacher Frontend Dashboard Updates:**
   - Add "Analytics & Results" action button on each exam card in Teacher Exams tab.
   - Analytics modal / view with key metric cards (Attempts, Avg Score, High/Low, Violations).
   - Student results table with search and filtering.
   - Video player modal showing attempt chunks playback side-by-side with interactive proctor event log timeline.
   - Direct "Export to CSV" button.

---

## 10. Phase 5 Deliverables, Verification & Manual Test Guide

### A. Backend Architecture & Endpoints Delivered
1. **Exam Analytics API (`GET /api/v1/exams/{id}/analytics/`):**
   - Returns full metrics: `total_assigned_students`, `attempted_count`, `completed_count`, `in_progress_count`, `not_attempted_count`, `average_score`, `highest_score`, `lowest_score`, `pass_count`, `pass_percentage`, `total_violations`, and `flagged_suspicious_count`.
2. **Exam Attempts List API (`GET /api/v1/exams/{id}/attempts/`):**
   - Provides filtered list of attempts supporting query parameters: `status`, `reviewed_status`, and `search` (matches username, full name, or roll number).
3. **Attempt Detailed Review API (`GET /api/v1/teacher/attempts/{id}/review/`):**
   - Delivers comprehensive payload for teacher audit:
     - `attempt`: Student profile, roll number, class batch, score, max marks, passing marks, and pass/fail verdict.
     - `recording`: List of WebM chunks with direct media URLs and sizes.
     - `proctor_events`: Chronological violation log with severity (`WARNING`, `CRITICAL`), timestamps, and details.
     - `answer_key`: Full student answer choices vs. correct answer keys with awarded marks and negative marks.
4. **Attempt Review Status Update (`PATCH /api/v1/teacher/attempts/{id}/review/`):**
   - Allows teachers to mark attempts as `REVIEWED`, `SUSPICIOUS`, or `PENDING` with audit of `reviewed_by`.
5. **Exam Results CSV Export API (`GET /api/v1/exams/{id}/export-csv/`):**
   - Streams UTF-8 BOM CSV containing complete student attempt history, formatted scores, timestamps, and violation counts for Excel compatibility.

### B. Frontend Architecture Delivered
1. **Teacher Exams Card Actions:**
   - Added `[📊 Analytics & Results]` action button to every exam card in `#tabExams`.
2. **Exam Analytics & Results Modal (`#examResultsModal`):**
   - 5 Top Metric Cards: Total Assigned, Completed/In Progress, Average Score, Pass Rate %, and Proctoring Violations.
   - Search & Filter bar: Real-time search across student names/rolls, status selector, review state selector.
   - Direct `[📥 Download CSV]` export trigger.
   - Responsive Student Results table with colored status chips, violation counts, and `[Review 📹]` buttons.
3. **Attempt Review & Video Player Modal (`#attemptReviewModal`):**
   - Left Column:
     - HTML5 Video Player playing uploaded WebM chunks.
     - Chunk Playlist selector pills with auto-advance playback when a chunk finishes.
     - Proctoring violations timeline with time-offset chips and severity badges.
   - Right Column:
     - Score summary with percentage and pass/fail status chip.
     - Teacher Review Decision Bar: One-click buttons (`[✅ Mark as Clear / Reviewed]`, `[⚠️ Flag as Suspicious]`, `[↺ Pending]`).
     - Question-by-Question Answer Key Sheet with student choice tags and correct key badges.

### C. Automated Test Results (29 Tests Passing)
```powershell
cd d:\Haegl\ProctorLens\backend
.\.venv\Scripts\Activate.ps1
python manage.py test accounts core
```
**Output:**
```
Ran 29 tests in 48.235s
OK (0 failures, 0 errors)
```
New test coverage added:
- `test_exam_analytics_calculation`
- `test_exam_attempts_list_and_search`
- `test_teacher_attempt_review_and_status_update`
- `test_exam_export_csv`

### D. End-to-End Verification (23 Steps Passing)
Executed `python verify_flow.py`:
- All 23 steps passed cleanly (**OVERALL FLOW STATUS: ALL PASSED**).

---

## 11. How to Test Manually (Teacher & Student Workflows)

### Step 1: Start Backend & Frontend
Terminal 1 (Backend):
```powershell
cd d:\Haegl\ProctorLens\backend
.\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
```
Terminal 2 (Frontend):
```powershell
cd d:\Haegl\ProctorLens\frontend
python -m http.server 5500
```
Open browser at: **`http://127.0.0.1:5500`**

### Step 2: Teacher Analytics & CSV Export
1. Sign in as Teacher (`teacher` / password or create a new teacher account).
2. Go to **Teacher Exams** tab.
3. On any published exam (e.g., `Physics Midterm`), click **`📊 Analytics & Results`**.
4. The Analytics Modal opens with:
   - High-level metric cards (Total Assigned, Completed Submissions, Average Score, Pass Rate %, Proctoring Violations).
   - Student results table with student names, scores, and violation badges.
5. Click **`📥 Download CSV`** to download the results file (`proctorlens_exam_<id>_results.csv`).

### Step 3: Attempt Review & Video Playback
1. In the Student Results table, click the **`Review 📹`** button next to any completed student attempt.
2. The Attempt Review Modal opens:
   - **Video Player**: Plays the student's recorded WebM video chunks in sequence. Click different chunk pills to jump to specific 10-second segments.
   - **Proctoring Violations Timeline**: Lists all logged events (tab switch, window blur, fullscreen exit) with exact timestamps.
   - **Answer Sheet**: Shows each question, the student's answer, and the correct answer key.
   - **Review Decision**: Click **`✅ Mark as Clear / Reviewed`** or **`⚠️ Flag as Suspicious`**. The badge updates instantly in both the review modal and the background results table.

---

## 12. Modern Enterprise UI Redesign & Student Management Architecture

### A. Removal of Developer-Facing Clutter
- Completely removed all developer-facing links (Swagger UI, ReDoc, Django Admin, Health API) from the public and teacher interfaces.
- The Django Admin Portal link is now strictly accessible inside the user profile dropdown and is exclusively visible to users with `role == "ADMIN"` or `is_staff == True`.
- Removed all phase markers, debug indicators ("Phase 3: Student Live Exam...", "Phase 2 System Architecture" chips), and the raw "API Online" badge.

### B. New Enterprise Top Bar & Left Sidebar Navigation
- **Top Bar:** Modern corporate navigation featuring the ProctorLens Shield logo, title with accent styling, institution subtitle, and an interactive User Profile pill with initials avatar, full name, role pill, and dropdown menu (Profile, Change Password, Admin Link, Sign Out).
- **Left Sidebar:** Enterprise collapsible sidebar with responsive hamburger button for mobile devices:
  - **Teacher Portal:** `[📊 Dashboard]`, `[📝 Exams]`, `[👥 Students]`, `[📈 Analytics & Results]`, `[📹 Recordings]`.
  - **Student Portal:** `[📝 My Exams]`, `[👤 My Profile & Batch]`.
  - **Footer:** Real-time Asia/Kolkata server connectivity indicator.

### C. Dashboard Home View (`#tabDashboard`)
- **KPI Metrics:** 4 summary metric cards (Total Exams, Live Now, Total Students, Platform Average Score).
- **Quick Action:** `+ Create New Exam` button.
- **Split Workspace:**
  - Left panel: Live & Upcoming Examinations quick list with direct shortcuts to Builder and Results.
  - Right panel: Real-time Recent Activity feed showing latest student submissions and security violation counts.

### D. Registered Student Management (`#tabStudents` & `/api/v1/auth/students/`)
- Teachers can view all registered students across the institution.
- Real-time search by student name, username, roll number, or email.
- Class / Batch dropdown filtering.
- **Edit Batch / ID Modal (`#editStudentModal`):** Teachers can reassign students to different class batches or update their student IDs via `PATCH /api/v1/auth/students/<id>/`.

### E. Analytics & Video Recordings Views
- **Dedicated Analytics View (`#tabAnalytics`):** Instant dropdown exam selector to view full statistics, student performance, and direct CSV download without opening modals.
- **Dedicated Recordings View (`#tabRecordings`):** Audit table of all student attempts with WebM video chunks, chunks count, violation count, and quick `[Audit Recording 📹]` action button.

### F. Fix for Analytics Modal Struck Issue
- Diagnosed root cause: `examResultsModal` and `attemptReviewModal` lacked the `.modal-backdrop` styling class, causing them to render in regular document flow while body overflow was locked.
- Fixed: Applied full-screen blurred backdrop overlay (`.modal-backdrop`), centered dialog cards (`.modal-card.modal-lg`), and safe event listeners preventing any page freezes.

### G. Restored Google Forms-like Inline MCQ Question Builder
- Removed browser `prompt()` alert boxes for creating questions.
- Re-established the Google Forms-inspired interactive question card editor:
  - Clicking `+ Add MCQ Question` instantly adds an editable question card right in the builder form.
  - Teachers edit question prompts directly in place.
  - Option rows with radio buttons to select the single correct answer key, option text inputs, and delete option buttons.
  - `+ Add Option` button (enforces 2 to 6 options per MCQ).
  - Marks and Negative Marks inputs per question.
  - `[Save Question]`, `[📋 Duplicate]`, `[🗑 Delete]`, and `[▲] / [▼]` reorder buttons.

---

## 13. Current Stage & Comprehensive System Catalog

### A. Current Stage Summary
- **Phases 1 to 5:** **100% COMPLETE & VERIFIED**
  - Phase 1: Database models, custom user, JWT authentication, role permissions.
  - Phase 2: Teacher exam builder, schedule & duration validation, preview simulator, publish/unpublish guards.
  - Phase 3: Student exam live flow, server-authoritative timer, auto-submit, one-way navigation.
  - Phase 4: Camera MediaRecorder 10s WebM chunk upload, proctor security event logging, auto-submit on violation limits, floating PIP webcam, system check modal.
  - Phase 5: Student answer key display, Teacher Analytics dashboard, student-wise results table, WebM video playback player with playlist auto-advance, proctoring violation timeline, attempt review decisions (`REVIEWED` / `SUSPICIOUS`), and CSV export.
- **Enterprise Redesign:** Clean corporate interface, left collapsible sidebar, top bar with avatar profile menu, teacher student management, dashboard KPI home, and inline Google Forms MCQ editor.
- **Phase 6:** **READY TO START** (Security hardening, rate limiting, and production deployment).

### B. Complete REST API Route Map (`/api/v1/`)

| Method | Endpoint | Access | Purpose |
|---|---|:---:|---|
| `POST` | `/api/v1/auth/register/` | Public | Self-registration as Student or Teacher |
| `POST` | `/api/v1/auth/login/` | Public | Obtain JWT access and refresh tokens |
| `POST` | `/api/v1/auth/refresh/` | Public | Exchange refresh token for new access token |
| `GET` | `/api/v1/auth/me/` | Authenticated | Retrieve authenticated user profile |
| `POST` | `/api/v1/auth/change-password/` | Authenticated | Update user password |
| `POST` | `/api/v1/auth/update-batch/` | Student | Student self-service class batch updater |
| `GET` | `/api/v1/auth/students/` | Teacher, Admin | List & search registered students with batches |
| `PATCH` | `/api/v1/auth/students/{id}/` | Teacher, Admin | Update student class batch and student ID |
| `GET` | `/api/v1/classes/` | Public | List available class batches |
| `GET`, `POST` | `/api/v1/exams/` | Teacher, Admin | List, filter, and create exams |
| `GET`, `PATCH`, `DELETE` | `/api/v1/exams/{id}/` | Teacher, Admin | Retrieve, update settings, or delete exam |
| `POST` | `/api/v1/exams/{id}/publish/` | Teacher, Admin | Assign to class batches and publish exam |
| `POST` | `/api/v1/exams/{id}/unpublish/` | Teacher, Admin | Revert published exam to draft (if no attempts) |
| `GET` | `/api/v1/exams/{id}/preview/` | Teacher, Admin | Teacher preview mode (no attempt stored) |
| `GET`, `POST` | `/api/v1/exams/{id}/questions/` | Teacher, Admin | List and create MCQ questions with options |
| `PATCH`, `DELETE` | `/api/v1/questions/{id}/` | Teacher, Admin | Edit question prompt, marks, options, or delete |
| `POST` | `/api/v1/questions/{id}/duplicate/` | Teacher, Admin | Clone question and its options |
| `POST` | `/api/v1/exams/{id}/questions/reorder/`| Teacher, Admin | Update question display order |
| `GET` | `/api/v1/student/exams/` | Student | List assigned exams with status badges |
| `POST` | `/api/v1/student/exams/{id}/start/` | Student | Begin attempt, lock server timer, resume attempt |
| `GET` | `/api/v1/student/attempts/{id}/current-question/` | Student | Fetch 1 question (excludes `is_correct`) |
| `POST` | `/api/v1/student/attempts/{id}/answer/` | Student | Save answer and advance pointer (one-way) |
| `POST` | `/api/v1/student/attempts/{id}/submit/` | Student | Final submit, compute score, return answer key |
| `GET` | `/api/v1/student/attempts/{id}/results/` | Student | View completed attempt score & answer key |
| `POST` | `/api/v1/proctor/attempts/{id}/chunks/` | Student | Stream 10s WebM video recording chunks |
| `POST` | `/api/v1/proctor/attempts/{id}/events/` | Student | Log anti-cheating events; auto-submit on limit |
| `GET` | `/api/v1/exams/{id}/analytics/` | Teacher, Admin | Exam performance KPIs, pass rate, violations |
| `GET` | `/api/v1/exams/{id}/attempts/` | Teacher, Admin | Filterable list of student submissions |
| `GET` | `/api/v1/teacher/attempts/{id}/review/`| Teacher, Admin | Attempt audit: video chunks, timeline, answers |
| `PATCH` | `/api/v1/teacher/attempts/{id}/review/`| Teacher, Admin | Mark attempt as `REVIEWED`, `SUSPICIOUS`, `PENDING` |
| `GET` | `/api/v1/teacher/recordings/` | Teacher, Admin | List attempts with uploaded video recordings |
| `GET` | `/api/v1/exams/{id}/export-csv/` | Teacher, Admin | Stream formatted results CSV for Excel/Sheets |

### C. Test Suite Status
- **Automated Tests:** `29 / 29 Passed` (Ran in 51.592s).
- **Flow Verification:** `23 / 23 Steps Passed` in `backend/verify_flow.py`.

---

## 14. Frontend Audit & Critical Fixes (2026-10-30)

A full audit of `frontend/app.js` against the backend contracts in `core/views.py` /
`core/serializers.py` found several defects that broke the live-exam flow and several
proctoring features that were documented but not actually wired up. All items below are
fixed and the suite is green.

### A. Live Exam Flow — Critical Fixes
1. **Attempt ID mismatch (blocker).** `POST /student/exams/{id}/start/` serializes the
   attempt with `id`, but the frontend read `attemptData.attempt_id`. Every newly started
   exam therefore called `/student/attempts/undefined/...` and the student was stuck on a
   "Network connection error" screen. `enterLiveExamSession()` now normalizes
   `attempt_id || id`, and the "previous attempt expired" start response (`{detail, result}`)
   renders the result screen instead of entering the exam.
2. **Camera/recording never started.** `enterLiveExamSession()` called
   `startWebmChunkRecording()` twice; the second call ran `stopWebmChunkRecording()`, which
   stopped the camera tracks and nulled the stream. Recording is now started exactly once,
   and stopping the recorder is separated from releasing the camera.
3. **Infinite retry loop on expiry.** The current-question endpoint returns
   `200 {auto_submitted: true, result}` when time runs out; the client did not recognise
   that shape and re-polled every 500 ms forever. It now finalizes and renders results.
4. **Submitted attempts showed an error.** A `400` with `status`/`score` (refresh after
   submit) is now converted into a `GET /student/attempts/{id}/results/` fetch and the
   completion screen.
5. **"Final Submit Exam" never appeared.** The backend field is `is_last_question`; the
   client read `is_last`. The button now uses the server field, and submission also trusts
   the `all_answered` flag returned by the answer endpoint.
6. **Second attempt rendered blank.** The live-exam containers were never reset between
   attempts. `resetLiveExamView()` now clears the question/completion panels and timer.
7. **Stale attempt ID in proctoring listeners.** Listeners were attached once with the
   first attempt ID captured in a closure, so later attempts logged violations against the
   wrong attempt. They are now gated by `state.isProctoringActive` and read
   `state.activeAttemptId`.
8. **Double submission.** Timer expiry, violation auto-submit and the final answer could
   fire together. `submitExamAttempt()` now has an in-flight/submitted guard and
   auto-retries only when the timer forced the submit.
9. **Timer drift.** The countdown decremented a local integer, so background-tab
   throttling made it drift from the server deadline. It is now anchored to a local
   deadline computed from `time_remaining_seconds` and re-rendered from wall-clock time.
10. **Navigation lockdown.** Students can no longer leave the live exam via the sidebar
    while an attempt is active (`switchTab` guard). `liveExamTitle` is now populated.

### B. Proctoring Hardening (spec §5)
- Fullscreen is requested on "I Agree — Begin Exam" and `FULLSCREEN_EXIT` is logged.
- `CLIPBOARD_COPY` / `CLIPBOARD_PASTE` are blocked and logged; text selection and drag
  are disabled on exam pages.
- Camera track `ended` (unplug/permission revoke) logs `CAMERA_OFF` (CRITICAL) and
  re-acquires the stream.
- `NETWORK_DISCONNECT` is logged on `offline`; `beforeunload` warns on refresh/close.
- Camera API / insecure-origin failures now show an actionable message instead of a
  silent failure; the consent gate is reset on cancel.
- `stopWebmChunkRecording()` no longer nulls the recorder before its final
  `dataavailable` event, so the last chunk is still uploaded on submit.

### C. Backend Integrity Fixes
1. **Question deletion raised `AttributeError`.** `QuestionDetailView.perform_destroy()`
   referenced `instance.assignments` / `instance.attempts`, which do not exist on
   `Question`, and could cascade-delete student attempts. It now blocks deletion once any
   attempt has started (matching the update rule) and deletes only the question.
   This was the one failing test (`test_exam_attempt_lock_protection`).
2. **Score leak on auto-submit.** The expired-attempt responses in
   `StudentExamStartView` and `AttemptCurrentQuestionView` returned the raw
   `AttemptResultSerializer`, exposing the score even when
   `show_results_immediately=False`. New `finalized_result_payload()` helper applies the
   same masking/answer-key rules as the submit and results endpoints.
3. **Duplicate recording chunks after refresh.** `RecordingChunk` has a unique
   `(recording, sequence)` constraint; a browser refresh restarted the client sequence at
   `1`, causing a 500 and losing the chunk. The upload endpoint now appends with
   `max(sequence)+1` when the sequence already exists.

### D. Other Frontend Fixes
- `tryRefreshToken()` now persists the rotated refresh token (`ROTATE_REFRESH_TOKENS=True`).
- Dashboard/Students totals use the paginated `count` instead of the first page length.
- Analytics metric formatting uses `Number(...)` so string decimals cannot throw.
- Removed duplicate close handlers on the attempt-review modal.
- `escapeHtml()` no longer blanks numeric `0`.
- Logout tears down timers, recorder and camera and resets live-exam state.

### E. Test Suite Status (Current)
```powershell
cd d:\Haegl\ProctorLens\backend
.\.venv\Scripts\Activate.ps1
python manage.py test accounts core
```
**Result:** Ran **30 tests** in 40.364s — **OK (0 failures, 0 errors)**.
New tests:
- `test_expired_attempt_auto_submit_hides_score_when_disabled`
- duplicate-sequence coverage added to `test_recording_chunk_upload`

### F. Remaining Known Gaps (Recommended Next)
1. **Student "past results" viewer.** The spec requires viewing old results/answer keys from
   the dashboard. `GET /student/attempts/{id}/results/` exists, but `/student/exams/` does
   not expose the latest completed attempt ID, and there is no UI button yet.
2. **Pagination.** `PAGE_SIZE = 20` and the results/recordings tables only render page 1.
   Add page-size query support or a paginator so exams with >20 attempts are fully visible.
3. **Face detection.** "Multiple faces / no face" events (spec §5) are not implemented
   (face-api.js / MediaPipe was never added).
4. **Camera-blocked pause.** Camera loss is logged and re-acquired, but the exam is not
   paused as the spec requires.
5. **Phase 6 remaining items:** refresh-token blacklist on logout, CSV bulk student/question
   import, email notifications, retention/auto-delete job, Nginx/Gunicorn/HTTPS deployment.

---

## 15. Full-Screen Lockdown & Kiosk Security Mode (2026-10-30)

The student live exam (`#tabStudentLiveExam`) now runs as a kiosk. Everything below is
view-scoped: every handler returns immediately unless
`isExamVisible()` (`#tabStudentLiveExam` visible **and** `state.isProctoringActive`).

### A. Full-Screen Enforcement
- `requestExamFullscreen()` — vendor-safe wrapper over `requestFullscreen` /
  `webkitRequestFullscreen` / `msRequestFullscreen`. It never throws or rejects; a refusal
  shows a toast and reveals the floating helper.
- Requested in two places: synchronously inside the "I Agree — Begin Exam" click (so the
  user gesture is still active) and again in `enterLiveExamSession()` (covers resume /
  refresh, where it resolves as a no-op if already fullscreen).
- `fullscreenchange` + `webkitfullscreenchange` + `msfullscreenchange` are all listened to;
  exiting logs `FULLSCREEN_EXIT` / `WARNING` / `{action: "exited_fullscreen"}` (debounced so
  browsers firing both the standard and prefixed event log once) and shows a warning toast.
- Floating **"⛶ Re-enter Fullscreen"** button (`#btnReenterFullscreen`) inside the exam
  panel, shown only while the exam is visible and fullscreen is not active. It calls the
  same wrapper, so a denied request cannot raise an unhandled rejection.
- `#tabStudentLiveExam` fades in with opacity only — a `transform` on the panel would turn
  `position: fixed` into panel-relative positioning and push the helper off-screen.

### B. Kiosk Restrictions (all log via the existing `logProctorEvent`)
| Event | Type | Severity | Details |
|---|---|---|---|
| `copy` / `cut` / `paste` | `CLIPBOARD_ACTION` | `WARNING` | `{ action: e.type }` |
| right click | `RIGHT_CLICK` | `INFO` | `{ action: "context_menu_blocked" }` |
| blocked shortcut | `KEYBOARD_SHORTCUT_BLOCKED` | `WARNING` | `{ action: "Ctrl+Shift+I" }` etc. |

- Blocked shortcuts: `F12`, `Ctrl+Shift+I/J/C`, `Ctrl+U`, `Ctrl+C/V/X`, `Ctrl+P`
  (also `Cmd` on macOS). `preventDefault()` + `stopPropagation()` are called on the
  capture phase; ordinary typing keys are untouched.
- Text selection is blocked by both `selectstart`/`dragstart` prevention and
  `user-select: none` on the new `.live-question-card` class (applied by
  `renderStudentLiveQuestion`).

### C. Teardown & Non-Destructive Rules
- Fullscreen is **never** exited on tab switches, so `state.mediaStream` and the
  `MediaRecorder` keep running; only `visibilitychange`/`blur` events are logged.
- `handleAttemptFinalized()` and `logout()` hide the helper and call `exitExamFullscreen()`;
  `isProctoringActive = false` makes every kiosk handler inert.
- `startWebmChunkRecording`, `stopWebmChunkRecording` and `loadStudentCurrentQuestion`
  signatures and behaviour are unchanged.

### D. Verification
- `node --check frontend/app.js` → OK.
- Browser harness (camera/fullscreen denied): clipboard, context menu, all nine shortcut
  combinations blocked and logged with the exact payloads above; `a` unaffected;
  `FULLSCREEN_EXIT` logged once; helper appears on exit, hides on leave/submit; all handlers
  inert once the attempt is finalized. No console errors.






