# ProctorLens Phase 2 — REST API Documentation: Teacher Exam Builder, Preview & Publish

Base URL: `http://127.0.0.1:8000/api/v1`  
Interactive Swagger UI: `http://127.0.0.1:8000/api/docs/`  
ReDoc UI: `http://127.0.0.1:8000/api/redoc/`  

All requests require JWT authentication:
```http
Authorization: Bearer <access_token>
```

---

## 1. Exam Endpoints

### 1.1 List & Create Exams
- **Endpoint:** `GET /api/v1/exams/` | `POST /api/v1/exams/`
- **Access:** Teacher & Admin
- **Query Filters:**
  - `?status=DRAFT` or `?status=PUBLISHED`
  - `?search=Physics`
- **POST Body:**
```json
{
  "title": "Grade 10 Mathematics Final",
  "description": "Comprehensive midterm exam covering Calculus & Algebra.",
  "instructions": "All questions carry equal marks. WebCam recording is mandatory.",
  "duration_minutes": 60,
  "starts_at": "2026-11-01T10:00:00+05:30",
  "ends_at": "2026-11-01T12:00:00+05:30",
  "shuffle_questions": true,
  "shuffle_options": true,
  "passing_marks": 40.0,
  "show_results_immediately": true,
  "show_answer_key": true,
  "max_attempts": 1,
  "camera_mandatory": true,
  "violation_limit": 3
}
```

### 1.2 Retrieve, Update & Delete Exam
- **Endpoint:** `GET /api/v1/exams/{id}/` | `PATCH /api/v1/exams/{id}/` | `DELETE /api/v1/exams/{id}/`
- **Access:** Teacher (owner) & Admin
- **Attempt Lock Enforcement:** If any student has started an attempt, critical exam parameters are locked and deletion is blocked.

---

## 2. Question & MCQ Option Endpoints

### 2.1 Add Question to Exam
- **Endpoint:** `POST /api/v1/exams/{exam_id}/questions/`
- **Access:** Teacher (owner) & Admin
- **Validation Rules:**
  - 2 to 6 options per question.
  - Exactly one option marked as `is_correct: true`.
- **POST Body:**
```json
{
  "text": "What is the SI unit of Force?",
  "marks": 2.0,
  "negative_marks": 0.5,
  "options": [
    { "text": "Newton", "is_correct": true, "order": 1 },
    { "text": "Joule", "is_correct": false, "order": 2 },
    { "text": "Watt", "is_correct": false, "order": 3 },
    { "text": "Pascal", "is_correct": false, "order": 4 }
  ]
}
```

### 2.2 Update Question & Options
- **Endpoint:** `PATCH /api/v1/questions/{id}/`
- **Access:** Teacher (owner) & Admin
- **Behavior:** Synchronizes options: updates existing, creates newly added options, and deletes omitted ones.

### 2.3 Duplicate Question
- **Endpoint:** `POST /api/v1/questions/{id}/duplicate/`
- **Access:** Teacher (owner) & Admin
- **Response:** `201 Created` with cloned question and options.

### 2.4 Reorder Questions
- **Endpoint:** `POST /api/v1/exams/{exam_id}/questions/reorder/`
- **Access:** Teacher (owner) & Admin
- **POST Body:**
```json
{
  "order_ids": [15, 12, 14, 13]
}
```

---

## 3. Publish, Unpublish & Assignments

### 3.1 Publish Exam
- **Endpoint:** `POST /api/v1/exams/{id}/publish/`
- **Access:** Teacher (owner) & Admin
- **Validation:** Enforces that the exam has at least 1 question, each question has 2-6 options, and has a marked correct option.
- **POST Body:**
```json
{
  "class_batch_ids": [1, 2],
  "student_ids": []
}
```

### 3.2 Unpublish Exam
- **Endpoint:** `POST /api/v1/exams/{id}/unpublish/`
- **Access:** Teacher (owner) & Admin
- **Validation:** Blocked if any student has already started an attempt.

---

## 4. Teacher Preview Mode

- **Endpoint:** `GET /api/v1/exams/{id}/preview/`
- **Access:** Teacher & Admin
- **Description:** Returns the formatted exam layout for the teacher to simulate the student experience without creating any database `Attempt` or `Answer` records.

