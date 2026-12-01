import os
import sys
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from datetime import timedelta
from django.utils import timezone
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from core.models import Institution, ClassBatch, Exam, Question, Option, Attempt

User = get_user_model()

print("=" * 60)
print("PROCTORLENS PHASE 2 — END-TO-END FLOW VERIFICATION")
print("=" * 60)

client = APIClient(SERVER_NAME="127.0.0.1")

# 1. Setup institution and teacher
institution, _ = Institution.objects.get_or_create(
    name="End-to-End Test Academy",
    defaults={"timezone": "Asia/Kolkata", "email": "e2e@academy.test"}
)
teacher, _ = User.objects.get_or_create(
    username="teacher_e2e",
    defaults={
        "email": "teacher_e2e@academy.test",
        "role": User.Role.TEACHER,
        "institution": institution,
    }
)
teacher.set_password("TeacherPassword123!")
teacher.save()

student, _ = User.objects.get_or_create(
    username="student_e2e",
    defaults={
        "email": "student_e2e@academy.test",
        "role": User.Role.STUDENT,
        "institution": institution,
    }
)
student.set_password("StudentPassword123!")
student.save()

class_batch, _ = ClassBatch.objects.get_or_create(
    institution=institution,
    name="Batch 2026-A",
    defaults={"academic_year": "2026-2027"}
)

client.force_authenticate(user=teacher)

results = {}

# Step 1: Create Exam
now = timezone.now()
start_time = (now + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
end_time = start_time + timedelta(days=1)

res_create = client.post(
    "/api/v1/exams/",
    {
        "title": "Physics Comprehensive Midterm",
        "description": "Mechanics and Optics",
        "instructions": "Keep webcam active throughout.",
        "duration_minutes": 45,
        "starts_at": start_time.isoformat(),
        "ends_at": end_time.isoformat(),
        "passing_marks": 5.0,
        "camera_mandatory": True,
        "max_attempts": 1,
        "violation_limit": 3,
    },
    format="json",
)
if res_create.status_code == 201:
    exam_id = res_create.data["id"]
    results["Step 1: Create Exam"] = "PASS"
else:
    results["Step 1: Create Exam"] = f"FAIL ({res_create.data})"
    print(results)
    sys.exit(1)

# Step 2: Add 3 MCQs with correct answers
mcqs_to_add = [
    {
        "text": "What is the speed of light in vacuum?",
        "marks": 2.0,
        "options": [
            {"text": "3 x 10^8 m/s", "is_correct": True, "order": 1},
            {"text": "3 x 10^6 m/s", "is_correct": False, "order": 2},
            {"text": "1.5 x 10^8 m/s", "is_correct": False, "order": 3},
            {"text": "3 x 10^10 m/s", "is_correct": False, "order": 4},
        ],
    },
    {
        "text": "Which particle has a negative charge?",
        "marks": 2.0,
        "options": [
            {"text": "Proton", "is_correct": False, "order": 1},
            {"text": "Neutron", "is_correct": False, "order": 2},
            {"text": "Electron", "is_correct": True, "order": 3},
            {"text": "Photon", "is_correct": False, "order": 4},
        ],
    },
    {
        "text": "What is the unit of electric resistance?",
        "marks": 2.0,
        "options": [
            {"text": "Ohm", "is_correct": True, "order": 1},
            {"text": "Ampere", "is_correct": False, "order": 2},
            {"text": "Volt", "is_correct": False, "order": 3},
        ],
    },
]

q_ids = []
all_added = True
for mcq in mcqs_to_add:
    r = client.post(f"/api/v1/exams/{exam_id}/questions/", mcq, format="json")
    if r.status_code == 201:
        q_ids.append(r.data["id"])
    else:
        all_added = False
        print(f"Failed to add question: {r.data}")

results["Step 2: Add 3 MCQs with correct answers"] = "PASS" if all_added and len(q_ids) == 3 else "FAIL"

# Step 3: Edit question
q1_id = q_ids[0]
res_edit = client.patch(
    f"/api/v1/questions/{q1_id}/",
    {
        "text": "What is the approximate speed of light in vacuum?",
        "marks": 3.0,
    },
    format="json",
)
results["Step 3: Edit question"] = "PASS" if res_edit.status_code == 200 and res_edit.data["marks"] == "3.00" else "FAIL"

# Step 4: Duplicate question
res_dup = client.post(f"/api/v1/questions/{q1_id}/duplicate/")
if res_dup.status_code == 201:
    q_dup_id = res_dup.data["id"]
    results["Step 4: Duplicate question"] = "PASS"
else:
    q_dup_id = None
    results["Step 4: Duplicate question"] = "FAIL"

# Step 5: Delete question (delete the duplicated question)
res_del = client.delete(f"/api/v1/questions/{q_dup_id}/")
results["Step 5: Delete question"] = "PASS" if res_del.status_code == 204 else "FAIL"

# Step 6: Reorder questions
new_order = [q_ids[2], q_ids[0], q_ids[1]]
res_reorder = client.post(
    f"/api/v1/exams/{exam_id}/questions/reorder/",
    {"order_ids": new_order},
    format="json",
)
q_last = Question.objects.get(id=q_ids[2])
q_first = Question.objects.get(id=q_ids[0])
results["Step 6: Reorder questions"] = (
    "PASS" if res_reorder.status_code == 200 and q_last.order == 1 and q_first.order == 2 else "FAIL"
)

# Step 7: Student Preview works with no Previous button and saves no attempt data
init_attempt_count = Attempt.objects.count()
res_preview = client.get(f"/api/v1/exams/{exam_id}/preview/")
post_attempt_count = Attempt.objects.count()

preview_has_no_attempts = (init_attempt_count == post_attempt_count)
preview_status_ok = (res_preview.status_code == 200)
results["Step 7: Student Preview saves no attempt data"] = (
    "PASS" if preview_status_ok and preview_has_no_attempts else "FAIL"
)

# Step 8: Confirm correct answers are NEVER returned in student preview
answers_hidden = True
for q_data in res_preview.data.get("questions", []):
    for opt_data in q_data.get("options", []):
        if "is_correct" in opt_data:
            answers_hidden = False

results["Step 8: Correct answers never returned in preview API"] = "PASS" if answers_hidden else "FAIL"

# Step 9: Publish to a class
res_publish = client.post(
    f"/api/v1/exams/{exam_id}/publish/",
    {"class_batch_ids": [class_batch.id]},
    format="json",
)
results["Step 9: Publish to a class"] = (
    "PASS" if res_publish.status_code == 200 and res_publish.data["status"] == "PUBLISHED" else f"FAIL ({res_publish.data})"
)

# Step 10: Editing questions is blocked after a student has started
# Simulate a student starting an attempt
attempt = Attempt.objects.create(
    exam=Exam.objects.get(id=exam_id),
    student=student,
    attempt_number=1,
    status=Attempt.Status.IN_PROGRESS,
    started_at=timezone.now(),
)

res_blocked_add = client.post(
    f"/api/v1/exams/{exam_id}/questions/",
    {
        "text": "Blocked Question",
        "marks": 1,
        "options": [{"text": "A", "is_correct": True}, {"text": "B", "is_correct": False}],
    },
    format="json",
)
res_blocked_del = client.delete(f"/api/v1/questions/{q_ids[0]}/")
res_blocked_reorder = client.post(
    f"/api/v1/exams/{exam_id}/questions/reorder/",
    {"order_ids": [q_ids[0], q_ids[1], q_ids[2]]},
    format="json",
)

editing_blocked = (
    res_blocked_add.status_code == 400
    and res_blocked_del.status_code == 400
    and res_blocked_reorder.status_code == 400
)
results["Step 10: Editing questions blocked after student started"] = "PASS" if editing_blocked else "FAIL"

# Step 11: Attempt to unpublish while attempt exists -> blocked
res_blocked_unpub = client.post(f"/api/v1/exams/{exam_id}/unpublish/")
results["Step 11: Unpublish blocked while attempts exist"] = (
    "PASS" if res_blocked_unpub.status_code == 400 else "FAIL"
)

# Step 12: Clean up attempt and test successful unpublish
attempt.delete()
res_unpub = client.post(f"/api/v1/exams/{exam_id}/unpublish/")
results["Step 12: Unpublish reverts to DRAFT when no attempts"] = (
    "PASS" if res_unpub.status_code == 200 and Exam.objects.get(id=exam_id).status == "DRAFT" else "FAIL"
)

# ==========================================
# Phase 3 Flow Verification
# ==========================================

# Step 13: Student Self-Registration
student_reg_username = "student_live_flow"
existing_user = User.objects.filter(username=student_reg_username).first()
if existing_user:
    Attempt.objects.filter(student=existing_user).delete()
    existing_user.delete()

res_reg = client.post(
    "/api/v1/auth/register/",
    {
        "username": student_reg_username,
        "email": "student_live_flow@academy.test",
        "password": "LiveFlowPassword123!",
        "role": "STUDENT",
        "student_id": "STU-E2E-99",
        "class_batch": class_batch.id,
    },
    format="json",
)
results["Step 13: Student Registration"] = "PASS" if res_reg.status_code == 201 else f"FAIL ({res_reg.data})"

# Publish the exam again for the student's class
client.force_authenticate(user=teacher)
res_repub = client.post(
    f"/api/v1/exams/{exam_id}/publish/",
    {"class_batch_ids": [class_batch.id]},
    format="json",
)

# Authenticate as the registered student
live_student = User.objects.get(username=student_reg_username)
client.force_authenticate(user=live_student)

# Step 14: Student Assigned Exams List
# Make exam live now for student test and enable immediate results
exam_obj = Exam.objects.get(id=exam_id)
exam_obj.starts_at = timezone.now() - timedelta(minutes=5)
exam_obj.ends_at = timezone.now() + timedelta(hours=2)
exam_obj.show_results_immediately = True
exam_obj.save(update_fields=["starts_at", "ends_at", "show_results_immediately"])

res_student_exams = client.get("/api/v1/student/exams/")
has_assigned_exam = any(e["id"] == exam_id for e in res_student_exams.data) if res_student_exams.status_code == 200 else False
results["Step 14: Student Exams List shows assigned exam"] = "PASS" if has_assigned_exam else "FAIL"

# Step 15: Student Start Attempt
res_start = client.post(f"/api/v1/student/exams/{exam_id}/start/")
if res_start.status_code == 201:
    live_attempt_id = res_start.data["id"]
    results["Step 15: Student starts attempt with server timer"] = "PASS"
else:
    live_attempt_id = None
    results["Step 15: Student starts attempt with server timer"] = f"FAIL ({res_start.data})"

# Step 16: Current question delivered with NO is_correct
res_q1 = client.get(f"/api/v1/student/attempts/{live_attempt_id}/current-question/")
q1_no_leak = True
if res_q1.status_code == 200:
    for opt in res_q1.data.get("question", {}).get("options", []):
        if "is_correct" in opt:
            q1_no_leak = False
else:
    q1_no_leak = False
results["Step 16: Current question delivered without is_correct"] = "PASS" if q1_no_leak else "FAIL"

# Step 17: Answer Question 1 and advance
first_opt_id = res_q1.data["question"]["options"][0]["id"]
res_ans1 = client.post(
    f"/api/v1/student/attempts/{live_attempt_id}/answer/",
    {"option_id": first_opt_id},
    format="json",
)
results["Step 17: Answer Q1 advances pointer to Q2"] = (
    "PASS" if res_ans1.status_code == 200 and res_ans1.data["current_question_order"] == 2 else "FAIL"
)

# Step 18: Answer Question 2 and advance
res_q2 = client.get(f"/api/v1/student/attempts/{live_attempt_id}/current-question/")
q2_opt_id = res_q2.data["question"]["options"][0]["id"]
res_ans2 = client.post(
    f"/api/v1/student/attempts/{live_attempt_id}/answer/",
    {"option_id": q2_opt_id},
    format="json",
)
results["Step 18: Answer Q2 advances pointer to Q3"] = (
    "PASS" if res_ans2.status_code == 200 and res_ans2.data["current_question_order"] == 3 else "FAIL"
)

# Step 19: Answer Question 3 and submit exam
res_q3 = client.get(f"/api/v1/student/attempts/{live_attempt_id}/current-question/")
q3_opt_id = res_q3.data["question"]["options"][0]["id"]
res_ans3 = client.post(
    f"/api/v1/student/attempts/{live_attempt_id}/answer/",
    {"option_id": q3_opt_id},
    format="json",
)

res_submit = client.post(f"/api/v1/student/attempts/{live_attempt_id}/submit/")
results["Step 19: Final Exam Submit calculates score"] = (
    "PASS" if res_submit.status_code == 200 and res_submit.data["status"] == "SUBMITTED" and res_submit.data["score"] is not None else "FAIL"
)

# Step 20: Teacher checks Exam Analytics
client.force_authenticate(teacher)
res_analytics = client.get(f"/api/v1/exams/{exam_id}/analytics/")
results["Step 20: Teacher retrieves exam analytics"] = (
    "PASS" if res_analytics.status_code == 200 and res_analytics.data["completed_count"] >= 1 else "FAIL"
)

# Step 21: Teacher lists student attempts
res_attempts_list = client.get(f"/api/v1/exams/{exam_id}/attempts/")
results["Step 21: Teacher lists student attempts"] = (
    "PASS" if res_attempts_list.status_code == 200 and len(res_attempts_list.data.get("results", res_attempts_list.data)) >= 1 else "FAIL"
)

# Step 22: Teacher reviews attempt & updates review status to REVIEWED
res_review = client.get(f"/api/v1/teacher/attempts/{live_attempt_id}/review/")
res_patch_review = client.patch(
    f"/api/v1/teacher/attempts/{live_attempt_id}/review/",
    {"reviewed_status": "REVIEWED"},
    format="json",
)
results["Step 22: Teacher reviews attempt & updates status"] = (
    "PASS" if res_review.status_code == 200 and res_patch_review.status_code == 200 and res_patch_review.data["reviewed_status"] == "REVIEWED" else "FAIL"
)

# Step 23: Teacher exports results to CSV
res_csv = client.get(f"/api/v1/exams/{exam_id}/export-csv/")
results["Step 23: Teacher exports exam results as CSV"] = (
    "PASS" if res_csv.status_code == 200 and "text/csv" in res_csv["Content-Type"] else "FAIL"
)

print("\n--- DETAILED FLOW REPORT ---")
all_passed = True
for step, status_text in results.items():
    print(f"  {step}: {status_text}")
    if "FAIL" in status_text:
        all_passed = False

print("\nOVERALL FLOW STATUS:", "ALL PASSED" if all_passed else "SOME FAILED")
print("=" * 60)
