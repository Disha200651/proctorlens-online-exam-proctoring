from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from core.models import Institution
from .models import User, StudentProfile

@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = (
        "username",
        "email",
        "role",
        "institution",
        "is_approved",
        "is_approved_at",
        "is_staff",
        "is_superuser",
        "is_active",
    )
    list_filter = (
        "role",
        "is_approved",
        "is_staff",
        "is_superuser",
        "is_active",
        "institution",
    )
    search_fields = ("username", "email", "first_name", "last_name")
    ordering = ("username",)

    fieldsets = (
        (None, {"fields": ("username", "password")}),
        ("Personal info", {"fields": ("first_name", "last_name", "email")}),
        ("Permissions", {
            "fields": (
                "is_active",
                "is_staff",
                "is_superuser",
                "groups",
                "user_permissions",
            )
        }),
        ("Important dates", {"fields": ("last_login", "date_joined")}),
        ("ProctorLens", {
            "fields": ("role", "institution", "is_approved", "is_approved_at"),
        }),
    )

    add_fieldsets = (
        (None, {
            "classes": ("wide",),
            "fields": (
                "username",
                "email",
                "first_name",
                "last_name",
                "role",
                "institution",
                "password1",
                "password2",
                "is_active",
                "is_staff",
                "is_superuser",
            ),
        }),
    )

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.select_related("institution")

    def is_approved(self, obj):
        if obj.role == User.Role.ADMIN:
            return "N/A (admin)"
        return obj.is_approved
    is_approved.boolean = True
    is_approved.short_description = "Approved"

    def is_approved_at(self, obj):
        if obj.role == User.Role.ADMIN:
            return "N/A (admin)"
        return obj.is_approved_at
    is_approved_at.short_description = "Approved At"

    def save_model(self, request, obj, form, change):
        if not change:
            if obj.role == User.Role.TEACHER:
                obj.is_approved = False
            elif obj.role == User.Role.STUDENT:
                obj.is_approved = True
        super().save_model(request, obj, form, change)

@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "student_id", "class_batch", "created_at")