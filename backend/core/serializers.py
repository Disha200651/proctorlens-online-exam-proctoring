from datetime import timedelta
from django.db import transaction
from django.utils import timezone
from rest_framework import serializers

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


def get_default_schedule():
    now = timezone.now()
    # Next full hour
    start = (now + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    return start, end


class InstitutionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Institution
        fields = ("id", "name", "timezone", "email", "is_active", "created_at")
        read_only_fields = ("id", "created_at")


class ClassBatchSerializer(serializers.ModelSerializer):
    class Meta:
        model = ClassBatch
        fields = ("id", "institution", "name", "academic_year", "description", "is_active", "created_at")
        read_only_fields = ("id", "created_at")


class OptionSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False)

    class Meta:
        model = Option
        fields = ("id", "text", "is_correct", "order")


class QuestionSerializer(serializers.ModelSerializer):
    options = OptionSerializer(many=True, required=False)
    exam = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = Question
        fields = (
            "id",
            "exam",
            "text",
            "image",
            "marks",
            "negative_marks",
            "order",
            "options",
            "created_at",
        )
        read_only_fields = ("id", "exam", "created_at")

    def validate(self, attrs):
        options = attrs.get("options")
        if options is not None:
            if len(options) < 2 or len(options) > 6:
                raise serializers.ValidationError({"options": "A question must have between 2 and 6 options."})
            correct_count = sum(1 for opt in options if opt.get("is_correct") is True)
            if correct_count != 1:
                raise serializers.ValidationError({"options": "Exactly one option must be marked as correct."})

        # Lock check: if attempts exist, block modifications
        exam = getattr(self.instance, "exam", None)
        if exam and exam.has_started_attempts:
            raise serializers.ValidationError(
                {"detail": "Cannot add or modify questions because students have already begun this exam."}
            )
        return attrs

    def create(self, validated_data):
        options_data = validated_data.pop("options", [])
        with transaction.atomic():
            question = Question.objects.create(**validated_data)
            for idx, opt_data in enumerate(options_data, start=1):
                order = opt_data.get("order") or idx
                Option.objects.create(
                    question=question,
                    text=opt_data["text"],
                    is_correct=opt_data.get("is_correct", False),
                    order=order,
                )
        return question

    def update(self, instance, validated_data):
        options_data = validated_data.pop("options", None)
        with transaction.atomic():
            for attr, val in validated_data.items():
                setattr(instance, attr, val)
            instance.save()

            if options_data is not None:
                existing_option_ids = set(instance.options.values_list("id", flat=True))
                retained_option_ids = set()

                for idx, opt_data in enumerate(options_data, start=1):
                    opt_id = opt_data.get("id")
                    order = opt_data.get("order") or idx
                    if opt_id and opt_id in existing_option_ids:
                        opt = Option.objects.get(id=opt_id, question=instance)
                        opt.text = opt_data["text"]
                        opt.is_correct = opt_data.get("is_correct", False)
                        opt.order = order
                        opt.save()
                        retained_option_ids.add(opt.id)
                    else:
                        new_opt = Option.objects.create(
                            question=instance,
                            text=opt_data["text"],
                            is_correct=opt_data.get("is_correct", False),
                            order=order,
                        )
                        retained_option_ids.add(new_opt.id)

                to_delete = existing_option_ids - retained_option_ids
                if to_delete:
                    Option.objects.filter(id__in=to_delete).delete()

        return instance


class QuestionReorderSerializer(serializers.Serializer):
    order_ids = serializers.ListField(
        child=serializers.IntegerField(),
        allow_empty=False,
        help_text="Ordered list of question IDs in their new sequence",
    )


class ExamAssignmentSerializer(serializers.ModelSerializer):
    class_batch_name = serializers.CharField(source="class_batch.name", read_only=True)
    student_username = serializers.CharField(source="student.username", read_only=True)

    class Meta:
        model = ExamAssignment
        fields = (
            "id",
            "exam",
            "class_batch",
            "class_batch_name",
            "student",
            "student_username",
            "created_at",
        )
        read_only_fields = ("id", "created_at")


class ExamListSerializer(serializers.ModelSerializer):
    teacher_name = serializers.CharField(source="teacher.get_full_name", read_only=True)
    teacher_username = serializers.CharField(source="teacher.username", read_only=True)
    institution_name = serializers.CharField(source="institution.name", read_only=True)
    question_count = serializers.IntegerField(read_only=True)
    total_marks = serializers.DecimalField(max_digits=8, decimal_places=2, read_only=True)
    computed_status = serializers.CharField(read_only=True)

    class Meta:
        model = Exam
        fields = (
            "id",
            "title",
            "description",
            "status",
            "computed_status",
            "duration_minutes",
            "starts_at",
            "ends_at",
            "passing_marks",
            "camera_mandatory",
            "question_count",
            "total_marks",
            "teacher",
            "teacher_name",
            "teacher_username",
            "institution",
            "institution_name",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "teacher", "created_at", "updated_at")


class ExamDetailSerializer(serializers.ModelSerializer):
    institution = serializers.PrimaryKeyRelatedField(
        queryset=Institution.objects.all(),
        required=False,
    )
    starts_at = serializers.DateTimeField(required=False)
    ends_at = serializers.DateTimeField(required=False)
    max_attempts = serializers.IntegerField(min_value=1, default=1)
    violation_limit = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    duration_minutes = serializers.IntegerField(min_value=1, max_value=600, default=30)
    passing_marks = serializers.DecimalField(max_digits=7, decimal_places=2, min_value=0, default=0)

    teacher_name = serializers.CharField(source="teacher.get_full_name", read_only=True)
    teacher_username = serializers.CharField(source="teacher.username", read_only=True)
    institution_name = serializers.CharField(source="institution.name", read_only=True)
    questions = QuestionSerializer(many=True, read_only=True)
    assignments = ExamAssignmentSerializer(many=True, read_only=True)
    question_count = serializers.IntegerField(read_only=True)
    total_marks = serializers.DecimalField(max_digits=8, decimal_places=2, read_only=True)
    computed_status = serializers.CharField(read_only=True)
    has_started_attempts = serializers.BooleanField(read_only=True)

    class Meta:
        model = Exam
        fields = (
            "id",
            "title",
            "description",
            "instructions",
            "status",
            "computed_status",
            "duration_minutes",
            "starts_at",
            "ends_at",
            "shuffle_questions",
            "shuffle_options",
            "passing_marks",
            "show_results_immediately",
            "show_answer_key",
            "max_attempts",
            "camera_mandatory",
            "violation_limit",
            "recording_retention_days",
            "teacher",
            "teacher_name",
            "teacher_username",
            "institution",
            "institution_name",
            "question_count",
            "total_marks",
            "has_started_attempts",
            "questions",
            "assignments",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "teacher", "has_started_attempts", "created_at", "updated_at")

    def validate(self, attrs):
        # Determine effective starts_at, ends_at, duration_minutes, passing_marks
        starts_at = attrs.get("starts_at")
        ends_at = attrs.get("ends_at")
        duration = attrs.get("duration_minutes")

        # In creation, if omitted, apply defaults (next full hour and +1 day)
        if self.instance is None:
            def_start, def_end = get_default_schedule()
            if starts_at is None:
                starts_at = def_start
                attrs["starts_at"] = starts_at
            if ends_at is None:
                ends_at = def_end
                attrs["ends_at"] = ends_at
            if duration is None:
                duration = 30
                attrs["duration_minutes"] = duration
        else:
            if starts_at is None:
                starts_at = self.instance.starts_at
            if ends_at is None:
                ends_at = self.instance.ends_at
            if duration is None:
                duration = self.instance.duration_minutes

        # Validation: start & end must both be set
        if not starts_at:
            raise serializers.ValidationError({"starts_at": "Start window date and time is required."})
        if not ends_at:
            raise serializers.ValidationError({"ends_at": "End window date and time is required."})

        # Validation: end must be strictly after start
        if ends_at <= starts_at:
            raise serializers.ValidationError({"ends_at": "End window time must be after start window time."})

        # Validation: duration must not exceed window length
        window_minutes = (ends_at - starts_at).total_seconds() / 60
        if duration > window_minutes:
            raise serializers.ValidationError({
                "duration_minutes": f"Duration ({duration} mins) cannot exceed the schedule window length ({int(window_minutes)} mins)."
            })

        # Validation: passing marks must not exceed total marks if exam already has questions
        passing_marks = attrs.get("passing_marks")
        if passing_marks is not None and self.instance:
            total_marks = self.instance.total_marks
            if total_marks > 0 and passing_marks > total_marks:
                raise serializers.ValidationError({
                    "passing_marks": f"Passing marks ({passing_marks}) cannot exceed total exam marks ({total_marks})."
                })

        # Validation: max_attempts >= 1
        max_attempts = attrs.get("max_attempts")
        if max_attempts is not None and max_attempts < 1:
            raise serializers.ValidationError({"max_attempts": "Max attempts must be at least 1."})

        # Validation: violation_limit >= 1
        violation_limit = attrs.get("violation_limit")
        if violation_limit is not None and violation_limit < 1:
            raise serializers.ValidationError({"violation_limit": "Violation limit must be at least 1."})

        # Lock check if attempts already exist
        if self.instance and self.instance.has_started_attempts:
            restricted_fields = ["duration_minutes", "starts_at", "ends_at", "shuffle_questions", "shuffle_options"]
            changed = [f for f in restricted_fields if f in attrs and attrs[f] != getattr(self.instance, f)]
            if changed:
                raise serializers.ValidationError({
                    "detail": f"Cannot modify exam settings ({', '.join(changed)}) after students have started attempts."
                })

        return attrs


class ExamPublishSerializer(serializers.Serializer):
    class_batch_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        default=list,
        help_text="List of class/batch IDs to assign",
    )
    student_ids = serializers.ListField(
        child=serializers.IntegerField(),
        required=False,
        default=list,
        help_text="List of student user IDs to assign",
    )


class ExamPreviewOptionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Option
        # SECURITY REQUIREMENT: Never return is_correct in preview or student endpoints
        fields = ("id", "text", "order")


class ExamPreviewQuestionSerializer(serializers.ModelSerializer):
    options = ExamPreviewOptionSerializer(many=True, read_only=True)

    class Meta:
        model = Question
        fields = ("id", "text", "image", "marks", "negative_marks", "order", "options")


class ExamPreviewSerializer(serializers.ModelSerializer):
    questions = ExamPreviewQuestionSerializer(many=True, read_only=True)
    teacher_name = serializers.CharField(source="teacher.get_full_name", read_only=True)
    institution_name = serializers.CharField(source="institution.name", read_only=True)
    question_count = serializers.IntegerField(read_only=True)
    total_marks = serializers.DecimalField(max_digits=8, decimal_places=2, read_only=True)

    class Meta:
        model = Exam
        fields = (
            "id",
            "title",
            "description",
            "instructions",
            "duration_minutes",
            "starts_at",
            "ends_at",
            "camera_mandatory",
            "question_count",
            "total_marks",
            "teacher_name",
            "institution_name",
            "questions",
        )


# ==========================================
# Phase 3: Student Exam Flow Serializers
# ==========================================

class StudentExamListSerializer(serializers.ModelSerializer):
    """Exam card shown to a student — no questions, no correct answers."""
    teacher_name = serializers.CharField(source="teacher.get_full_name", read_only=True)
    institution_name = serializers.CharField(source="institution.name", read_only=True)
    question_count = serializers.IntegerField(read_only=True)
    total_marks = serializers.DecimalField(max_digits=8, decimal_places=2, read_only=True)
    computed_status = serializers.CharField(read_only=True)
    # Student's own attempt status for this exam (injected by view)
    attempts_used = serializers.IntegerField(read_only=True, default=0)
    active_attempt_id = serializers.IntegerField(read_only=True, allow_null=True, default=None)

    class Meta:
        model = Exam
        fields = (
            "id",
            "title",
            "description",
            "instructions",
            "computed_status",
            "status",
            "duration_minutes",
            "starts_at",
            "ends_at",
            "passing_marks",
            "camera_mandatory",
            "max_attempts",
            "show_results_immediately",
            "question_count",
            "total_marks",
            "teacher_name",
            "institution_name",
            "attempts_used",
            "active_attempt_id",
        )


class AttemptStartSerializer(serializers.ModelSerializer):
    """Returned to the student after starting or resuming an attempt."""
    time_remaining_seconds = serializers.SerializerMethodField()
    total_questions = serializers.SerializerMethodField()

    class Meta:
        model = Attempt
        fields = (
            "id",
            "exam",
            "attempt_number",
            "status",
            "started_at",
            "ends_at",
            "current_question_order",
            "time_remaining_seconds",
            "total_questions",
        )

    def get_time_remaining_seconds(self, obj):
        if obj.ends_at:
            remaining = (obj.ends_at - timezone.now()).total_seconds()
            return max(0, int(remaining))
        return None

    def get_total_questions(self, obj):
        return obj.exam.questions.count()


class StudentOptionSerializer(serializers.ModelSerializer):
    """Options for student — NEVER include is_correct."""
    class Meta:
        model = Option
        fields = ("id", "text", "order")  # is_correct intentionally excluded


class StudentQuestionSerializer(serializers.ModelSerializer):
    """Single question delivered to a student — no is_correct anywhere."""
    options = StudentOptionSerializer(many=True, read_only=True)

    class Meta:
        model = Question
        fields = ("id", "text", "image", "marks", "negative_marks", "order", "options")


class CurrentQuestionSerializer(serializers.Serializer):
    """Wrapper for the current question response sent to student."""
    attempt_id = serializers.IntegerField()
    current_question_order = serializers.IntegerField()
    total_questions = serializers.IntegerField()
    time_remaining_seconds = serializers.IntegerField()
    is_last_question = serializers.BooleanField()
    question = StudentQuestionSerializer()
    # Previously selected option id (so student sees their saved answer on refresh)
    selected_option_id = serializers.IntegerField(allow_null=True)


class AnswerSubmitSerializer(serializers.Serializer):
    """Sent by student when clicking Next / Skip."""
    option_id = serializers.IntegerField(
        required=False,
        allow_null=True,
        help_text="Selected option ID. Null means skip (no answer saved for this question).",
    )


class AttemptResultSerializer(serializers.ModelSerializer):
    """Final result returned on submission."""
    exam_title = serializers.CharField(source="exam.title", read_only=True)
    total_marks = serializers.DecimalField(
        source="exam.total_marks", max_digits=8, decimal_places=2, read_only=True
    )
    passing_marks = serializers.DecimalField(
        source="exam.passing_marks", max_digits=8, decimal_places=2, read_only=True
    )
    passed = serializers.SerializerMethodField()

    class Meta:
        model = Attempt
        fields = (
            "id",
            "exam",
            "exam_title",
            "attempt_number",
            "status",
            "started_at",
            "submitted_at",
            "score",
            "total_marks",
            "passing_marks",
            "passed",
        )

    def get_passed(self, obj):
        if obj.score is None:
            return None
        return float(obj.score) >= float(obj.exam.passing_marks)


class AnswerKeyItemSerializer(serializers.Serializer):
    """Answer key details for a question shown after submission (if allowed)."""
    question_id = serializers.IntegerField()
    question_text = serializers.CharField()
    marks = serializers.DecimalField(max_digits=7, decimal_places=2)
    negative_marks = serializers.DecimalField(max_digits=7, decimal_places=2)
    selected_option_id = serializers.IntegerField(allow_null=True)
    selected_option_text = serializers.CharField(allow_null=True)
    correct_option_id = serializers.IntegerField(allow_null=True)
    correct_option_text = serializers.CharField(allow_null=True)
    is_correct = serializers.BooleanField(allow_null=True)
    awarded_marks = serializers.DecimalField(max_digits=7, decimal_places=2, allow_null=True)
    options = StudentOptionSerializer(many=True)


# ==========================================
# Phase 4: Camera Recording & Proctor Events
# ==========================================

class RecordingChunkUploadSerializer(serializers.Serializer):
    sequence = serializers.IntegerField(min_value=1)
    chunk = serializers.FileField(help_text="WebM video chunk from MediaRecorder API")


class ProctorEventCreateSerializer(serializers.Serializer):
    event_type = serializers.CharField(max_length=60)
    severity = serializers.ChoiceField(
        choices=ProctorEvent.Severity.choices,
        default=ProctorEvent.Severity.WARNING,
    )
    occurred_at = serializers.DateTimeField(required=False)
    details = serializers.JSONField(required=False, default=dict)


class ProctorEventListSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProctorEvent
        fields = ("id", "attempt", "event_type", "severity", "occurred_at", "details", "created_at")
        read_only_fields = ("id", "created_at")


# ==========================================
# Phase 5: Results, Analytics & Teacher Review
# ==========================================

class RecordingChunkDetailSerializer(serializers.ModelSerializer):
    file_url = serializers.SerializerMethodField()

    class Meta:
        model = RecordingChunk
        fields = ("id", "sequence", "file_url", "size_bytes", "uploaded_at")

    def get_file_url(self, obj):
        if obj.file:
            request = self.context.get("request")
            if request:
                return request.build_absolute_uri(obj.file.url)
            return obj.file.url
        return None


class TeacherAttemptListSerializer(serializers.ModelSerializer):
    student_id = serializers.IntegerField(source="student.id", read_only=True)
    student_username = serializers.CharField(source="student.username", read_only=True)
    student_name = serializers.CharField(source="student.get_full_name", read_only=True)
    student_email = serializers.EmailField(source="student.email", read_only=True)
    roll_number = serializers.SerializerMethodField()
    class_batch_name = serializers.SerializerMethodField()
    max_marks = serializers.DecimalField(source="exam.total_marks", max_digits=8, decimal_places=2, read_only=True)
    passing_marks = serializers.DecimalField(source="exam.passing_marks", max_digits=8, decimal_places=2, read_only=True)
    passed = serializers.SerializerMethodField()
    violation_count = serializers.SerializerMethodField()
    reviewed_by_name = serializers.CharField(source="reviewed_by.get_full_name", read_only=True, allow_null=True)
    has_recording = serializers.SerializerMethodField()
    chunk_count = serializers.SerializerMethodField()

    class Meta:
        model = Attempt
        fields = (
            "id",
            "exam_id",
            "student_id",
            "student_username",
            "student_name",
            "student_email",
            "roll_number",
            "class_batch_name",
            "attempt_number",
            "status",
            "started_at",
            "submitted_at",
            "score",
            "max_marks",
            "passing_marks",
            "passed",
            "violation_count",
            "reviewed_status",
            "reviewed_by_name",
            "has_recording",
            "chunk_count",
        )

    def get_roll_number(self, obj):
        profile = getattr(obj.student, "student_profile", None)
        return profile.student_id if profile else None

    def get_class_batch_name(self, obj):
        profile = getattr(obj.student, "student_profile", None)
        if profile and profile.class_batch:
            return profile.class_batch.name
        return None

    def get_passed(self, obj):
        if obj.score is None:
            return None
        return float(obj.score) >= float(obj.exam.passing_marks)

    def get_violation_count(self, obj):
        return obj.proctor_events.count()

    def get_has_recording(self, obj):
        rec = getattr(obj, "recording", None)
        return bool(rec and rec.chunks.exists())

    def get_chunk_count(self, obj):
        rec = getattr(obj, "recording", None)
        return rec.chunks.count() if rec else 0


class AttemptReviewStatusUpdateSerializer(serializers.Serializer):
    reviewed_status = serializers.ChoiceField(choices=Attempt.ReviewStatus.choices)

