from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from core.models import ClassBatch
from .models import StudentProfile

User = get_user_model()


class StudentProfileSerializer(serializers.ModelSerializer):
    class_batch_name = serializers.CharField(source="class_batch.name", read_only=True)

    class Meta:
        model = StudentProfile
        fields = ("student_id", "phone", "class_batch", "class_batch_name", "created_at")
        read_only_fields = ("created_at",)


class UserSerializer(serializers.ModelSerializer):
    student_profile = StudentProfileSerializer(read_only=True)
    institution_name = serializers.CharField(source="institution.name", read_only=True)

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "role",
            "institution",
            "institution_name",
            "student_profile",
            "date_joined",
        )
        read_only_fields = ("id", "date_joined")


class LoginTokenSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role
        token["username"] = user.username
        token["email"] = user.email
        token["institution_id"] = user.institution_id
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True, trim_whitespace=False)
    new_password = serializers.CharField(write_only=True, trim_whitespace=False)

    def validate_new_password(self, value):
        validate_password(value, self.context["request"].user)
        return value

    def validate(self, attrs):
        if not self.context["request"].user.check_password(attrs["current_password"]):
            raise serializers.ValidationError({"current_password": "Current password is incorrect."})
        return attrs

    def save(self, **kwargs):
        user = self.context["request"].user
        user.set_password(self.validated_data["new_password"])
        user.save(update_fields=["password"])
        return user


class AdminCreateUserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True,trim_whitespace=False, validators=[validate_password])
    student_id = serializers.CharField(write_only=True, required=False, allow_blank=True)
    class_batch = serializers.PrimaryKeyRelatedField(
        queryset=ClassBatch.objects.all(),
        write_only=True,
        required=False,
        allow_null=True,
    )

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "institution",
            "password",
            "student_id",
            "class_batch",
        )
        read_only_fields = ("id",)

    def create(self, validated_data):
        password = validated_data.pop("password")
        student_id = validated_data.pop("student_id", "")
        class_batch = validated_data.pop("class_batch", None)

        from core.models import Institution
        if not validated_data.get("institution"):
            institution, _ = Institution.objects.get_or_create(
                name="Main Institution",
                defaults={"timezone": "Asia/Kolkata", "email": "admin@proctorlens.local"},
            )
            validated_data["institution"] = institution

        user = User(**validated_data)
        user.set_password(password)
        user.save()

        if user.role == User.Role.STUDENT:
            profile, _ = StudentProfile.objects.get_or_create(user=user)
            profile.student_id = student_id
            profile.class_batch = class_batch
            profile.save()
        return user

    def to_representation(self, instance):
        # Return full UserSerializer structure in response
        return UserSerializer(instance, context=self.context).data


class StudentBatchUpdateSerializer(serializers.Serializer):
    class_batch = serializers.PrimaryKeyRelatedField(
        queryset=ClassBatch.objects.all(),
        required=True,
    )
    student_id = serializers.CharField(required=False, allow_blank=True)


class TeacherUpdateStudentProfileSerializer(serializers.Serializer):
    class_batch_id = serializers.IntegerField(required=False, allow_null=True)
    student_id = serializers.CharField(required=False, allow_blank=True, max_length=50)

    def validate_class_batch_id(self, value):
        if value is not None and not ClassBatch.objects.filter(id=value).exists():
            raise serializers.ValidationError("Class / Batch not found.")
        return value



class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, trim_whitespace=False,validators=[validate_password])
    role = serializers.ChoiceField(
        choices=[("STUDENT", "Student"), ("TEACHER", "Teacher")],
        default="STUDENT",
    )
    student_id = serializers.CharField(write_only=True, required=False, allow_blank=True)
    class_batch = serializers.PrimaryKeyRelatedField(
        queryset=ClassBatch.objects.all(),
        write_only=True,
        required=False,
        allow_null=True,
    )

    class Meta:
        model = User
        fields = (
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "password",
            "student_id",
            "class_batch",
        )
        read_only_fields = ("id",)

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value.lower()
    
    def validate_username(self, value):
       if User.objects.filter(username__iexact=value).exists():
           raise serializers.ValidationError("This username is already taken.")
       return value
    
    

    def create(self, validated_data):
        password = validated_data.pop("password")
        student_id = validated_data.pop("student_id", "")
        class_batch = validated_data.pop("class_batch", None)

        from core.models import Institution
        institution, _ = Institution.objects.get_or_create(
            name="Main Institution",
            defaults={"timezone": "Asia/Kolkata", "email": "admin@proctorlens.local"},
        )

        user = User(**validated_data, institution=institution)
        user.set_password(password)
        user.save()

        if user.role == User.Role.STUDENT:
            profile, _ = StudentProfile.objects.get_or_create(user=user)
            profile.student_id = student_id
            profile.class_batch = class_batch
            profile.save()
        elif user.role == User.Role.TEACHER:
            user.is_approved = False
            user.save(update_fields=["is_approved"])
        return user


class StudentBatchUpdateSerializer(serializers.Serializer):
    class_batch = serializers.PrimaryKeyRelatedField(
        queryset=ClassBatch.objects.all(),
        required=True,
    )
    student_id = serializers.CharField(required=False, allow_blank=True)


class TeacherUpdateStudentProfileSerializer(serializers.Serializer):
    class_batch_id = serializers.IntegerField(required=False, allow_null=True)
    student_id = serializers.CharField(required=False, allow_blank=True, max_length=50)

    def validate_class_batch_id(self, value):
        if value is not None and not ClassBatch.objects.filter(id=value).exists():
            raise serializers.ValidationError("Class / Batch not found.")
        return value

