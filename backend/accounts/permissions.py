from rest_framework.permissions import BasePermission


class IsRole(BasePermission):
    allowed_roles = ()

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if user.is_superuser:
            return True
        return user.role in self.allowed_roles


class IsAdminRole(IsRole):
    allowed_roles = ("ADMIN",)


class IsTeacherRole(IsRole):
    allowed_roles = ("TEACHER",)


class IsStudentRole(IsRole):
    allowed_roles = ("STUDENT",)


class IsAdminOrTeacher(IsRole):
    allowed_roles = ("ADMIN", "TEACHER")
