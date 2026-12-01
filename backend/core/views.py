import csv
import random
from datetime import timedelta
from decimal import Decimal

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q, Avg, Max, Min, Count
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status, serializers, parsers
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import PermissionDenied, ValidationError
from drf_spectacular.utils import extend_schema, inline_serializer, OpenApiParameter

from accounts.permissions import IsAdminRole, IsTeacherRole, IsAdminOrTeacher, IsStudentRole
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
)
from .serializers import (
    InstitutionSerializer,
    ClassBatchSerializer,
    ExamListSerializer,
    ExamDetailSerializer,
    QuestionSerializer,
    QuestionReorderSerializer,
    ExamAssignmentSerializer,
    ExamPublishSerializer,
    ExamPreviewSerializer,
    StudentExamListSerializer,
    AttemptStartSerializer,
    StudentQuestionSerializer,
    AnswerSubmitSerializer,
    AttemptResultSerializer,
    AnswerKeyItemSerializer,
    RecordingChunkUploadSerializer,
    ProctorEventCreateSerializer,
    ProctorEventListSerializer,
    RecordingChunkDetailSerializer,
    TeacherAttemptListSerializer,
    AttemptReviewStatusUpdateSerializer,
)


# ==========================================
# Phase 1 Core Views (Preserved)
# ==========================================

class HealthView(APIView):
    """Public health check endpoint."""
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(
        summary="Service health check",
        description="Public endpoint to check if ProctorLens API is running.",
        responses={
            200: inline_serializer(
                name="HealthStatusResponse",
                fields={
                    "status": serializers.CharField(),
                    "service": serializers.CharField(),
                    "version": serializers.CharField(),
                },
            )
        },
    )
    def get(self, request):
        return Response({
            "status": "ok",
            "service": "ProctorLens API",
            "version": "v1",
            "debug": bool(settings.DEBUG),
        })


@extend_schema(summary="List or create institutions (Admin only)")
class InstitutionListCreateView(generics.ListCreateAPIView):
    queryset = Institution.objects.all().order_by("name")
    serializer_class = InstitutionSerializer
    permission_classes = [IsAdminRole]


@extend_schema(summary="Retrieve, update or delete an institution (Admin only)")
class InstitutionDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Institution.objects.all()
    serializer_class = InstitutionSerializer
    permission_classes = [IsAdminRole]


@extend_schema(summary="List or create classes/batches (List: Public, Create: Admin & Teacher)")
class ClassBatchListCreateView(generics.ListCreateAPIView):
    serializer_class = ClassBatchSerializer

    def get_permissions(self):
        if self.request.method == "GET":
            return [permissions.AllowAny()]
        return [IsAdminOrTeacher()]

    def get_queryset(self):
        qs = ClassBatch.objects.select_related("institution").filter(is_active=True).order_by("name")
        user = self.request.user
        if not user or not user.is_authenticated:
            return qs
        if user.is_superuser or user.role == "ADMIN":
            return qs
        if user.role == "TEACHER":
            return qs.filter(institution_id=user.institution_id) if user.institution_id else qs.none()
        return qs

    def perform_create(self, serializer):
        user = self.request.user
        institution = serializer.validated_data.get("institution") 
    
        if not institution:
            institution = user.institution
            if not institution:
                raise ValidationError({"institution": "User does not belong to any institution."})
        elif not user.is_superuser and user.role != "ADMIN" and institution.id != user.institution_id:
            raise PermissionDenied("You can only create classes for your own institution.")
        serializer.save(institution=institution)


@extend_schema(summary="Retrieve, update or delete a class/batch (Admin & Teacher)")
class ClassBatchDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = ClassBatchSerializer
    permission_classes = [IsAdminOrTeacher]

    def get_queryset(self):
        qs = ClassBatch.objects.select_related("institution").all()
        user = self.request.user
        if user.is_superuser or user.role == "ADMIN":
            return qs
        return qs.filter(institution_id=user.institution_id) if user.institution_id else qs.none()


# ==========================================
# Phase 2: Teacher Exam Builder & Management
# ==========================================

@extend_schema(
    summary="List or create exams (Teacher & Admin)",
    description="Lists exams filtered by status or role. Allows teachers to create new draft exams.",
)
class ExamListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAdminOrTeacher]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return ExamDetailSerializer
        return ExamListSerializer

    def get_queryset(self):
        user = self.request.user
        qs = Exam.objects.select_related("teacher", "institution").prefetch_related("questions").order_by("-created_at")

        if user.is_superuser or user.role == "ADMIN":
            pass  # Admin can see all
        elif user.role == "TEACHER":
            qs = qs.filter(institution_id=user.institution_id)
        else:
            qs = qs.none()

        status_param = self.request.query_params.get("status")
        if status_param:
            qs = qs.filter(status=status_param.upper())

        search = self.request.query_params.get("search")
        if search:
            qs = qs.filter(title__icontains=search)

        return qs

    def perform_create(self, serializer):
        user = self.request.user
        institution = serializer.validated_data.get("institution") or user.institution
        if not institution:
            from .models import Institution
            institution, _ = Institution.objects.get_or_create(
                name="Main Institution",
                defaults={
                    "timezone": "Asia/Kolkata",
                    "email": getattr(user, "email", "") or "admin@proctorlens.local",
                },
            )
            if not user.institution:
                user.institution = institution
                user.save(update_fields=["institution"])
        serializer.save(teacher=user, institution=institution)


@extend_schema(
    summary="Retrieve, update or delete an exam (Teacher & Admin)",
    description="Allows teachers to edit exam details. Protected against editing if attempts have begun.",
)
class ExamDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = ExamDetailSerializer
    permission_classes = [IsAdminOrTeacher]

    def get_queryset(self):
        user = self.request.user
        qs = Exam.objects.select_related("teacher", "institution").prefetch_related(
            "questions__options",
            "assignments__class_batch",
            "assignments__student",
        )
        if user.is_superuser or user.role == "ADMIN":
            return qs
        return qs.filter(institution_id=user.institution_id)

    def perform_update(self, serializer):
        exam = self.get_object()
        user = self.request.user
        if not user.is_superuser and user.role != "ADMIN" and exam.teacher_id != user.id:
            raise PermissionDenied("You can only modify exams you created.")
        serializer.save()

    def perform_destroy(self, instance):
        user = self.request.user
        if not user.is_superuser and user.role != "ADMIN" and instance.teacher_id != user.id:
            raise PermissionDenied("You can only delete exams you created.")
        if instance.has_started_attempts:
            raise ValidationError({"detail": "Cannot delete an exam that has existing student attempts."})
        instance.delete()


@extend_schema(
    summary="List or add questions to an exam (Teacher & Admin)",
    description="Add MCQ questions with 2-6 options and mark the single correct option.",
)
class ExamQuestionListCreateView(generics.ListCreateAPIView):
    serializer_class = QuestionSerializer
    permission_classes = [IsAdminOrTeacher]

    def get_exam(self):
        exam_id = self.kwargs.get("exam_id")
        exam = get_object_or_404(Exam, id=exam_id)
        user = self.request.user
        if not user.is_superuser and user.role != "ADMIN" and exam.institution_id != user.institution_id:
            raise PermissionDenied("You do not have access to this exam's questions.")
        return exam

    def get_queryset(self):
        exam = self.get_exam()
        return Question.objects.filter(exam=exam).prefetch_related("options").order_by("order", "id")

    def perform_create(self, serializer):
        exam = self.get_exam()
        user = self.request.user
        if not user.is_superuser and user.role != "ADMIN" and exam.teacher_id != user.id:
            raise PermissionDenied("You can only add questions to exams you created.")
        if exam.has_started_attempts:
            raise ValidationError({"detail": "Cannot add questions because students have already started taking this exam."})

        # Calculate next order if not supplied
        max_order = Question.objects.filter(exam=exam).count()
        order = serializer.validated_data.get("order") or (max_order + 1)
        serializer.save(exam=exam, order=order)


@extend_schema(
    summary="Retrieve, update or delete a specific question (Teacher & Admin)",
)
class QuestionDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Question.objects.select_related("exam").prefetch_related("options").all()
    serializer_class = QuestionSerializer
    permission_classes = [IsAdminOrTeacher]

    def perform_update(self, serializer):
        question = self.get_object()
        user = self.request.user
        if not user.is_superuser and user.role != "ADMIN" and question.exam.teacher_id != user.id:
            raise PermissionDenied("You can only edit questions in exams you created.")
        if question.exam.has_started_attempts:
            raise ValidationError({"detail": "Cannot modify this question because students have already begun taking the exam."})
        serializer.save()

    def perform_destroy(self, instance):
        user = self.request.user
        if not user.is_superuser and user.role != "ADMIN" and instance.exam.teacher_id != user.id:
            raise PermissionDenied("You can only delete questions from exams you created.")
        # Integrity guard: once any student has started the exam, its question set
        # is frozen so recorded answers and scores stay valid.
        if instance.exam.has_started_attempts:
            raise ValidationError(
                {"detail": "Cannot delete this question because students have already begun taking the exam."}
            )
        instance.delete()


@extend_schema(
    summary="Duplicate a question with its options (Teacher & Admin)",
    request=None,
    responses={201: QuestionSerializer},
)
class QuestionDuplicateView(APIView):
    permission_classes = [IsAdminOrTeacher]

    def post(self, request, pk):
        question = get_object_or_404(Question.objects.select_related("exam").prefetch_related("options"), id=pk)
        user = request.user
        if not user.is_superuser and user.role != "ADMIN" and question.exam.teacher_id != user.id:
            raise PermissionDenied("You can only duplicate questions in exams you created.")
        if question.exam.has_started_attempts:
            raise ValidationError({"detail": "Cannot duplicate questions on an exam with started attempts."})

        with transaction.atomic():
            new_order = Question.objects.filter(exam=question.exam).count() + 1
            new_question = Question.objects.create(
                exam=question.exam,
                text=f"{question.text} (Copy)",
                image=question.image,
                marks=question.marks,
                negative_marks=question.negative_marks,
                order=new_order,
            )
            for opt in question.options.all():
                Option.objects.create(
                    question=new_question,
                    text=opt.text,
                    is_correct=opt.is_correct,
                    order=opt.order,
                )

        serializer = QuestionSerializer(new_question)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


@extend_schema(
    summary="Reorder questions in an exam (Teacher & Admin)",
    request=QuestionReorderSerializer,
    responses={200: inline_serializer(name="ReorderResponse", fields={"detail": serializers.CharField()})},
)
class QuestionReorderView(APIView):
    permission_classes = [IsAdminOrTeacher]

    def post(self, request, exam_id):
        exam = get_object_or_404(Exam, id=exam_id)
        user = request.user
        if not user.is_superuser and user.role != "ADMIN" and exam.teacher_id != user.id:
            raise PermissionDenied("You can only reorder questions in exams you created.")
        if exam.has_started_attempts:
            raise ValidationError({"detail": "Cannot reorder questions because students have already begun taking this exam."})

        serializer = QuestionReorderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order_ids = serializer.validated_data["order_ids"]

        with transaction.atomic():
            for sequence, q_id in enumerate(order_ids, start=1):
                Question.objects.filter(id=q_id, exam=exam).update(order=sequence)

        return Response({"detail": "Questions reordered successfully."})


@extend_schema(
    summary="Publish an exam and assign to classes/students (Teacher & Admin)",
    request=ExamPublishSerializer,
    responses={200: ExamDetailSerializer},
)
class ExamPublishView(APIView):
    permission_classes = [IsAdminOrTeacher]

    def post(self, request, pk):
        exam = get_object_or_404(
            Exam.objects.select_related("teacher", "institution").prefetch_related("questions__options"),
            id=pk,
        )
        user = request.user
        if not user.is_superuser and user.role != "ADMIN" and exam.teacher_id != user.id:
            raise PermissionDenied("You can only publish exams you created.")

        # Validation rules for publishing
        questions = exam.questions.all()
        if not questions.exists():
            raise ValidationError({"detail": "Cannot publish an exam without questions. Please add at least one question."})

        for q in questions:
            opts = q.options.all()
            if opts.count() < 2 or opts.count() > 6:
                raise ValidationError({"detail": f"Question {q.order} must have between 2 and 6 options before publishing."})
            if not any(opt.is_correct for opt in opts):
                raise ValidationError({"detail": f"Question {q.order} does not have a marked correct option."})

        # Schedule and passing marks validation
        if not exam.starts_at or not exam.ends_at:
            raise ValidationError({"detail": "Exam must have both start and end window times configured before publishing."})
        if exam.ends_at <= exam.starts_at:
            raise ValidationError({"ends_at": "End window must be after start window."})
        window_minutes = (exam.ends_at - exam.starts_at).total_seconds() / 60
        if exam.duration_minutes > window_minutes:
            raise ValidationError({"duration_minutes": f"Duration ({exam.duration_minutes} mins) cannot exceed schedule window ({int(window_minutes)} mins)."})

        if exam.total_marks > 0 and exam.passing_marks > exam.total_marks:
            raise ValidationError({"passing_marks": f"Passing marks ({exam.passing_marks}) cannot exceed total marks ({exam.total_marks})."})

        serializer = ExamPublishSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        class_batch_ids = serializer.validated_data.get("class_batch_ids", [])
        student_ids = serializer.validated_data.get("student_ids", [])

        with transaction.atomic():
            exam.status = Exam.Status.PUBLISHED
            exam.save(update_fields=["status", "updated_at"])

            # Assign to classes
            for cb_id in class_batch_ids:
                ExamAssignment.objects.get_or_create(exam=exam, class_batch_id=cb_id)

            # Assign to students
            for s_id in student_ids:
                ExamAssignment.objects.get_or_create(exam=exam, student_id=s_id)

        detail_serializer = ExamDetailSerializer(exam)
        return Response(detail_serializer.data, status=status.HTTP_200_OK)


@extend_schema(
    summary="Unpublish an exam reverting to draft (Teacher & Admin)",
    request=None,
    responses={200: inline_serializer(name="UnpublishResponse", fields={"detail": serializers.CharField()})},
)
class ExamUnpublishView(APIView):
    permission_classes = [IsAdminOrTeacher]

    def post(self, request, pk):
        exam = get_object_or_404(Exam, id=pk)
        user = request.user
        if not user.is_superuser and user.role != "ADMIN" and exam.teacher_id != user.id:
            raise PermissionDenied("You can only unpublish exams you created.")

        if exam.has_started_attempts:
            raise ValidationError({"detail": "Cannot unpublish an exam that already has student attempts."})

        exam.status = Exam.Status.DRAFT
        exam.save(update_fields=["status", "updated_at"])
        return Response({"detail": "Exam unpublished and reverted to DRAFT."})


@extend_schema(
    summary="Manage exam assignments (classes & students)",
    responses={200: ExamAssignmentSerializer(many=True)},
)
class ExamAssignmentListView(generics.ListCreateAPIView):
    serializer_class = ExamAssignmentSerializer
    permission_classes = [IsAdminOrTeacher]

    def get_queryset(self):
        exam_id = self.kwargs.get("exam_id")
        return ExamAssignment.objects.filter(exam_id=exam_id).select_related("class_batch", "student")

    def perform_create(self, serializer):
        exam = get_object_or_404(Exam, id=self.kwargs.get("exam_id"))
        user = self.request.user
        if not user.is_superuser and user.role != "ADMIN" and exam.teacher_id != user.id:
            raise PermissionDenied("You can only assign exams you created.")
        serializer.save(exam=exam)


@extend_schema(
    summary="Delete an exam assignment",
)
class ExamAssignmentDetailView(generics.DestroyAPIView):
    queryset = ExamAssignment.objects.all()
    serializer_class = ExamAssignmentSerializer
    permission_classes = [IsAdminOrTeacher]


@extend_schema(
    summary="Teacher preview mode simulator",
    description="Simulates the student exam view without creating any Attempt or Answer records in the database.",
    responses={200: ExamPreviewSerializer},
)
class ExamPreviewView(APIView):
    permission_classes = [IsAdminOrTeacher]

    def get(self, request, pk):
        exam = get_object_or_404(
            Exam.objects.select_related("teacher", "institution").prefetch_related("questions__options"),
            id=pk,
        )
        user = request.user
        if not user.is_superuser and user.role != "ADMIN" and exam.institution_id != user.institution_id:
            raise PermissionDenied("You do not have permission to preview this exam.")

        serializer = ExamPreviewSerializer(exam)
        return Response(serializer.data, status=status.HTTP_200_OK)



# ==========================================
# Phase 3: Student Exam Flow
# ==========================================

def get_ordered_questions(attempt):
    """Get questions in the correct order for this attempt.
    Deterministic shuffle seeded by attempt.id if shuffle_questions is True.
    """
    questions = list(attempt.exam.questions.prefetch_related('options').order_by('order', 'id'))
    if attempt.exam.shuffle_questions:
        rng = random.Random(attempt.id)
        rng.shuffle(questions)
    return questions


def calculate_score(attempt):
    """Calculate score for a completed attempt and update each Answer record."""
    ordered_questions = get_ordered_questions(attempt)
    answers = {a.question_id: a for a in attempt.answers.select_related('selected_option').all()}

    total_score = Decimal('0.00')
    for question in ordered_questions:
        answer = answers.get(question.id)
        if answer and answer.selected_option:
            if answer.selected_option.is_correct:
                answer.is_correct = True
                answer.awarded_marks = question.marks
            else:
                answer.is_correct = False
                answer.awarded_marks = -question.negative_marks
            answer.save(update_fields=['is_correct', 'awarded_marks'])
            total_score += answer.awarded_marks

    return max(Decimal('0.00'), total_score)


def auto_submit_if_expired(attempt):
    """Auto-submit if the attempt has gone past its ends_at time.
    Returns True if auto-submitted, False otherwise.
    """
    if (attempt.status == Attempt.Status.IN_PROGRESS
            and attempt.ends_at
            and timezone.now() > attempt.ends_at):
        attempt.score = calculate_score(attempt)
        attempt.status = Attempt.Status.AUTO_SUBMITTED
        attempt.submitted_at = timezone.now()
        attempt.save(update_fields=['score', 'status', 'submitted_at'])
        return True
    return False


@extend_schema(
    summary="List exams assigned to the current student",
    description="Returns published exams assigned strictly to the student's class batch or user ID.",
    responses={200: StudentExamListSerializer(many=True)},
)
class StudentExamListView(APIView):
    permission_classes = [IsStudentRole]

    def get(self, request):
        user = request.user
        class_batch_id = None

        # Retrieve student's assigned class batch
        if hasattr(user, 'student_profile') and user.student_profile.class_batch_id:
            class_batch_id = user.student_profile.class_batch_id

        # Strict assignment filter: direct student assignment OR student's class batch assignment
        assignment_filter = Q(student=user)
        if class_batch_id:
            assignment_filter |= Q(class_batch_id=class_batch_id)

        # Get assigned exam IDs
        assigned_exam_ids = ExamAssignment.objects.filter(
            assignment_filter
        ).values_list('exam_id', flat=True).distinct()

        # If student has no batch and no direct assignments, return empty list
        if not assigned_exam_ids.exists():
            return Response([])

        exams = list(
            Exam.objects.filter(
                id__in=assigned_exam_ids,
                status=Exam.Status.PUBLISHED,
            ).select_related('teacher', 'institution').prefetch_related('questions')
        )

        for exam in exams:
            completed = Attempt.objects.filter(
                exam=exam, student=user,
                status__in=[Attempt.Status.SUBMITTED, Attempt.Status.AUTO_SUBMITTED]
            ).count()
            active = Attempt.objects.filter(
                exam=exam, student=user, status=Attempt.Status.IN_PROGRESS
            ).first()

            if active and auto_submit_if_expired(active):
                completed += 1
                active = None

            exam.attempts_used = completed
            exam.active_attempt_id = active.id if active else None

        serializer = StudentExamListSerializer(exams, many=True)
        return Response(serializer.data)


@extend_schema(
    summary="Start a new exam attempt or resume an existing one",
    description="Checks eligibility, schedule window, max attempts. Sets server-authoritative ends_at.",
    request=None,
    responses={201: AttemptStartSerializer, 200: AttemptStartSerializer},
)
class StudentExamStartView(APIView):
    permission_classes = [IsStudentRole]

    def post(self, request, exam_id):
        exam = get_object_or_404(
            Exam.objects.select_related('teacher', 'institution').prefetch_related('questions'),
            id=exam_id,
        )
        user = request.user
        now = timezone.now()

        # Must be published
        if exam.status != Exam.Status.PUBLISHED:
            raise ValidationError({"detail": "This exam is not currently published."})

        # Check assignment
        class_batch_id = None
        try:
            class_batch_id = user.student_profile.class_batch_id
        except Exception:
            pass
        assignment_q = Q(exam=exam, student=user)
        if class_batch_id:
            assignment_q |= Q(exam=exam, class_batch_id=class_batch_id)
        if not ExamAssignment.objects.filter(assignment_q).exists():
            raise ValidationError({"detail": "You are not assigned to this exam."})

        # Check schedule window
        if exam.starts_at and now < exam.starts_at:
            raise ValidationError({"detail": "This exam has not started yet."})
        if exam.ends_at and now > exam.ends_at:
            raise ValidationError({"detail": "This exam's schedule window has ended."})

        # Check for existing IN_PROGRESS attempt -> resume
        active = Attempt.objects.filter(
            exam=exam, student=user, status=Attempt.Status.IN_PROGRESS
        ).first()
        if active:
            if auto_submit_if_expired(active):
                return Response(
                    {"detail": "Your previous attempt has expired and was auto-submitted.",
                     "result": finalized_result_payload(active)},
                    status=status.HTTP_200_OK,
                )
            if active.current_question_order == 0:
                active.current_question_order = 1
                active.save(update_fields=['current_question_order'])
            return Response(AttemptStartSerializer(active).data, status=status.HTTP_200_OK)

        # Check max attempts
        completed_count = Attempt.objects.filter(
            exam=exam, student=user,
            status__in=[Attempt.Status.SUBMITTED, Attempt.Status.AUTO_SUBMITTED]
        ).count()
        if completed_count >= exam.max_attempts:
            raise ValidationError({"detail": f"Maximum attempts ({exam.max_attempts}) reached for this exam."})

        # Create new attempt
        attempt_number = completed_count + 1
        ends_at = now + timedelta(minutes=exam.duration_minutes)
        if exam.ends_at and ends_at > exam.ends_at:
            ends_at = exam.ends_at

        attempt = Attempt.objects.create(
            exam=exam,
            student=user,
            attempt_number=attempt_number,
            status=Attempt.Status.IN_PROGRESS,
            started_at=now,
            ends_at=ends_at,
            current_question_order=1,
        )

        return Response(AttemptStartSerializer(attempt).data, status=status.HTTP_201_CREATED)


@extend_schema(
    summary="Get the current question for a student's active attempt",
    description="One question at a time. Never includes is_correct. Resumes on refresh.",
    responses={200: dict},
)
class AttemptCurrentQuestionView(APIView):
    permission_classes = [IsStudentRole]

    def get(self, request, attempt_id):
        attempt = get_object_or_404(
            Attempt.objects.select_related('exam__institution', 'exam__teacher')
                           .prefetch_related('exam__questions__options'),
            id=attempt_id, student=request.user,
        )
        now = timezone.now()

        # Auto-submit if expired
        if auto_submit_if_expired(attempt):
            return Response({
                "auto_submitted": True,
                "detail": "Time expired. Exam auto-submitted.",
                "result": finalized_result_payload(attempt),
            })

        if attempt.status != Attempt.Status.IN_PROGRESS:
            return Response(
                {"detail": "This attempt has already been submitted.", "status": attempt.status,
                "score": attempt.score,
                    "passed": float(attempt.score) >= float(attempt.exam.passing_marks) if attempt.score is not None else None,
                    "show_answer_key": attempt.exam.show_answer_key,
                    "answer_key": build_answer_key(attempt) if attempt.exam.show_answer_key else [],},
                status=status.HTTP_400_BAD_REQUEST,
            )

        ordered_questions = get_ordered_questions(attempt)
        total_questions = len(ordered_questions)
        current_order = attempt.current_question_order
        if current_order < 1:
            current_order = 1
            attempt.current_question_order = 1
            attempt.save(update_fields=['current_question_order'])

        if current_order > total_questions:
            remaining = max(0, int((attempt.ends_at - now).total_seconds())) if attempt.ends_at else None
            return Response({
                "all_answered": True,
                "detail": "All questions answered. Please submit the exam.",
                "attempt_id": attempt.id,
                "total_questions": total_questions,
                "time_remaining_seconds": remaining,
            })

        question = ordered_questions[current_order - 1]

        # Previously saved answer (for page refresh)
        existing_answer = Answer.objects.filter(attempt=attempt, question=question).first()
        selected_option_id = existing_answer.selected_option_id if existing_answer else None

        # Options — NEVER include is_correct; possibly shuffled
        options = list(question.options.all().order_by('order', 'id'))
        if attempt.exam.shuffle_options:
            rng = random.Random(attempt.id * 1000 + question.id)
            rng.shuffle(options)

        remaining = max(0, int((attempt.ends_at - now).total_seconds())) if attempt.ends_at else None

        return Response({
            "attempt_id": attempt.id,
            "current_question_order": current_order,
            "total_questions": total_questions,
            "time_remaining_seconds": remaining,
            "is_last_question": current_order == total_questions,
            "selected_option_id": selected_option_id,
            "question": {
                "id": question.id,
                "text": question.text,
                "image": question.image.url if question.image else None,
                "marks": str(question.marks),
                "negative_marks": str(question.negative_marks),
                "order": question.order,
                "options": [{"id": o.id, "text": o.text, "order": idx + 1} for idx, o in enumerate(options)],
            },
        })


@extend_schema(
    summary="Submit answer for the current question and advance",
    description="Saves the selected option (or skips) and advances current_question_order. No going back.",
    request=AnswerSubmitSerializer,
    responses={200: dict},
)
class AttemptAnswerView(APIView):
    permission_classes = [IsStudentRole]

    def post(self, request, attempt_id):
        attempt = get_object_or_404(
            Attempt.objects.select_related('exam').prefetch_related('exam__questions__options'),
            id=attempt_id, student=request.user,
        )
        now = timezone.now()

        if auto_submit_if_expired(attempt):
            return Response({
                "auto_submitted": True,
                "detail": "Time expired. Exam auto-submitted.",
                "result": AttemptResultSerializer(attempt).data,
            })

        if attempt.status != Attempt.Status.IN_PROGRESS:
            raise ValidationError({"detail": "This attempt has already been submitted."})

        ordered_questions = get_ordered_questions(attempt)
        total_questions = len(ordered_questions)
        current_order = attempt.current_question_order
        if current_order < 1:
            current_order = 1

        if current_order > total_questions:
            raise ValidationError({"detail": "All questions have been answered. Please submit."})

        question = ordered_questions[current_order - 1]

        serializer = AnswerSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        option_id = serializer.validated_data.get('option_id')

        selected_option = None
        if option_id is not None:
            try:
                selected_option = question.options.get(id=option_id)
            except Option.DoesNotExist:
                raise ValidationError({"option_id": "This option does not belong to the current question."})

        with transaction.atomic():
            if selected_option:
                Answer.objects.update_or_create(
                    attempt=attempt,
                    question=question,
                    defaults={'selected_option': selected_option, 'answered_at': now},
                )
            attempt.current_question_order = current_order + 1
            attempt.save(update_fields=['current_question_order'])

        is_last = current_order >= total_questions
        remaining = max(0, int((attempt.ends_at - now).total_seconds())) if attempt.ends_at else None

        return Response({
            "detail": "Answer saved." if selected_option else "Question skipped.",
            "current_question_order": attempt.current_question_order,
            "total_questions": total_questions,
            "time_remaining_seconds": remaining,
            "all_answered": is_last,
        })


def build_answer_key(attempt):
    """Compile the answer key (questions, selected option, correct option, marks) for a completed attempt."""
    ordered_questions = get_ordered_questions(attempt)
    answers = {a.question_id: a for a in attempt.answers.select_related("selected_option").all()}

    key = []
    for q in ordered_questions:
        ans = answers.get(q.id)
        selected_opt = ans.selected_option if ans else None
        correct_opt = q.options.filter(is_correct=True).first()

        options_data = [
            {"id": o.id, "text": o.text, "order": o.order}
            for o in q.options.all().order_by("order", "id")
        ]

        key.append({
            "question_id": q.id,
            "question_text": q.text,
            "marks": str(q.marks),
            "negative_marks": str(q.negative_marks),
            "selected_option_id": selected_opt.id if selected_opt else None,
            "selected_option_text": selected_opt.text if selected_opt else "(Skipped)",
            "correct_option_id": correct_opt.id if correct_opt else None,
            "correct_option_text": correct_opt.text if correct_opt else None,
            "is_correct": ans.is_correct if ans else False,
            "awarded_marks": str(ans.awarded_marks) if ans and ans.awarded_marks is not None else "0.00",
            "options": options_data,
        })
    return key


def finalized_result_payload(attempt):
    """Build a finalized result payload that respects the teacher's visibility settings.

    Used by the auto-submit paths (expired attempt on start / current-question) so an
    expired attempt cannot leak the score or answer key when the teacher disabled
    `show_results_immediately` or `show_answer_key`.
    """
    data = AttemptResultSerializer(attempt).data
    if not attempt.exam.show_results_immediately:
        data["score"] = None
        data["passed"] = None
        data["detail"] = "Exam submitted. Results will be available later."
    else:
        data["detail"] = "Exam submitted successfully."

    if attempt.exam.show_answer_key:
        data["show_answer_key"] = True
        data["answer_key"] = build_answer_key(attempt)
    else:
        data["show_answer_key"] = False
        data["answer_key"] = []
    return data


@extend_schema(
    summary="Submit the exam and calculate the score",
    description="Calculates score, marks attempt as SUBMITTED/AUTO_SUBMITTED, returns conditional results and answer key.",
    request=None,
    responses={200: AttemptResultSerializer},
)
class AttemptSubmitView(APIView):
    permission_classes = [IsStudentRole]

    def post(self, request, attempt_id):
        attempt = get_object_or_404(
            Attempt.objects.select_related('exam')
                           .prefetch_related('exam__questions__options', 'answers__selected_option'),
            id=attempt_id, student=request.user,
        )

        if attempt.status != Attempt.Status.IN_PROGRESS:
            raise ValidationError({"detail": "This attempt has already been submitted."})

        now = timezone.now()
        is_auto = attempt.ends_at is not None and now > attempt.ends_at

        with transaction.atomic():
            attempt.score = calculate_score(attempt)
            attempt.status = Attempt.Status.AUTO_SUBMITTED if is_auto else Attempt.Status.SUBMITTED
            attempt.submitted_at = now
            attempt.save(update_fields=['score', 'status', 'submitted_at'])

        result_data = AttemptResultSerializer(attempt).data

        if not attempt.exam.show_results_immediately:
            result_data['score'] = None
            result_data['passed'] = None
            result_data['detail'] = "Exam submitted successfully. Results will be available later."
        else:
            result_data['detail'] = "Exam submitted successfully."

        # Include answer key if enabled by teacher
        if attempt.exam.show_answer_key:
            result_data['show_answer_key'] = True
            result_data['answer_key'] = build_answer_key(attempt)
        else:
            result_data['show_answer_key'] = False
            result_data['answer_key'] = []

        return Response(result_data)


@extend_schema(
    summary="Retrieve finalized results and answer key for an attempt",
    responses={200: dict},
)
class AttemptResultsView(APIView):
    permission_classes = [IsStudentRole]

    def get(self, request, attempt_id):
        attempt = get_object_or_404(
            Attempt.objects.select_related('exam')
                           .prefetch_related('exam__questions__options', 'answers__selected_option'),
            id=attempt_id, student=request.user,
        )

        if attempt.status == Attempt.Status.IN_PROGRESS:
            raise ValidationError({"detail": "Exam is still in progress."})

        result_data = AttemptResultSerializer(attempt).data
        if not attempt.exam.show_results_immediately:
            result_data['score'] = None
            result_data['passed'] = None

        if attempt.exam.show_answer_key:
            result_data['show_answer_key'] = True
            result_data['answer_key'] = build_answer_key(attempt)
        else:
            result_data['show_answer_key'] = False
            result_data['answer_key'] = []

        return Response(result_data)


# ==========================================
# Phase 4: Camera Recording & Proctor Events
# ==========================================

class RecordingChunkUploadView(APIView):
    """Receives 10-second WebM video chunks from browser MediaRecorder and saves them to disk."""
    permission_classes = [IsStudentRole]
    parser_classes = [parsers.MultiPartParser, parsers.FormParser]

    @extend_schema(
        summary="Upload a WebM video recording chunk",
        request=RecordingChunkUploadSerializer,
        responses={201: inline_serializer(
            name="ChunkUploadResponse",
            fields={"detail": serializers.CharField(), "chunk_id": serializers.IntegerField(), "sequence": serializers.IntegerField()},
        )},
    )
    def post(self, request, attempt_id):
        attempt = get_object_or_404(Attempt, id=attempt_id, student=request.user)

        chunk_file = request.FILES.get("chunk")
        if not chunk_file:
            raise ValidationError({"chunk": "No chunk file provided."})

        sequence = request.data.get("sequence")
        try:
            sequence = int(sequence)
        except (TypeError, ValueError):
            sequence = (RecordingChunk.objects.filter(recording__attempt=attempt).count()) + 1

        with transaction.atomic():
            recording, _ = Recording.objects.get_or_create(
                attempt=attempt,
                defaults={"content_type": chunk_file.content_type or "video/webm"},
            )

            # A browser refresh restarts the client-side sequence at 1. Never fail an
            # upload (or overwrite a chunk) because of a duplicate sequence — append it.
            if RecordingChunk.objects.filter(recording=recording, sequence=sequence).exists():
                max_seq = (
                    RecordingChunk.objects.filter(recording=recording)
                    .aggregate(Max("sequence"))["sequence__max"]
                    or 0
                )
                sequence = max_seq + 1

            chunk = RecordingChunk.objects.create(
                recording=recording,
                sequence=sequence,
                file=chunk_file,
                size_bytes=chunk_file.size,
            )

            recording.size_bytes += chunk_file.size
            recording.save(update_fields=["size_bytes", "updated_at"])

        return Response(
            {"detail": "Chunk saved successfully.", "chunk_id": chunk.id, "sequence": sequence},
            status=status.HTTP_201_CREATED,
        )


class ProctorEventLogView(APIView):
    """Logs proctoring violations (tab switch, window blur, fullscreen exit, right click, etc.).
    Automatically auto-submits exam if violation count reaches exam.violation_limit.
    """
    permission_classes = [IsStudentRole]

    @extend_schema(
        summary="Log a proctor event (tab switch, blur, fullscreen exit)",
        request=ProctorEventCreateSerializer,
        responses={201: inline_serializer(
            name="ProctorEventResponse",
            fields={
                "detail": serializers.CharField(),
                "event_id": serializers.IntegerField(),
                "event_type": serializers.CharField(),
                "violation_count": serializers.IntegerField(),
                "auto_submitted": serializers.BooleanField(),
            },
        )},
    )
    def post(self, request, attempt_id):
        attempt = get_object_or_404(Attempt.objects.select_related("exam"), id=attempt_id, student=request.user)

        serializer = ProctorEventCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        occurred_at = serializer.validated_data.get("occurred_at") or timezone.now()
        event_type = serializer.validated_data["event_type"]
        severity = serializer.validated_data.get("severity", ProctorEvent.Severity.WARNING)
        details = serializer.validated_data.get("details", {})

        event = ProctorEvent.objects.create(
            attempt=attempt,
            event_type=event_type,
            severity=severity,
            occurred_at=occurred_at,
            details=details,
        )

        # Count total warnings/critical events
        violation_count = attempt.proctor_events.filter(
            severity__in=[ProctorEvent.Severity.WARNING, ProctorEvent.Severity.CRITICAL]
        ).count()

        auto_submitted = False
        limit = attempt.exam.violation_limit
        if limit and violation_count >= limit and attempt.status == Attempt.Status.IN_PROGRESS:
            with transaction.atomic():
                attempt.score = calculate_score(attempt)
                attempt.status = Attempt.Status.AUTO_SUBMITTED
                attempt.submitted_at = timezone.now()
                attempt.save(update_fields=["score", "status", "submitted_at"])
            auto_submitted = True

        return Response(
            {
                "detail": "Proctor event logged.",
                "event_id": event.id,
                "event_type": event.event_type,
                "violation_count": violation_count,
                "violation_limit": limit,
                "auto_submitted": auto_submitted,
            },
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(
        summary="List proctor events for this attempt",
        responses={200: ProctorEventListSerializer(many=True)},
    )
    def get(self, request, attempt_id):
        attempt = get_object_or_404(Attempt, id=attempt_id)
        user = request.user
        if not user.is_superuser and user.role != "ADMIN" and attempt.student_id != user.id and attempt.exam.teacher_id != user.id:
            raise PermissionDenied("Access denied.")

        events = attempt.proctor_events.all().order_by("occurred_at", "id")
        return Response(ProctorEventListSerializer(events, many=True).data)


# ==========================================
# Phase 5: Results, Analytics & Teacher Review Views
# ==========================================

class ExamAnalyticsView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminOrTeacher]

    @extend_schema(
        summary="Exam Analytics & Statistics",
        description="Returns performance statistics, pass rates, and proctoring metrics for an exam.",
    )
    def get(self, request, exam_id):
        exam = get_object_or_404(Exam, id=exam_id)
        user = request.user
        if not user.is_superuser and user.role != "ADMIN" and exam.teacher_id != user.id:
            raise PermissionDenied("Access denied. You can only view analytics for your own exams.")

        attempts = exam.attempts.all()
        completed = attempts.filter(status__in=[Attempt.Status.SUBMITTED, Attempt.Status.AUTO_SUBMITTED])
        completed_count = completed.count()
        in_progress_count = attempts.filter(status=Attempt.Status.IN_PROGRESS).count()

        scores = [float(a.score) for a in completed if a.score is not None]
        avg_score = round(sum(scores) / len(scores), 2) if scores else 0.0
        highest_score = round(max(scores), 2) if scores else 0.0
        lowest_score = round(min(scores), 2) if scores else 0.0
        passing_marks = float(exam.passing_marks)
        pass_count = sum(1 for s in scores if s >= passing_marks)
        pass_percentage = round((pass_count / completed_count) * 100, 1) if completed_count > 0 else 0.0

        User = get_user_model()
        batch_ids = exam.assignments.filter(class_batch__isnull=False).values_list("class_batch_id", flat=True)
        direct_student_ids = exam.assignments.filter(student__isnull=False).values_list("student_id", flat=True)
        eligible_students = (
            User.objects.filter(
                Q(student_profile__class_batch_id__in=batch_ids) | Q(id__in=direct_student_ids)
            )
            .distinct()
            .count()
        )
        attempted_students_count = attempts.values("student_id").distinct().count()
        not_attempted_count = max(0, eligible_students - attempted_students_count)

        total_violations = ProctorEvent.objects.filter(attempt__exam=exam).count()
        flagged_suspicious = attempts.filter(reviewed_status=Attempt.ReviewStatus.SUSPICIOUS).count()
        reviewed_clear = attempts.filter(reviewed_status=Attempt.ReviewStatus.REVIEWED).count()
        pending_review = attempts.filter(reviewed_status=Attempt.ReviewStatus.PENDING).count()

        return Response(
            {
                "exam_id": exam.id,
                "exam_title": exam.title,
                "total_marks": float(exam.total_marks),
                "passing_marks": passing_marks,
                "total_assigned_students": eligible_students,
                "attempted_count": attempts.count(),
                "completed_count": completed_count,
                "in_progress_count": in_progress_count,
                "not_attempted_count": not_attempted_count,
                "average_score": avg_score,
                "highest_score": highest_score,
                "lowest_score": lowest_score,
                "pass_count": pass_count,
                "pass_percentage": pass_percentage,
                "total_violations": total_violations,
                "pending_review_count": pending_review,
                "reviewed_clear_count": reviewed_clear,
                "flagged_suspicious_count": flagged_suspicious,
            }
        )


class ExamAttemptsListView(generics.ListAPIView):
    serializer_class = TeacherAttemptListSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrTeacher]

    @extend_schema(
        summary="List student attempts for an exam",
        description="Filterable by status, reviewed_status, and search keyword.",
    )
    def get_queryset(self):
        exam_id = self.kwargs["exam_id"]
        exam = get_object_or_404(Exam, id=exam_id)
        user = self.request.user
        if not user.is_superuser and user.role != "ADMIN" and exam.teacher_id != user.id:
            raise PermissionDenied("Access denied. You can only view attempts for your own exams.")

        qs = (
            Attempt.objects.filter(exam_id=exam_id)
            .select_related("student", "student__student_profile", "student__student_profile__class_batch", "reviewed_by", "exam")
            .prefetch_related("proctor_events", "recording__chunks")
            .order_by("-submitted_at", "-started_at")
        )

        status_param = self.request.query_params.get("status")
        if status_param:
            qs = qs.filter(status=status_param.upper())

        reviewed_param = self.request.query_params.get("reviewed_status")
        if reviewed_param:
            qs = qs.filter(reviewed_status=reviewed_param.upper())

        search = self.request.query_params.get("search")
        if search:
            search = search.strip()
            qs = qs.filter(
                Q(student__username__icontains=search)
                | Q(student__first_name__icontains=search)
                | Q(student__last_name__icontains=search)
                | Q(student__student_profile__student_id__icontains=search)
            )

        return qs


class TeacherAttemptReviewView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminOrTeacher]

    def _get_attempt(self, attempt_id, user):
        attempt = get_object_or_404(
            Attempt.objects.select_related(
                "exam", "student", "student__student_profile", "student__student_profile__class_batch", "reviewed_by"
            ),
            id=attempt_id,
        )
        if not user.is_superuser and user.role != "ADMIN" and attempt.exam.teacher_id != user.id:
            raise PermissionDenied("Access denied.")
        return attempt

    @extend_schema(
        summary="Detailed attempt review with proctoring timeline and answers",
    )
    def get(self, request, attempt_id):
        attempt = self._get_attempt(attempt_id, request.user)
        attempt_data = TeacherAttemptListSerializer(attempt, context={"request": request}).data
        answer_key = build_answer_key(attempt)
        proctor_events = ProctorEventListSerializer(
            attempt.proctor_events.all().order_by("occurred_at", "id"), many=True
        ).data

        rec = getattr(attempt, "recording", None)
        chunks = []
        if rec:
            chunks = RecordingChunkDetailSerializer(
                rec.chunks.all().order_by("sequence"), many=True, context={"request": request}
            ).data

        return Response(
            {
                "attempt": attempt_data,
                "answer_key": answer_key,
                "proctor_events": proctor_events,
                "recording": {
                    "id": rec.id if rec else None,
                    "content_type": rec.content_type if rec else "video/webm",
                    "chunks": chunks,
                },
            }
        )

    @extend_schema(
        summary="Update attempt review status (REVIEWED / SUSPICIOUS / PENDING)",
        request=AttemptReviewStatusUpdateSerializer,
    )
    def patch(self, request, attempt_id):
        attempt = self._get_attempt(attempt_id, request.user)
        serializer = AttemptReviewStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_status = serializer.validated_data["reviewed_status"]
        attempt.reviewed_status = new_status
        attempt.reviewed_by = request.user
        attempt.save(update_fields=["reviewed_status", "reviewed_by"])

        return Response(
            {
                "detail": f"Attempt marked as {new_status}.",
                "attempt_id": attempt.id,
                "reviewed_status": attempt.reviewed_status,
                "reviewed_by": request.user.get_full_name() or request.user.username,
            }
        )


class ExamExportCSVView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsAdminOrTeacher]

    @extend_schema(
        summary="Export exam results as CSV",
        description="Generates a downloadable CSV containing full student attempt data.",
    )
    def get(self, request, exam_id):
        exam = get_object_or_404(Exam, id=exam_id)
        user = request.user
        if not user.is_superuser and user.role != "ADMIN" and exam.teacher_id != user.id:
            raise PermissionDenied("Access denied.")

        attempts = (
            Attempt.objects.filter(exam_id=exam_id)
            .select_related("student", "student__student_profile", "student__student_profile__class_batch", "reviewed_by")
            .prefetch_related("proctor_events")
            .order_by("student__student_profile__student_id", "student__username", "attempt_number")
        )

        response = HttpResponse(content_type="text/csv; charset=utf-8")
        filename = f"proctorlens_exam_{exam.id}_results.csv"
        response["Content-Disposition"] = f'attachment; filename="{filename}"'

        # UTF-8 BOM for Microsoft Excel compatibility
        response.write("\ufeff")

        writer = csv.writer(response)
        writer.writerow(
            [
                "Roll Number",
                "Student Name",
                "Username",
                "Email",
                "Class/Batch",
                "Attempt #",
                "Status",
                "Score",
                "Max Marks",
                "Passing Marks",
                "Result",
                "Violations Count",
                "Review Status",
                "Reviewed By",
                "Started At (UTC)",
                "Submitted At (UTC)",
            ]
        )

        total_marks = float(exam.total_marks)
        passing_marks = float(exam.passing_marks)

        for att in attempts:
            profile = getattr(att.student, "student_profile", None)
            roll = profile.student_id if profile else ""
            batch = profile.class_batch.name if profile and profile.class_batch else ""
            score_val = float(att.score) if att.score is not None else ""
            result_str = ""
            if att.score is not None:
                result_str = "PASSED" if float(att.score) >= passing_marks else "FAILED"

            violations = att.proctor_events.count()
            reviewed_by_name = att.reviewed_by.get_full_name() if att.reviewed_by else ""

            writer.writerow(
                [
                    roll,
                    att.student.get_full_name() or att.student.username,
                    att.student.username,
                    att.student.email,
                    batch,
                    att.attempt_number,
                    att.status,
                    score_val,
                    total_marks,
                    passing_marks,
                    result_str,
                    violations,
                    att.reviewed_status,
                    reviewed_by_name,
                    att.started_at.strftime("%Y-%m-%d %H:%M:%S") if att.started_at else "",
                    att.submitted_at.strftime("%Y-%m-%d %H:%M:%S") if att.submitted_at else "",
                ]
            )

        return response


class TeacherRecordingsListView(generics.ListAPIView):
    """Lists student attempts with uploaded webcam recordings for teachers & admins."""
    serializer_class = TeacherAttemptListSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrTeacher]

    def get_queryset(self):
        user = self.request.user
        qs = (
            Attempt.objects.filter(recording__isnull=False, recording__chunks__isnull=False)
            .select_related("student", "student__student_profile", "student__student_profile__class_batch", "reviewed_by", "exam")
            .prefetch_related("proctor_events", "recording__chunks")
            .distinct()
            .order_by("-submitted_at", "-started_at")
        )
        if not user.is_superuser and user.role != "ADMIN":
            qs = qs.filter(exam__teacher_id=user.id)

        exam_id = self.request.query_params.get("exam_id")
        if exam_id:
            qs = qs.filter(exam_id=exam_id)

        review_status = self.request.query_params.get("reviewed_status")
        if review_status:
            qs = qs.filter(reviewed_status=review_status.upper())

        return qs


