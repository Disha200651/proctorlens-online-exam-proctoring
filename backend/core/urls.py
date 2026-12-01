from django.urls import path
from .views import (
    HealthView,
    InstitutionListCreateView,
    InstitutionDetailView,
    ClassBatchListCreateView,
    ClassBatchDetailView,
    ExamListCreateView,
    ExamDetailView,
    ExamQuestionListCreateView,
    QuestionDetailView,
    QuestionDuplicateView,
    QuestionReorderView,
    ExamPublishView,
    ExamUnpublishView,
    ExamAssignmentListView,
    ExamAssignmentDetailView,
    ExamPreviewView,
    StudentExamListView,
    StudentExamStartView,
    AttemptCurrentQuestionView,
    AttemptAnswerView,
    AttemptSubmitView,
    AttemptResultsView,
    RecordingChunkUploadView,
    ProctorEventLogView,
    ExamAnalyticsView,
    ExamAttemptsListView,
    TeacherAttemptReviewView,
    ExamExportCSVView,
    TeacherRecordingsListView,
)

urlpatterns = [
    # Core Infrastructure
    path("health/", HealthView.as_view(), name="health"),
    path("institutions/", InstitutionListCreateView.as_view(), name="institution-list-create"),
    path("institutions/<int:pk>/", InstitutionDetailView.as_view(), name="institution-detail"),
    path("classes/", ClassBatchListCreateView.as_view(), name="class-list-create"),
    path("classes/<int:pk>/", ClassBatchDetailView.as_view(), name="class-detail"),

    # Phase 2: Teacher Exam Builder & Management
    path("exams/", ExamListCreateView.as_view(), name="exam-list-create"),
    path("exams/<int:pk>/", ExamDetailView.as_view(), name="exam-detail"),
    path("exams/<int:exam_id>/questions/", ExamQuestionListCreateView.as_view(), name="exam-questions"),
    path("questions/<int:pk>/", QuestionDetailView.as_view(), name="question-detail"),
    path("questions/<int:pk>/duplicate/", QuestionDuplicateView.as_view(), name="question-duplicate"),
    path("exams/<int:exam_id>/questions/reorder/", QuestionReorderView.as_view(), name="exam-questions-reorder"),
    path("exams/<int:pk>/publish/", ExamPublishView.as_view(), name="exam-publish"),
    path("exams/<int:pk>/unpublish/", ExamUnpublishView.as_view(), name="exam-unpublish"),
    path("exams/<int:exam_id>/assignments/", ExamAssignmentListView.as_view(), name="exam-assignments"),
    path("assignments/<int:pk>/", ExamAssignmentDetailView.as_view(), name="assignment-detail"),
    path("exams/<int:pk>/preview/", ExamPreviewView.as_view(), name="exam-preview"),

    # Phase 3: Student Exam Flow & Answer Key
    path("student/exams/", StudentExamListView.as_view(), name="student-exams"),
    path("student/exams/<int:exam_id>/start/", StudentExamStartView.as_view(), name="student-exam-start"),
    path("student/attempts/<int:attempt_id>/current-question/", AttemptCurrentQuestionView.as_view(), name="student-attempt-current-question"),
    path("student/attempts/<int:attempt_id>/answer/", AttemptAnswerView.as_view(), name="student-attempt-answer"),
    path("student/attempts/<int:attempt_id>/submit/", AttemptSubmitView.as_view(), name="student-attempt-submit"),
    path("student/attempts/<int:attempt_id>/results/", AttemptResultsView.as_view(), name="student-attempt-results"),

    # Phase 4: Camera Recording & Proctor Events
    path("proctor/attempts/<int:attempt_id>/chunks/", RecordingChunkUploadView.as_view(), name="proctor-chunk-upload"),
    path("proctor/attempts/<int:attempt_id>/events/", ProctorEventLogView.as_view(), name="proctor-event-log"),

    # Phase 5: Results, Analytics & Teacher Review
    path("exams/<int:exam_id>/analytics/", ExamAnalyticsView.as_view(), name="exam-analytics"),
    path("exams/<int:exam_id>/attempts/", ExamAttemptsListView.as_view(), name="exam-attempts-list"),
    path("teacher/attempts/<int:attempt_id>/review/", TeacherAttemptReviewView.as_view(), name="teacher-attempt-review"),
    path("teacher/recordings/", TeacherRecordingsListView.as_view(), name="teacher-recordings-list"),
    path("exams/<int:exam_id>/export-csv/", ExamExportCSVView.as_view(), name="exam-export-csv"),
]
