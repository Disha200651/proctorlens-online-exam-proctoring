from django.contrib.auth import get_user_model, authenticate
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status, serializers
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.throttling import AnonRateThrottle
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from drf_spectacular.utils import extend_schema, inline_serializer

from .permissions import IsAdminRole, IsAdminOrTeacher, IsStudentRole
from .serializers import (
    LoginTokenSerializer,
    UserSerializer,
    ChangePasswordSerializer,
    AdminCreateUserSerializer,
    RegisterSerializer,
    StudentBatchUpdateSerializer,
    TeacherUpdateStudentProfileSerializer,
)

User = get_user_model()


class LoginRateThrottle(AnonRateThrottle):
    scope = "login"


@extend_schema(
    summary="Login user and obtain JWT tokens",
    description="Authenticate with username/password and receive JWT access & refresh tokens along with user info.",
)
class LoginView(TokenObtainPairView):
    serializer_class = LoginTokenSerializer
    throttle_classes = [LoginRateThrottle]
    permission_classes = [permissions.AllowAny]

    def post(self, request, *args, **kwargs):
        username = request.data.get("username", "").strip()
        password = request.data.get("password", "")

        if not username or not password:
            return Response(
                {"detail": "Both username and password are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # 1. Authenticate user credentials
        user = authenticate(request=request, username=username, password=password)

        if user is None or not user.is_authenticated:
            return Response(
                {"detail": "Invalid username or password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # 2. Check approval status ONLY for TEACHER accounts
        if getattr(user, "role", "") == "TEACHER" and hasattr(user, "is_approved") and not user.is_approved:
            return Response(
                {"detail": "Your teacher account is pending administrator approval."},
                status=status.HTTP_403_FORBIDDEN,
            )

        # 3. Delegate token creation to TokenObtainPairView serializer
        return super().post(request, *args, **kwargs)


@extend_schema(
    summary="Refresh JWT access token",
    description="Exchange a valid refresh token for a newly issued access token.",
)
class RefreshView(TokenRefreshView):
    permission_classes = [permissions.AllowAny]


class LogoutView(APIView):
    """
    Logout endpoint.
    Phase 1: Informs the client to discard tokens.
    Token blacklisting/revocation will be enabled in Phase 6 hardening.
    """
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        summary="User logout",
        request=None,
        responses={
            200: inline_serializer(
                name="LogoutResponse",
                fields={"detail": serializers.CharField()},
            )
        },
    )
    def post(self, request):
        return Response(
            {"detail": "Logged out successfully. Discard access and refresh tokens on client."},
            status=status.HTTP_200_OK,
        )


@extend_schema(
    summary="Retrieve current user profile",
    description="Fetch details of the currently authenticated user including role and institutional links.",
)
class MeView(generics.RetrieveAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user


class ChangePasswordView(APIView):
    """Allow an authenticated user to change their password."""
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        summary="Change account password",
        request=ChangePasswordSerializer,
        responses={
            200: inline_serializer(
                name="ChangePasswordResponse",
                fields={"detail": serializers.CharField()},
            )
        },
    )
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"detail": "Password changed successfully."}, status=status.HTTP_200_OK)


class UpdateStudentBatchView(APIView):
    """Allow an authenticated student to set or update their class batch."""
    permission_classes = [permissions.IsAuthenticated, IsStudentRole]

    @extend_schema(
        summary="Update student class/batch",
        request=StudentBatchUpdateSerializer,
        responses={200: UserSerializer},
    )
    def post(self, request):
        serializer = StudentBatchUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        class_batch = serializer.validated_data["class_batch"]
        student_id = serializer.validated_data.get("student_id")

        from .models import StudentProfile
        from core.models import Institution
        if not request.user.institution:
            institution, _ = Institution.objects.get_or_create(
                name="Main Institution",
                defaults={"timezone": "Asia/Kolkata", "email": "admin@proctorlens.local"},
            )
            request.user.institution = institution
            request.user.save(update_fields=["institution"])

        profile, _ = StudentProfile.objects.get_or_create(user=request.user)
        profile.class_batch = class_batch
        if student_id:
            profile.student_id = student_id
        profile.save()

        return Response({
            "detail": f"Assigned to {class_batch.name} successfully.",
            "user": UserSerializer(request.user).data,
        })


@extend_schema(
    summary="Self-register as a student or teacher",
    description="Public endpoint. Allowed roles: STUDENT, TEACHER. Creates a user in the 'Main Institution'.",
    request=RegisterSerializer,
    responses={201: UserSerializer},
)
class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


@extend_schema(
    summary="List or create users (Admin only)",
    description="Filter by query parameters: ?role=TEACHER&institution=1",
)
class AdminUserListCreateView(generics.ListCreateAPIView):
    permission_classes = [IsAdminRole]

    def get_serializer_class(self):
        if self.request.method == "POST":
            return AdminCreateUserSerializer
        return UserSerializer

    def get_queryset(self):
        qs = User.objects.select_related("institution", "student_profile__class_batch").order_by("id")
        role = self.request.query_params.get("role")
        institution_id = self.request.query_params.get("institution")
        if role:
            qs = qs.filter(role=role.upper())
        if institution_id:
            qs = qs.filter(institution_id=institution_id)
        return qs


@extend_schema(
    summary="Retrieve, update or delete user (Admin only)",
)
class AdminUserDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = User.objects.select_related("institution", "student_profile__class_batch").all()
    serializer_class = UserSerializer
    permission_classes = [IsAdminRole]

    def perform_update(self, serializer):
        from core.models import Institution
        from .models import StudentProfile
        instance = serializer.save()
        if not instance.institution:
            institution, _ = Institution.objects.get_or_create(
                name="Main Institution",
                defaults={"timezone": "Asia/Kolkata", "email": "admin@proctorlens.local"},
            )
            instance.institution = institution
            instance.save(update_fields=["institution"])
        if instance.role == User.Role.STUDENT:
            StudentProfile.objects.get_or_create(user=instance)


class TeacherStudentListView(generics.ListAPIView):
    """Allows teachers and admins to list and search all registered students."""
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated, IsAdminOrTeacher]

    def get_queryset(self):
        user = self.request.user
        if user.is_admin:
            qs = (
                User.objects.filter(role=User.Role.STUDENT)
                .select_related("institution", "student_profile__class_batch")
                .order_by("student_profile__student_id", "username")
            )
        else:
            qs = (
                User.objects.filter(
                    role=User.Role.STUDENT,
                    institution=user.institution,
                )
                .select_related("institution", "student_profile__class_batch")
                .order_by("student_profile__student_id", "username")
            )

        batch_id = self.request.query_params.get("class_batch")
        if batch_id:
            qs = qs.filter(student_profile__class_batch_id=batch_id)

        search = self.request.query_params.get("search")
        if search:
            search = search.strip()
            qs = qs.filter(
                Q(username__icontains=search)
                | Q(first_name__icontains=search)
                | Q(last_name__icontains=search)
                | Q(email__icontains=search)
                | Q(student_profile__student_id__icontains=search)
            )
        return qs


class TeacherStudentDetailView(APIView):
    """Allows teachers and admins to update a student's class batch and student ID."""
    permission_classes = [permissions.IsAuthenticated, IsAdminOrTeacher]

    def patch(self, request, pk):
        user = get_object_or_404(User, id=pk, role=User.Role.STUDENT)
        from .models import StudentProfile
        from core.models import ClassBatch, Institution

        if not user.is_admin and user.institution != request.user.institution:
            return Response(
                {"detail": "You can only access students from your own institution."},
                status=status.HTTP_403_FORBIDDEN,
            )

        if not user.institution:
            institution = request.user.institution
            if not institution:
                institution, _ = Institution.objects.get_or_create(
                    name="Main Institution",
                    defaults={"timezone": "Asia/Kolkata", "email": "admin@proctorlens.local"},
                )
            user.institution = institution
            user.save(update_fields=["institution"])

        profile, _ = StudentProfile.objects.get_or_create(user=user)
        serializer = TeacherUpdateStudentProfileSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if "class_batch_id" in serializer.validated_data:
            batch_id = serializer.validated_data["class_batch_id"]
            if batch_id and batch_id not in list(ClassBatch.objects.filter(institution=user.institution).values_list("id", flat=True)):
                return Response(
                    {"detail": "Class / Batch not found in your institution."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            profile.class_batch = ClassBatch.objects.filter(id=batch_id).first() if batch_id else None

        if "student_id" in serializer.validated_data:
            profile.student_id = serializer.validated_data["student_id"]

        profile.save()
        return Response({
            "detail": f"Student profile for {user.username} updated successfully.",
            "user": UserSerializer(user).data,
        })


class ApproveUserView(APIView):
    """Allows admin to approve a teacher or student account."""
    permission_classes = [permissions.IsAuthenticated, IsAdminRole]

    @extend_schema(
        summary="Approve a pending teacher or student account",
        request=inline_serializer(
            name="ApproveUserRequest",
            fields={"user_id": serializers.IntegerField(), "approved": serializers.BooleanField()},
        ),
        responses={
            200: inline_serializer(
                name="ApproveUserResponse",
                fields={
                    "detail": serializers.CharField(),
                    "is_approved": serializers.BooleanField(),
                    "role": serializers.CharField(),
                },
            )
        },
    )
    def patch(self, request, pk):
        user = get_object_or_404(User, id=pk)
        if user.role == User.Role.ADMIN:
            return Response(
                {"detail": "Admin accounts cannot be approved or unapproved."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        approved = request.data.get("approved", True)
        if approved:
            user.is_approved = True
            user.is_approved_at = timezone.now()
            user.save(update_fields=["is_approved", "is_approved_at"])
            status_msg = "approved"
        else:
            user.is_approved = False
            user.is_approved_at = None
            user.save(update_fields=["is_approved", "is_approved_at"])
            status_msg = "unapproved"

        return Response({
            "detail": f"User {user.username} has been {status_msg} by the admin.",
            "is_approved": user.is_approved,
            "is_approved_at": user.is_approved_at,
            "role": user.role,
        })