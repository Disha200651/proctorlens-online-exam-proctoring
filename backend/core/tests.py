from datetime import timedelta
from decimal import Decimal
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from accounts.models import StudentProfile

from .models import (
    Institution,
    ClassBatch,
    Exam,
    Question,
    Option,
    ExamAssignment,
    Attempt,
    Answer,
    Recording,
    RecordingChunk,
    ProctorEvent,
    AuditLog,
)

User = get_user_model()


class CoreModelAndAPITests(APITestCase):
    def setUp(self):
        self.institution = Institution.objects.create(
            name="Delhi Public School",
            timezone="Asia/Kolkata",
            email="admin@dps.edu",
        )
        self.admin = User.objects.create_superuser(
            username="admin_user",
            email="admin@dps.edu",
            password="AdminPassword123!",
            institution=self.institution,
        )
        self.teacher = User.objects.create_user(
            username="teacher_user",
            email="teacher@dps.edu",
            password="TeacherPassword123!",
            role=User.Role.TEACHER,
            institution=self.institution,
        )
        self.student = User.objects.create_user(
            username="student_user",
            email="student@dps.edu",
            password="StudentPassword123!",
            role=User.Role.STUDENT,
            institution=self.institution,
        )
        self.class_batch = ClassBatch.objects.create(
            institution=self.institution,
            name="Grade 10 - Section A",
            academic_year="2026-2027",
        )

    def test_health_check_endpoint(self):
        res = self.client.get("/api/v1/health/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["status"], "ok")
        self.assertIn("debug", res.data)

    def test_institution_permissions(self):
        self.client.force_authenticate(self.student)
        self.assertEqual(self.client.get("/api/v1/institutions/").status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.teacher)
        self.assertEqual(self.client.get("/api/v1/institutions/").status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.get("/api/v1/institutions/").status_code, status.HTTP_200_OK)

    def test_class_batch_permissions(self):
        self.client.force_authenticate(self.student)
        res = self.client.post(
            "/api/v1/classes/",
            {"name": "Grade 11 - A", "institution": self.institution.id},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.teacher)
        res = self.client.post(
            "/api/v1/classes/",
            {
                "name": "Grade 11 - A",
                "institution": self.institution.id,
                "academic_year": "2026-2027",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

    # ==========================================
    # Phase 2 Tests & Validation Rules
    # ==========================================

    def test_exam_creation_with_defaults(self):
        """Verifies default schedule (next full hour and +1 day) and auto-institution link."""
        self.client.force_authenticate(self.teacher)
        res = self.client.post(
            "/api/v1/exams/",
            {"title": "Mathematics Mid-Term", "description": "Calculus and Algebra"},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        data = res.data
        self.assertIsNotNone(data["starts_at"])
        self.assertIsNotNone(data["ends_at"])
        self.assertEqual(data["duration_minutes"], 30)
        self.assertEqual(data["status"], "DRAFT")

    def test_exam_validation_schedule_and_duration(self):
        """Validates: end must be after start, duration must not exceed window."""
        self.client.force_authenticate(self.teacher)
        now = timezone.now()

        # 1. End before start -> Fails
        res_end_before = self.client.post(
            "/api/v1/exams/",
            {
                "title": "Invalid Schedule Exam",
                "starts_at": (now + timedelta(hours=2)).isoformat(),
                "ends_at": (now + timedelta(hours=1)).isoformat(),
                "duration_minutes": 30,
            },
            format="json",
        )
        self.assertEqual(res_end_before.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("ends_at", res_end_before.data)

        # 2. Duration exceeds window -> Fails
        res_dur_exceeds = self.client.post(
            "/api/v1/exams/",
            {
                "title": "Duration Exceeds Exam",
                "starts_at": now.isoformat(),
                "ends_at": (now + timedelta(minutes=30)).isoformat(),
                "duration_minutes": 60,  # 60 mins > 30 mins window
            },
            format="json",
        )
        self.assertEqual(res_dur_exceeds.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("duration_minutes", res_dur_exceeds.data)

        # 3. Max attempts < 1 -> Fails
        res_attempts = self.client.post(
            "/api/v1/exams/",
            {"title": "Bad Attempts", "max_attempts": 0},
            format="json",
        )
        self.assertEqual(res_attempts.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("max_attempts", res_attempts.data)

        # 4. Violation limit < 1 -> Fails
        res_violation = self.client.post(
            "/api/v1/exams/",
            {"title": "Bad Violation Limit", "violation_limit": 0},
            format="json",
        )
        self.assertEqual(res_violation.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("violation_limit", res_violation.data)

    def test_passing_marks_cannot_exceed_total_marks(self):
        """Validates that passing marks cannot exceed total marks when questions exist."""
        self.client.force_authenticate(self.teacher)
        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Physics Exam",
            starts_at=timezone.now(),
            ends_at=timezone.now() + timedelta(hours=2),
            duration_minutes=30,
        )
        # Add a question with 2 marks
        q = Question.objects.create(exam=exam, text="Question 1", marks=2.0, order=1)
        Option.objects.create(question=q, text="Opt A", is_correct=True, order=1)
        Option.objects.create(question=q, text="Opt B", is_correct=False, order=2)

        # Update passing marks to 5.0 (exceeds total marks of 2.0) -> Fails
        res = self.client.patch(
            f"/api/v1/exams/{exam.id}/",
            {"passing_marks": 5.0},
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("passing_marks", res.data)

        # Update passing marks to 2.0 (<= total marks) -> Succeeds
        res_valid = self.client.patch(
            f"/api/v1/exams/{exam.id}/",
            {"passing_marks": 2.0},
            format="json",
        )
        self.assertEqual(res_valid.status_code, status.HTTP_200_OK)

    def test_question_duplicate_and_reorder(self):
        self.client.force_authenticate(self.teacher)
        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Chemistry Exam",
            starts_at=timezone.now(),
            ends_at=timezone.now() + timedelta(hours=2),
            duration_minutes=30,
        )
        q1 = Question.objects.create(exam=exam, text="Question 1", order=1, marks=1)
        Option.objects.create(question=q1, text="Opt 1", is_correct=True, order=1)
        Option.objects.create(question=q1, text="Opt 2", is_correct=False, order=2)

        q2 = Question.objects.create(exam=exam, text="Question 2", order=2, marks=1)
        Option.objects.create(question=q2, text="Opt A", is_correct=True, order=1)
        Option.objects.create(question=q2, text="Opt B", is_correct=False, order=2)

        # Duplicate q1
        dup_res = self.client.post(f"/api/v1/questions/{q1.id}/duplicate/")
        self.assertEqual(dup_res.status_code, status.HTTP_201_CREATED)
        self.assertIn("(Copy)", dup_res.data["text"])
        q3_id = dup_res.data["id"]

        # Reorder questions: [q2, q3, q1]
        reorder_res = self.client.post(
            f"/api/v1/exams/{exam.id}/questions/reorder/",
            {"order_ids": [q2.id, q3_id, q1.id]},
            format="json",
        )
        self.assertEqual(reorder_res.status_code, status.HTTP_200_OK)
        q2.refresh_from_db()
        q1.refresh_from_db()
        self.assertEqual(q2.order, 1)
        self.assertEqual(q1.order, 3)

    def test_publish_and_unpublish_flow(self):
        self.client.force_authenticate(self.teacher)
        now = timezone.now()
        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Biology Exam",
            starts_at=now + timedelta(hours=1),
            ends_at=now + timedelta(hours=3),
            duration_minutes=40,
        )

        # Publish without questions -> Fails
        pub_fail = self.client.post(f"/api/v1/exams/{exam.id}/publish/", {}, format="json")
        self.assertEqual(pub_fail.status_code, status.HTTP_400_BAD_REQUEST)

        # Add valid question
        q = Question.objects.create(exam=exam, text="What is mitochondria?", marks=2, order=1)
        Option.objects.create(question=q, text="Powerhouse", is_correct=True, order=1)
        Option.objects.create(question=q, text="Digestive", is_correct=False, order=2)

        # Publish with class assignment -> Succeeds
        pub_res = self.client.post(
            f"/api/v1/exams/{exam.id}/publish/",
            {"class_batch_ids": [self.class_batch.id]},
            format="json",
        )
        self.assertEqual(pub_res.status_code, status.HTTP_200_OK)
        self.assertEqual(pub_res.data["status"], "PUBLISHED")
        self.assertEqual(len(pub_res.data["assignments"]), 1)

        # Unpublish -> Reverts to DRAFT
        unpub_res = self.client.post(f"/api/v1/exams/{exam.id}/unpublish/")
        self.assertEqual(unpub_res.status_code, status.HTTP_200_OK)
        exam.refresh_from_db()
        self.assertEqual(exam.status, Exam.Status.DRAFT)

    def test_preview_does_not_create_attempt_or_reveal_answers(self):
        """Verifies Student Preview: 0 attempts created and is_correct is never exposed."""
        self.client.force_authenticate(self.teacher)
        now = timezone.now()
        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Civics Exam",
            starts_at=now,
            ends_at=now + timedelta(hours=2),
            duration_minutes=30,
        )
        q = Question.objects.create(exam=exam, text="Capital of India?", marks=1, order=1)
        Option.objects.create(question=q, text="New Delhi", is_correct=True, order=1)
        Option.objects.create(question=q, text="Mumbai", is_correct=False, order=2)

        initial_attempt_count = Attempt.objects.count()

        # Call preview endpoint
        preview_res = self.client.get(f"/api/v1/exams/{exam.id}/preview/")
        self.assertEqual(preview_res.status_code, status.HTTP_200_OK)
        self.assertEqual(preview_res.data["title"], "Civics Exam")

        # 1. Assert NO attempt was created in DB
        self.assertEqual(Attempt.objects.count(), initial_attempt_count)

        # 2. Assert is_correct is NEVER exposed in the preview options
        for question_data in preview_res.data["questions"]:
            for option_data in question_data["options"]:
                self.assertNotIn("is_correct", option_data)

    def test_exam_attempt_lock_protection(self):
        """Once students start an exam attempt, questions cannot be edited or deleted."""
        self.client.force_authenticate(self.teacher)
        now = timezone.now()
        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="History Exam",
            status=Exam.Status.PUBLISHED,
            starts_at=now,
            ends_at=now + timedelta(hours=2),
            duration_minutes=30,
        )
        q = Question.objects.create(exam=exam, text="Year of Independence?", marks=1, order=1)
        Option.objects.create(question=q, text="1947", is_correct=True, order=1)
        Option.objects.create(question=q, text="1950", is_correct=False, order=2)

        # Student starts an attempt
        Attempt.objects.create(
            exam=exam,
            student=self.student,
            attempt_number=1,
            status=Attempt.Status.IN_PROGRESS,
            started_at=now,
        )

        # Adding question is blocked
        add_q_res = self.client.post(
            f"/api/v1/exams/{exam.id}/questions/",
            {
                "text": "Another Question",
                "marks": 1,
                "options": [{"text": "A", "is_correct": True}, {"text": "B", "is_correct": False}],
            },
            format="json",
        )
        self.assertEqual(add_q_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Deleting question is blocked
        del_q_res = self.client.delete(f"/api/v1/questions/{q.id}/")
        self.assertEqual(del_q_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Unpublishing is blocked
        unpub_res = self.client.post(f"/api/v1/exams/{exam.id}/unpublish/")
        self.assertEqual(unpub_res.status_code, status.HTTP_400_BAD_REQUEST)

    # ==========================================
    # Phase 3: Student Live Exam Flow Tests
    # ==========================================

    def test_student_registration_endpoint(self):
        """Verify student registration creates User and StudentProfile in Main Institution."""
        res = self.client.post(
            "/api/v1/auth/register/",
            {
                "username": "new_student",
                "email": "new_student@school.edu",
                "password": "SecurePassword123!",
                "role": "STUDENT",
                "student_id": "STU101",
                "class_batch": self.class_batch.id,
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["username"], "new_student")
        self.assertEqual(res.data["role"], "STUDENT")

        user = User.objects.get(username="new_student")
        self.assertEqual(user.student_profile.student_id, "STU101")
        self.assertEqual(user.student_profile.class_batch, self.class_batch)

    def test_student_exam_list_only_assigned(self):
        """Student should only see published exams assigned to their class batch or account."""
        StudentProfile.objects.create(user=self.student, student_id="S001", class_batch=self.class_batch)
        now = timezone.now()

        # Exam 1: Published and assigned to class batch
        exam_assigned = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Assigned Exam",
            status=Exam.Status.PUBLISHED,
            starts_at=now,
            ends_at=now + timedelta(hours=2),
            duration_minutes=30,
        )
        ExamAssignment.objects.create(exam=exam_assigned, class_batch=self.class_batch)

        # Exam 2: Published but NOT assigned to student or class
        exam_unassigned = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Unassigned Exam",
            status=Exam.Status.PUBLISHED,
            starts_at=now,
            ends_at=now + timedelta(hours=2),
            duration_minutes=30,
        )

        # Exam 3: Draft exam (even if assigned, not published)
        exam_draft = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Draft Exam",
            status=Exam.Status.DRAFT,
            starts_at=now,
            ends_at=now + timedelta(hours=2),
            duration_minutes=30,
        )
        ExamAssignment.objects.create(exam=exam_draft, class_batch=self.class_batch)

        self.client.force_authenticate(self.student)
        res = self.client.get("/api/v1/student/exams/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        exam_ids = [e["id"] for e in res.data]
        self.assertIn(exam_assigned.id, exam_ids)
        self.assertNotIn(exam_unassigned.id, exam_ids)
        self.assertNotIn(exam_draft.id, exam_ids)

    def test_student_exam_start_attempt_window_and_limits(self):
        """Start endpoint creates Attempt with server-authoritative timer, enforces schedule & max attempts."""
        StudentProfile.objects.create(user=self.student, student_id="S002", class_batch=self.class_batch)
        now = timezone.now()

        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Chemistry Test",
            status=Exam.Status.PUBLISHED,
            starts_at=now - timedelta(minutes=5),
            ends_at=now + timedelta(minutes=20),
            duration_minutes=30,  # 30 mins, but window ends in 20 mins -> ends_at capped to exam.ends_at
            max_attempts=1,
        )
        ExamAssignment.objects.create(exam=exam, class_batch=self.class_batch)

        self.client.force_authenticate(self.student)
        start_res = self.client.post(f"/api/v1/student/exams/{exam.id}/start/")
        self.assertEqual(start_res.status_code, status.HTTP_201_CREATED)
        attempt_id = start_res.data["id"]
        self.assertEqual(start_res.data["attempt_number"], 1)
        self.assertEqual(start_res.data["status"], "IN_PROGRESS")

        attempt = Attempt.objects.get(id=attempt_id)
        # Verify server-authoritative timer capped at exam.ends_at
        self.assertAlmostEqual(attempt.ends_at.timestamp(), exam.ends_at.timestamp(), delta=2)

        # Resuming the in-progress attempt returns 200 with existing attempt
        resume_res = self.client.post(f"/api/v1/student/exams/{exam.id}/start/")
        self.assertEqual(resume_res.status_code, status.HTTP_200_OK)
        self.assertEqual(resume_res.data["id"], attempt_id)

    def test_current_question_no_is_correct(self):
        """Student current-question API delivers 1 question at a time and NEVER leaks is_correct."""
        StudentProfile.objects.create(user=self.student, student_id="S003", class_batch=self.class_batch)
        now = timezone.now()
        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="General Knowledge",
            status=Exam.Status.PUBLISHED,
            starts_at=now - timedelta(minutes=5),
            ends_at=now + timedelta(hours=1),
            duration_minutes=30,
        )
        ExamAssignment.objects.create(exam=exam, class_batch=self.class_batch)

        q1 = Question.objects.create(exam=exam, text="Question 1?", marks=2, negative_marks=0.5, order=1)
        Option.objects.create(question=q1, text="Q1 Opt A", is_correct=True, order=1)
        Option.objects.create(question=q1, text="Q1 Opt B", is_correct=False, order=2)

        q2 = Question.objects.create(exam=exam, text="Question 2?", marks=2, negative_marks=0.5, order=2)
        Option.objects.create(question=q2, text="Q2 Opt A", is_correct=False, order=1)
        Option.objects.create(question=q2, text="Q2 Opt B", is_correct=True, order=2)

        attempt = Attempt.objects.create(
            exam=exam,
            student=self.student,
            attempt_number=1,
            status=Attempt.Status.IN_PROGRESS,
            started_at=now,
            ends_at=now + timedelta(minutes=30),
            current_question_order=1,
        )

        self.client.force_authenticate(self.student)
        q_res = self.client.get(f"/api/v1/student/attempts/{attempt.id}/current-question/")
        self.assertEqual(q_res.status_code, status.HTTP_200_OK)
        self.assertEqual(q_res.data["current_question_order"], 1)
        self.assertEqual(q_res.data["question"]["text"], "Question 1?")

        # Strict check: is_correct is not present in options or question
        for opt in q_res.data["question"]["options"]:
            self.assertNotIn("is_correct", opt)

    def test_answer_advances_and_prevents_going_back(self):
        """Posting an answer advances pointer, saves choice, and disallows answering previous questions."""
        StudentProfile.objects.create(user=self.student, student_id="S004", class_batch=self.class_batch)
        now = timezone.now()
        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Physics One Way",
            status=Exam.Status.PUBLISHED,
            starts_at=now,
            ends_at=now + timedelta(hours=1),
            duration_minutes=30,
        )
        ExamAssignment.objects.create(exam=exam, class_batch=self.class_batch)

        q1 = Question.objects.create(exam=exam, text="Speed of light?", marks=1, order=1)
        opt1 = Option.objects.create(question=q1, text="3x10^8 m/s", is_correct=True, order=1)
        Option.objects.create(question=q1, text="300 m/s", is_correct=False, order=2)

        q2 = Question.objects.create(exam=exam, text="Unit of force?", marks=1, order=2)
        Option.objects.create(question=q2, text="Newton", is_correct=True, order=1)
        Option.objects.create(question=q2, text="Joule", is_correct=False, order=2)

        attempt = Attempt.objects.create(
            exam=exam,
            student=self.student,
            attempt_number=1,
            status=Attempt.Status.IN_PROGRESS,
            started_at=now,
            ends_at=now + timedelta(minutes=30),
            current_question_order=1,
        )

        self.client.force_authenticate(self.student)

        # Answer question 1
        ans_res = self.client.post(
            f"/api/v1/student/attempts/{attempt.id}/answer/",
            {"option_id": opt1.id},
            format="json",
        )
        self.assertEqual(ans_res.status_code, status.HTTP_200_OK)
        self.assertEqual(ans_res.data["current_question_order"], 2)

        attempt.refresh_from_db()
        self.assertEqual(attempt.current_question_order, 2)
        self.assertEqual(attempt.answers.count(), 1)
        self.assertEqual(attempt.answers.first().selected_option, opt1)

        # Current question is now Question 2
        q2_res = self.client.get(f"/api/v1/student/attempts/{attempt.id}/current-question/")
        self.assertEqual(q2_res.status_code, status.HTTP_200_OK)
        self.assertEqual(q2_res.data["current_question_order"], 2)
        self.assertEqual(q2_res.data["question"]["text"], "Unit of force?")

    def test_attempt_submit_and_score_calculation(self):
        """Submit endpoint calculates positive and negative marks, updates status, and respects show_results_immediately."""
        StudentProfile.objects.create(user=self.student, student_id="S005", class_batch=self.class_batch)
        now = timezone.now()
        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Biology Final",
            status=Exam.Status.PUBLISHED,
            starts_at=now,
            ends_at=now + timedelta(hours=1),
            duration_minutes=30,
            show_results_immediately=True,
            passing_marks=2.0,
        )
        ExamAssignment.objects.create(exam=exam, class_batch=self.class_batch)

        q1 = Question.objects.create(exam=exam, text="Q1", marks=3, negative_marks=1, order=1)
        opt1_correct = Option.objects.create(question=q1, text="C1", is_correct=True, order=1)
        Option.objects.create(question=q1, text="W1", is_correct=False, order=2)

        q2 = Question.objects.create(exam=exam, text="Q2", marks=2, negative_marks=0.5, order=2)
        Option.objects.create(question=q2, text="C2", is_correct=True, order=1)
        opt2_wrong = Option.objects.create(question=q2, text="W2", is_correct=False, order=2)

        attempt = Attempt.objects.create(
            exam=exam,
            student=self.student,
            attempt_number=1,
            status=Attempt.Status.IN_PROGRESS,
            started_at=now,
            ends_at=now + timedelta(minutes=30),
            current_question_order=3,
        )
        # Q1 answered correctly (+3), Q2 answered incorrectly (-0.5) => Total Score = 2.5
        Answer.objects.create(attempt=attempt, question=q1, selected_option=opt1_correct)
        Answer.objects.create(attempt=attempt, question=q2, selected_option=opt2_wrong)

        self.client.force_authenticate(self.student)
        sub_res = self.client.post(f"/api/v1/student/attempts/{attempt.id}/submit/")
        self.assertEqual(sub_res.status_code, status.HTTP_200_OK)
        self.assertEqual(float(sub_res.data["score"]), 2.5)
        self.assertTrue(sub_res.data["passed"])
        self.assertEqual(sub_res.data["status"], "SUBMITTED")

        attempt.refresh_from_db()
        self.assertEqual(attempt.status, Attempt.Status.SUBMITTED)
        self.assertEqual(attempt.score, Decimal("2.50"))

    def test_expired_attempt_auto_submit_hides_score_when_disabled(self):
        """An expired attempt must not leak score or answer key when results are private."""
        StudentProfile.objects.create(user=self.student, student_id="S009", class_batch=self.class_batch)
        now = timezone.now()
        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Private Results Exam",
            status=Exam.Status.PUBLISHED,
            starts_at=now - timedelta(hours=2),
            ends_at=now + timedelta(hours=1),
            duration_minutes=30,
            show_results_immediately=False,
            show_answer_key=False,
        )
        ExamAssignment.objects.create(exam=exam, class_batch=self.class_batch)

        q = Question.objects.create(exam=exam, text="Q1", marks=1, order=1)
        Option.objects.create(question=q, text="A", is_correct=True, order=1)
        Option.objects.create(question=q, text="B", is_correct=False, order=2)

        attempt = Attempt.objects.create(
            exam=exam,
            student=self.student,
            attempt_number=1,
            status=Attempt.Status.IN_PROGRESS,
            started_at=now - timedelta(hours=1),
            ends_at=now - timedelta(minutes=1),
            current_question_order=1,
        )

        self.client.force_authenticate(self.student)
        res = self.client.get(f"/api/v1/student/attempts/{attempt.id}/current-question/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertTrue(res.data["auto_submitted"])
        self.assertIsNone(res.data["result"]["score"])
        self.assertIsNone(res.data["result"]["passed"])
        self.assertFalse(res.data["result"]["show_answer_key"])
        self.assertEqual(res.data["result"]["answer_key"], [])

        attempt.refresh_from_db()
        self.assertEqual(attempt.status, Attempt.Status.AUTO_SUBMITTED)

    def test_show_answer_key_when_enabled(self):
        """Verifies that if show_answer_key is enabled on the exam, the response includes full key answers."""
        StudentProfile.objects.create(user=self.student, student_id="S006", class_batch=self.class_batch)
        now = timezone.now()
        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Computer Science",
            status=Exam.Status.PUBLISHED,
            starts_at=now,
            ends_at=now + timedelta(hours=1),
            duration_minutes=30,
            show_results_immediately=True,
            show_answer_key=True,
        )
        ExamAssignment.objects.create(exam=exam, class_batch=self.class_batch)

        q1 = Question.objects.create(exam=exam, text="Expand RAM", marks=1, order=1)
        opt1_correct = Option.objects.create(question=q1, text="Random Access Memory", is_correct=True, order=1)
        Option.objects.create(question=q1, text="Read And Memory", is_correct=False, order=2)

        attempt = Attempt.objects.create(
            exam=exam,
            student=self.student,
            attempt_number=1,
            status=Attempt.Status.IN_PROGRESS,
            started_at=now,
            ends_at=now + timedelta(minutes=30),
            current_question_order=2,
        )
        Answer.objects.create(attempt=attempt, question=q1, selected_option=opt1_correct)

        self.client.force_authenticate(self.student)
        sub_res = self.client.post(f"/api/v1/student/attempts/{attempt.id}/submit/")
        self.assertEqual(sub_res.status_code, status.HTTP_200_OK)
        self.assertTrue(sub_res.data["show_answer_key"])
        self.assertIn("answer_key", sub_res.data)
        self.assertEqual(len(sub_res.data["answer_key"]), 1)

        key_item = sub_res.data["answer_key"][0]
        self.assertEqual(key_item["question_text"], "Expand RAM")
        self.assertEqual(key_item["correct_option_text"], "Random Access Memory")
        self.assertEqual(key_item["selected_option_text"], "Random Access Memory")
        self.assertTrue(key_item["is_correct"])

    # ==========================================
    # Phase 4: Camera Recording & Proctor Events Tests
    # ==========================================

    def test_recording_chunk_upload(self):
        """Verifies that WebM video chunks uploaded by MediaRecorder are saved to disk."""
        StudentProfile.objects.create(user=self.student, student_id="S007", class_batch=self.class_batch)
        now = timezone.now()
        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Video Monitored Exam",
            status=Exam.Status.PUBLISHED,
            starts_at=now,
            ends_at=now + timedelta(hours=1),
            duration_minutes=30,
        )
        attempt = Attempt.objects.create(
            exam=exam,
            student=self.student,
            attempt_number=1,
            status=Attempt.Status.IN_PROGRESS,
            started_at=now,
            ends_at=now + timedelta(minutes=30),
        )

        dummy_chunk = SimpleUploadedFile("chunk_01.webm", b"GHOST_WEBM_BYTES_12345", content_type="video/webm")

        self.client.force_authenticate(self.student)
        res = self.client.post(
            f"/api/v1/proctor/attempts/{attempt.id}/chunks/",
            {"sequence": 1, "chunk": dummy_chunk},
            format="multipart",
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["sequence"], 1)

        recording = Recording.objects.get(attempt=attempt)
        self.assertEqual(recording.chunks.count(), 1)
        self.assertGreater(recording.size_bytes, 0)

        # A page refresh restarts the client sequence at 1 — the server must append
        # rather than reject or overwrite the existing chunk.
        refresh_chunk = SimpleUploadedFile("chunk_01_retry.webm", b"GHOST_WEBM_BYTES_67890", content_type="video/webm")
        retry_res = self.client.post(
            f"/api/v1/proctor/attempts/{attempt.id}/chunks/",
            {"sequence": 1, "chunk": refresh_chunk},
            format="multipart",
        )
        self.assertEqual(retry_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(retry_res.data["sequence"], 2)
        self.assertEqual(recording.chunks.count(), 2)

    def test_proctor_event_logging_and_auto_submit_on_violation_limit(self):
        """Verifies logging of proctor violations (tab switch, blur) and auto-submit upon hitting violation_limit."""
        StudentProfile.objects.create(user=self.student, student_id="S008", class_batch=self.class_batch)
        now = timezone.now()
        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Strict Proctor Exam",
            status=Exam.Status.PUBLISHED,
            starts_at=now,
            ends_at=now + timedelta(hours=1),
            duration_minutes=30,
            violation_limit=2,  # Auto-submit after 2 violations
        )
        attempt = Attempt.objects.create(
            exam=exam,
            student=self.student,
            attempt_number=1,
            status=Attempt.Status.IN_PROGRESS,
            started_at=now,
            ends_at=now + timedelta(minutes=30),
        )

        self.client.force_authenticate(self.student)

        # 1. First violation (e.g. TAB_SWITCH)
        res1 = self.client.post(
            f"/api/v1/proctor/attempts/{attempt.id}/events/",
            {
                "event_type": "TAB_SWITCH",
                "severity": "WARNING",
                "details": {"action": "window_blur"},
            },
            format="json",
        )
        self.assertEqual(res1.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res1.data["violation_count"], 1)
        self.assertFalse(res1.data["auto_submitted"])

        # 2. Second violation (e.g. FULLSCREEN_EXIT) -> hits violation_limit of 2 -> Auto-submit!
        res2 = self.client.post(
            f"/api/v1/proctor/attempts/{attempt.id}/events/",
            {
                "event_type": "FULLSCREEN_EXIT",
                "severity": "WARNING",
                "details": {"action": "exit_fullscreen"},
            },
            format="json",
        )
        self.assertEqual(res2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res2.data["violation_count"], 2)
        self.assertTrue(res2.data["auto_submitted"])

        attempt.refresh_from_db()
        self.assertEqual(attempt.status, Attempt.Status.AUTO_SUBMITTED)

    # ==========================================
    # Phase 5: Results, Analytics & Teacher Review Tests
    # ==========================================

    def test_exam_analytics_calculation(self):
        """Verifies calculations for exam analytics (avg score, pass rate, violation counts)."""
        now = timezone.now()
        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Analytics Test Exam",
            status=Exam.Status.PUBLISHED,
            starts_at=now,
            ends_at=now + timedelta(hours=2),
            duration_minutes=45,
            passing_marks=5.0,
        )
        q1 = Question.objects.create(exam=exam, text="Q1", marks=10, order=1)

        # 2 attempts: student 1 scored 8 (passed), student 2 scored 4 (failed)
        StudentProfile.objects.create(user=self.student, student_id="S_AN1", class_batch=self.class_batch)
        att1 = Attempt.objects.create(
            exam=exam,
            student=self.student,
            attempt_number=1,
            status=Attempt.Status.SUBMITTED,
            score=Decimal("8.00"),
            started_at=now,
            submitted_at=now + timedelta(minutes=20),
        )

        User = get_user_model()
        student2 = User.objects.create_user(
            username="student_an2",
            email="an2@test.com",
            password="Password123!",
            role="STUDENT",
            institution=self.institution,
        )
        StudentProfile.objects.create(user=student2, student_id="S_AN2", class_batch=self.class_batch)
        att2 = Attempt.objects.create(
            exam=exam,
            student=student2,
            attempt_number=1,
            status=Attempt.Status.SUBMITTED,
            score=Decimal("4.00"),
            started_at=now,
            submitted_at=now + timedelta(minutes=25),
        )

        # Log 1 violation on att2
        ProctorEvent.objects.create(
            attempt=att2,
            event_type="TAB_SWITCH",
            severity=ProctorEvent.Severity.WARNING,
            occurred_at=now + timedelta(minutes=5),
        )

        self.client.force_authenticate(self.teacher)
        res = self.client.get(f"/api/v1/exams/{exam.id}/analytics/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["completed_count"], 2)
        self.assertEqual(float(res.data["average_score"]), 6.0)
        self.assertEqual(float(res.data["highest_score"]), 8.0)
        self.assertEqual(float(res.data["lowest_score"]), 4.0)
        self.assertEqual(res.data["pass_count"], 1)
        self.assertEqual(res.data["pass_percentage"], 50.0)
        self.assertEqual(res.data["total_violations"], 1)

    def test_exam_attempts_list_and_search(self):
        """Verifies teacher attempts list endpoint with search and status filtering."""
        now = timezone.now()
        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Attempts List Exam",
            status=Exam.Status.PUBLISHED,
        )
        StudentProfile.objects.create(user=self.student, student_id="ROLL_99", class_batch=self.class_batch)
        att = Attempt.objects.create(
            exam=exam,
            student=self.student,
            attempt_number=1,
            status=Attempt.Status.SUBMITTED,
            score=Decimal("5.00"),
        )

        self.client.force_authenticate(self.teacher)
        # Search by roll number
        res = self.client.get(f"/api/v1/exams/{exam.id}/attempts/?search=ROLL_99")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        results = res.data["results"] if "results" in res.data else res.data
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["roll_number"], "ROLL_99")
        self.assertEqual(results[0]["status"], "SUBMITTED")

    def test_teacher_attempt_review_and_status_update(self):
        """Verifies teacher can view attempt answers, events, and update review status to SUSPICIOUS."""
        now = timezone.now()
        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="Review Exam",
            status=Exam.Status.PUBLISHED,
        )
        q = Question.objects.create(exam=exam, text="Sample Q", marks=2, order=1)
        c_opt = Option.objects.create(question=q, text="Correct", is_correct=True, order=1)
        w_opt = Option.objects.create(question=q, text="Wrong", is_correct=False, order=2)

        att = Attempt.objects.create(
            exam=exam,
            student=self.student,
            attempt_number=1,
            status=Attempt.Status.SUBMITTED,
            score=Decimal("2.00"),
        )
        Answer.objects.create(attempt=att, question=q, selected_option=c_opt)

        self.client.force_authenticate(self.teacher)

        # GET review details
        res = self.client.get(f"/api/v1/teacher/attempts/{att.id}/review/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn("answer_key", res.data)
        self.assertIn("proctor_events", res.data)
        self.assertIn("recording", res.data)

        # PATCH review status to SUSPICIOUS
        patch_res = self.client.patch(
            f"/api/v1/teacher/attempts/{att.id}/review/",
            {"reviewed_status": "SUSPICIOUS"},
            format="json",
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data["reviewed_status"], "SUSPICIOUS")

        att.refresh_from_db()
        self.assertEqual(att.reviewed_status, Attempt.ReviewStatus.SUSPICIOUS)
        self.assertEqual(att.reviewed_by, self.teacher)

    def test_exam_export_csv(self):
        """Verifies that exam results export generates valid CSV content with appropriate headers."""
        now = timezone.now()
        exam = Exam.objects.create(
            institution=self.institution,
            teacher=self.teacher,
            title="CSV Export Exam",
            status=Exam.Status.PUBLISHED,
        )
        att = Attempt.objects.create(
            exam=exam,
            student=self.student,
            attempt_number=1,
            status=Attempt.Status.SUBMITTED,
            score=Decimal("7.50"),
        )

        self.client.force_authenticate(self.teacher)
        res = self.client.get(f"/api/v1/exams/{exam.id}/export-csv/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res["Content-Type"], "text/csv; charset=utf-8")
        self.assertIn(f"proctorlens_exam_{exam.id}_results.csv", res["Content-Disposition"])

        content = res.content.decode("utf-8-sig")
        self.assertIn("Roll Number,Student Name,Username,Email", content)
        self.assertIn(self.student.username, content)

