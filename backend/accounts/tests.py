from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from rest_framework import status

User = get_user_model()


class AccountsAuthAndRoleTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username="admin1",
            email="admin1@example.com",
            password="AdminPassword123!",
        )
        self.teacher = User.objects.create_user(
            username="teacher1",
            email="teacher1@example.com",
            password="TeacherPassword123!",
            role=User.Role.TEACHER,
        )
        self.student = User.objects.create_user(
            username="student1",
            email="student1@example.com",
            password="StudentPassword123!",
            role=User.Role.STUDENT,
        )

    def test_login_success(self):
        url = "/api/v1/auth/login/"
        response = self.client.post(
            url,
            {"username": "student1", "password": "StudentPassword123!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertEqual(response.data["user"]["username"], "student1")
        self.assertEqual(response.data["user"]["role"], "STUDENT")

    def test_login_invalid_password(self):
        url = "/api/v1/auth/login/"
        response = self.client.post(
            url,
            {"username": "student1", "password": "WrongPassword!"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_token_refresh(self):
        login_res = self.client.post(
            "/api/v1/auth/login/",
            {"username": "teacher1", "password": "TeacherPassword123!"},
            format="json",
        )
        refresh_token = login_res.data["refresh"]

        refresh_res = self.client.post(
            "/api/v1/auth/refresh/",
            {"refresh": refresh_token},
            format="json",
        )
        self.assertEqual(refresh_res.status_code, status.HTTP_200_OK)
        self.assertIn("access", refresh_res.data)

    def test_me_endpoint(self):
        # Unauthenticated
        res = self.client.get("/api/v1/auth/me/")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

        # Authenticated as teacher
        self.client.force_authenticate(self.teacher)
        res = self.client.get("/api/v1/auth/me/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["username"], "teacher1")
        self.assertEqual(res.data["role"], "TEACHER")

    def test_change_password(self):
        self.client.force_authenticate(self.student)
        res = self.client.post(
            "/api/v1/auth/change-password/",
            {
                "current_password": "StudentPassword123!",
                "new_password": "NewStudentPassword456!",
            },
            format="json",
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        # Try to login with new password
        self.client.logout()
        login_res = self.client.post(
            "/api/v1/auth/login/",
            {"username": "student1", "password": "NewStudentPassword456!"},
            format="json",
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)

    def test_admin_user_management(self):
        # Student cannot list users
        self.client.force_authenticate(self.student)
        res = self.client.get("/api/v1/auth/users/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        # Teacher cannot list users
        self.client.force_authenticate(self.teacher)
        res = self.client.get("/api/v1/auth/users/")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

        # Admin can list users
        self.client.force_authenticate(self.admin)
        res = self.client.get("/api/v1/auth/users/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(res.data["count"], 3)

        # Admin can create a new student
        create_res = self.client.post(
            "/api/v1/auth/users/",
            {
                "username": "newstudent",
                "email": "newstudent@example.com",
                "first_name": "New",
                "last_name": "Student",
                "role": "STUDENT",
                "password": "SecurePassword123!",
                "student_id": "STU-001",
            },
            format="json",
        )
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(create_res.data["role"], "STUDENT")
        self.assertEqual(create_res.data["student_profile"]["student_id"], "STU-001")
