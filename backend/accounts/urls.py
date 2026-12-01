from django.urls import path
from .views import (
    LoginView,
    RefreshView,
    LogoutView,
    MeView,
    ChangePasswordView,
    AdminUserListCreateView,
    AdminUserDetailView,
    RegisterView,
    UpdateStudentBatchView,
    TeacherStudentListView,
    TeacherStudentDetailView,
    ApproveUserView,
)

urlpatterns = [
    path("register/", RegisterView.as_view(), name="auth-register"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("change-password/", ChangePasswordView.as_view(), name="change-password"),
    path("update-batch/", UpdateStudentBatchView.as_view(), name="auth-update-batch"),
    path("students/", TeacherStudentListView.as_view(), name="teacher-students-list"),
    path("students/<int:pk>/", TeacherStudentDetailView.as_view(), name="teacher-student-detail"),
    path("users/", AdminUserListCreateView.as_view(), name="admin-users"),
    path("users/<int:pk>/", AdminUserDetailView.as_view(), name="admin-user-detail"),
    path("users/approve/<int:pk>/", ApproveUserView.as_view(), name="approve-user"),
]
