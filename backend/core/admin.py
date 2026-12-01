from django.contrib import admin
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


@admin.register(Institution)
class InstitutionAdmin(admin.ModelAdmin):
    list_display = ("name", "timezone", "email", "is_active", "created_at")
    search_fields = ("name", "email")
    list_filter = ("is_active", "timezone")


@admin.register(ClassBatch)
class ClassBatchAdmin(admin.ModelAdmin):
    list_display = ("name", "institution", "academic_year", "is_active", "created_at")
    list_filter = ("institution", "is_active", "academic_year")
    search_fields = ("name", "academic_year")


class OptionInline(admin.TabularInline):
    model = Option
    extra = 4


@admin.register(Question)
class QuestionAdmin(admin.ModelAdmin):
    list_display = ("id", "exam", "order", "marks", "negative_marks")
    list_filter = ("exam",)
    search_fields = ("text",)
    inlines = [OptionInline]


class QuestionInline(admin.TabularInline):
    model = Question
    extra = 1
    show_change_link = True


@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    list_display = ("title", "teacher", "institution", "status", "duration_minutes", "starts_at", "ends_at")
    list_filter = ("status", "institution", "camera_mandatory")
    search_fields = ("title", "description", "teacher__username")
    inlines = [QuestionInline]


@admin.register(ExamAssignment)
class ExamAssignmentAdmin(admin.ModelAdmin):
    list_display = ("exam", "class_batch", "student", "created_at")
    list_filter = ("exam__institution", "exam")


@admin.register(Attempt)
class AttemptAdmin(admin.ModelAdmin):
    list_display = ("id", "student", "exam", "attempt_number", "status", "score", "reviewed_status", "started_at")
    list_filter = ("status", "reviewed_status", "exam")
    search_fields = ("student__username", "exam__title")


@admin.register(Answer)
class AnswerAdmin(admin.ModelAdmin):
    list_display = ("id", "attempt", "question", "selected_option", "is_correct", "awarded_marks")
    list_filter = ("is_correct",)


class RecordingChunkInline(admin.TabularInline):
    model = RecordingChunk
    extra = 0
    readonly_fields = ("sequence", "size_bytes", "uploaded_at")


@admin.register(Recording)
class RecordingAdmin(admin.ModelAdmin):
    list_display = ("id", "attempt", "content_type", "size_bytes", "completed_at", "expires_at")
    inlines = [RecordingChunkInline]


@admin.register(RecordingChunk)
class RecordingChunkAdmin(admin.ModelAdmin):
    list_display = ("id", "recording", "sequence", "size_bytes", "uploaded_at")
    list_filter = ("recording",)


@admin.register(ProctorEvent)
class ProctorEventAdmin(admin.ModelAdmin):
    list_display = ("id", "attempt", "event_type", "severity", "occurred_at")
    list_filter = ("severity", "event_type")
    search_fields = ("event_type", "attempt__student__username")


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("id", "actor", "action", "entity_type", "entity_id", "ip_address", "created_at")
    list_filter = ("action", "entity_type")
    search_fields = ("actor__username", "action", "entity_id")
    readonly_fields = ("actor", "action", "entity_type", "entity_id", "ip_address", "details", "created_at", "updated_at")
