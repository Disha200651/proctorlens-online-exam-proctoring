from django.conf import settings
from django.db import models
from django.utils import timezone
from django.core.validators import MinValueValidator, MaxValueValidator


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Institution(TimeStampedModel):
    name = models.CharField(max_length=200, unique=True)
    timezone = models.CharField(max_length=64, default="Asia/Kolkata")
    email = models.EmailField(blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name


class ClassBatch(TimeStampedModel):
    institution = models.ForeignKey(Institution, on_delete=models.CASCADE, related_name="classes")
    name = models.CharField(max_length=120)
    academic_year = models.CharField(max_length=20, blank=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["institution", "name", "academic_year"],
                name="uniq_class_per_institution_year",
            )
        ]
        indexes = [
            models.Index(fields=["institution", "is_active"]),
        ]

    def __str__(self):
        return f"{self.name} ({self.academic_year})" if self.academic_year else self.name


class Exam(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PUBLISHED = "PUBLISHED", "Published"
        ARCHIVED = "ARCHIVED", "Archived"

    institution = models.ForeignKey(Institution, on_delete=models.PROTECT, related_name="exams")
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_exams")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    instructions = models.TextField(blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT, db_index=True)
    duration_minutes = models.PositiveSmallIntegerField(
        default=30,
        validators=[MinValueValidator(1), MaxValueValidator(600)],
    )
    starts_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    shuffle_questions = models.BooleanField(default=False)
    shuffle_options = models.BooleanField(default=False)
    passing_marks = models.DecimalField(max_digits=7, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    show_results_immediately = models.BooleanField(default=False)
    show_answer_key = models.BooleanField(default=False)
    max_attempts = models.PositiveSmallIntegerField(
        default=1,
        validators=[MinValueValidator(1), MaxValueValidator(20)],
    )
    camera_mandatory = models.BooleanField(default=True)
    violation_limit = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
        help_text="Max violations before exam auto-submits. Blank = unlimited.",
    )
    recording_retention_days = models.PositiveSmallIntegerField(
        default=30,
        validators=[MinValueValidator(1), MaxValueValidator(3650)],
    )

    class Meta:
        indexes = [
            models.Index(fields=["institution", "status"]),
            models.Index(fields=["teacher", "status"]),
            models.Index(fields=["starts_at", "ends_at"]),
        ]

    @property
    def has_started_attempts(self):
        return self.attempts.exists()

    @property
    def total_marks(self):
        return sum(q.marks for q in self.questions.all())

    @property
    def question_count(self):
        return self.questions.count()

    @property
    def computed_status(self):
        if self.status != self.Status.PUBLISHED:
            return self.status
        now = timezone.now()
        if self.starts_at and now < self.starts_at:
            return "SCHEDULED"
        if self.ends_at and now > self.ends_at:
            return "COMPLETED"
        return "LIVE"

    def __str__(self):
        return self.title


class Question(TimeStampedModel):
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="questions")
    text = models.TextField()
    image = models.ImageField(upload_to="question_images/%Y/%m/", null=True, blank=True)
    marks = models.DecimalField(max_digits=7, decimal_places=2, default=1, validators=[MinValueValidator(0)])
    negative_marks = models.DecimalField(max_digits=7, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        indexes = [
            models.Index(fields=["exam", "order"]),
        ]

    def __str__(self):
        return f"Q{self.order}: {self.text[:60]}"


class Option(TimeStampedModel):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="options")
    text = models.CharField(max_length=1000)
    is_correct = models.BooleanField(default=False)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        constraints = [
            models.UniqueConstraint(fields=["question", "order"], name="uniq_option_order_per_question"),
        ]

    def __str__(self):
        return f"Option {self.order} for question {self.question_id}"


class ExamAssignment(TimeStampedModel):
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="assignments")
    class_batch = models.ForeignKey(
        ClassBatch,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="exam_assignments",
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="exam_assignments",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["exam", "class_batch"],
                condition=models.Q(class_batch__isnull=False),
                name="uniq_exam_class_assignment",
            ),
            models.UniqueConstraint(
                fields=["exam", "student"],
                condition=models.Q(student__isnull=False),
                name="uniq_exam_student_assignment",
            ),
        ]
        indexes = [
            models.Index(fields=["student", "exam"]),
        ]

    def __str__(self):
        return f"{self.exam} assignment"


class Attempt(TimeStampedModel):
    class Status(models.TextChoices):
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        SUBMITTED = "SUBMITTED", "Submitted"
        AUTO_SUBMITTED = "AUTO_SUBMITTED", "Auto-submitted"
        INVALIDATED = "INVALIDATED", "Invalidated"

    class ReviewStatus(models.TextChoices):
        PENDING = "PENDING", "Pending Review"
        REVIEWED = "REVIEWED", "Reviewed / Clear"
        SUSPICIOUS = "SUSPICIOUS", "Marked Suspicious"

    exam = models.ForeignKey(Exam, on_delete=models.PROTECT, related_name="attempts")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="exam_attempts")
    attempt_number = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.IN_PROGRESS, db_index=True)
    started_at = models.DateTimeField(null=True, blank=True)
    ends_at = models.DateTimeField(null=True, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    score = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    current_question_order = models.PositiveIntegerField(default=0)
    reviewed_status = models.CharField(
        max_length=20,
        choices=ReviewStatus.choices,
        default=ReviewStatus.PENDING,
    )
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_attempts",
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["exam", "student", "attempt_number"],
                name="uniq_attempt_number_per_student_exam",
            )
        ]
        indexes = [
            models.Index(fields=["student", "exam", "status"]),
            models.Index(fields=["exam", "status"]),
        ]

    def __str__(self):
        return f"{self.student} - {self.exam} - attempt {self.attempt_number}"


class Answer(TimeStampedModel):
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="answers")
    question = models.ForeignKey(Question, on_delete=models.PROTECT, related_name="answers")
    selected_option = models.ForeignKey(
        Option,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="selected_answers",
    )
    answered_at = models.DateTimeField(null=True, blank=True)
    is_correct = models.BooleanField(null=True, blank=True)
    awarded_marks = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["attempt", "question"], name="uniq_answer_per_attempt_question"),
        ]
        indexes = [
            models.Index(fields=["attempt", "question"]),
        ]

    def __str__(self):
        return f"Attempt {self.attempt_id} - Q{self.question_id}"


class Recording(TimeStampedModel):
    attempt = models.OneToOneField(Attempt, on_delete=models.CASCADE, related_name="recording")
    file = models.FileField(upload_to="recordings/%Y/%m/", blank=True)
    content_type = models.CharField(max_length=100, default="video/webm")
    size_bytes = models.PositiveBigIntegerField(default=0)
    completed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Recording for Attempt {self.attempt_id}"


class RecordingChunk(TimeStampedModel):
    recording = models.ForeignKey(Recording, on_delete=models.CASCADE, related_name="chunks")
    sequence = models.PositiveIntegerField()
    file = models.FileField(upload_to="recording_chunks/%Y/%m/")
    size_bytes = models.PositiveBigIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["recording", "sequence"], name="uniq_recording_chunk_sequence"),
        ]
        ordering = ["sequence"]

    def __str__(self):
        return f"Chunk {self.sequence} for Recording {self.recording_id}"


class ProctorEvent(TimeStampedModel):
    class Severity(models.TextChoices):
        INFO = "INFO", "Info"
        WARNING = "WARNING", "Warning"
        CRITICAL = "CRITICAL", "Critical"

    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="proctor_events")
    event_type = models.CharField(max_length=60, db_index=True)
    severity = models.CharField(max_length=10, choices=Severity.choices, default=Severity.WARNING)
    occurred_at = models.DateTimeField(db_index=True)
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["attempt", "occurred_at"]),
        ]

    def __str__(self):
        return f"[{self.severity}] {self.event_type} on Attempt {self.attempt_id}"


class AuditLog(TimeStampedModel):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_entries",
    )
    action = models.CharField(max_length=100, db_index=True)
    entity_type = models.CharField(max_length=100, blank=True)
    entity_id = models.CharField(max_length=64, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["actor", "created_at"]),
            models.Index(fields=["action", "created_at"]),
        ]

    def __str__(self):
        return f"{self.action} by {self.actor or 'System'}"
