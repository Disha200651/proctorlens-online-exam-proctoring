# ProctorLens Phase 1 — REST API Documentation

Base URL: `http://127.0.0.1:8000/api/v1`  
Interactive Swagger UI: `http://127.0.0.1:8000/api/docs/`  
ReDoc UI: `http://127.0.0.1:8000/api/redoc/`  
OpenAPI 3.0 Schema: `http://127.0.0.1:8000/api/schema/`

---

## Authentication & Authorization Header

For protected endpoints, include the JWT access token in the standard HTTP Authorization header:
```http
Authorization: Bearer <access_token>
```

---

## 1. Auth & Account Endpoints

### 1.1 Health Check
- **Endpoint:** `GET /api/v1/health/`
- **Access:** Public
- **Response:** `200 OK`
```json
{
  "status": "ok",
  "service": "ProctorLens API",
  "version": "v1"
}
```

### 1.2 Sign In (Obtain JWT)
- **Endpoint:** `POST /api/v1/auth/login/`
- **Access:** Public (Throttled: 10 requests / minute)
- **Request Body:**
```json
{
  "username": "admin",
  "password": "AdminPassword123!"
}
```
- **Response:** `200 OK`
```json
{
  "refresh": "eyJhbGciOi...",
  "access": "eyJhbGciOi...",
  "user": {
    "id": 1,
    "username": "admin",
    "first_name": "",
    "last_name": "",
    "email": "admin@dps.edu",
    "role": "ADMIN",
    "institution": 1,
    "institution_name": "Delhi Public School",
    "student_profile": null,
    "date_joined": "2026-10-29T09:00:00Z"
  }
}
```

### 1.3 Refresh Access Token
- **Endpoint:** `POST /api/v1/auth/refresh/`
- **Access:** Public
- **Request Body:**
```json
{
  "refresh": "eyJhbGciOi..."
}
```
- **Response:** `200 OK`
```json
{
  "access": "eyJhbGciOi..."
}
```

### 1.4 Sign Out
- **Endpoint:** `POST /api/v1/auth/logout/`
- **Access:** Authenticated (Any role)
- **Response:** `200 OK`
```json
{
  "detail": "Logged out successfully. Discard access and refresh tokens on client."
}
```

### 1.5 Get Current User Profile
- **Endpoint:** `GET /api/v1/auth/me/`
- **Access:** Authenticated (Any role)
- **Response:** `200 OK`
```json
{
  "id": 2,
  "username": "teacher1",
  "first_name": "Rita",
  "last_name": "Sharma",
  "email": "rita@dps.edu",
  "role": "TEACHER",
  "institution": 1,
  "institution_name": "Delhi Public School",
  "student_profile": null,
  "date_joined": "2026-10-29T09:00:00Z"
}
```

### 1.6 Change Password
- **Endpoint:** `POST /api/v1/auth/change-password/`
- **Access:** Authenticated (Any role)
- **Request Body:**
```json
{
  "current_password": "OldPassword123!",
  "new_password": "NewStrongPassword456!"
}
```
- **Response:** `200 OK`
```json
{
  "detail": "Password changed successfully."
}
```

### 1.7 List & Create Users
- **Endpoint:** `GET /api/v1/auth/users/`  
  `POST /api/v1/auth/users/`
- **Access:** Admin only
- **Query Filters:**
  - `?role=TEACHER` or `?role=STUDENT`
  - `?institution=1`
- **POST Request Body (Create User):**
```json
{
  "username": "student_arun",
  "email": "arun@dps.edu",
  "first_name": "Arun",
  "last_name": "Kumar",
  "role": "STUDENT",
  "institution": 1,
  "password": "StudentPassword123!",
  "student_id": "DPS-2026-089",
  "class_batch": 1
}
```
- **Response:** `201 Created`

### 1.8 Retrieve, Update & Delete User
- **Endpoint:** `GET /api/v1/auth/users/{id}/`  
  `PATCH /api/v1/auth/users/{id}/`  
  `DELETE /api/v1/auth/users/{id}/`
- **Access:** Admin only

---

## 2. Core Management Endpoints

### 2.1 Institutions
- **Endpoint:** `GET /api/v1/institutions/`  
  `POST /api/v1/institutions/`  
  `GET /api/v1/institutions/{id}/`  
  `PATCH /api/v1/institutions/{id}/`  
  `DELETE /api/v1/institutions/{id}/`
- **Access:** Admin only
- **POST Request Body:**
```json
{
  "name": "Delhi Public School",
  "timezone": "Asia/Kolkata",
  "email": "contact@dps.edu",
  "is_active": true
}
```

### 2.2 Classes & Batches
- **Endpoint:** `GET /api/v1/classes/`  
  `POST /api/v1/classes/`  
  `GET /api/v1/classes/{id}/`  
  `PATCH /api/v1/classes/{id}/`  
  `DELETE /api/v1/classes/{id}/`
- **Access:** Admin & Teacher
- **POST Request Body:**
```json
{
  "institution": 1,
  "name": "Class 10 - Section A",
  "academic_year": "2026-2027",
  "description": "Morning batch"
}
```
