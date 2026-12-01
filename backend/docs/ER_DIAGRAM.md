# ProctorLens Database Schema — ER Diagram

This entity-relationship diagram reflects the normalized MySQL database schema implemented across `accounts` and `core` apps in Phase 1.

```mermaid
erDiagram
    INSTITUTION ||--o{ USER : "has"
    INSTITUTION ||--o{ CLASS_BATCH : "organizes"
    INSTITUTION ||--o{ EXAM : "owns"

    USER ||--o| STUDENT_PROFILE : "has"
    CLASS_BATCH ||--o{ STUDENT_PROFILE : "groups"

    USER ||--o{ EXAM : "creates (teacher)"
    EXAM ||--o{ QUESTION : "contains"
    QUESTION ||--|{ OPTION : "offers"

    EXAM ||--o{ EXAM_ASSIGNMENT : "assigns"
    CLASS_BATCH o|--o{ EXAM_ASSIGNMENT : "receives"
    USER o|--o{ EXAM_ASSIGNMENT : "receives"

    EXAM ||--o{ ATTEMPT : "has"
    USER ||--o{ ATTEMPT : "takes"
    USER o|--o{ ATTEMPT : "reviews"

    ATTEMPT ||--o{ ANSWER : "records"
    QUESTION ||--o{ ANSWER : "for"
    OPTION o|--o{ ANSWER : "selects"

    ATTEMPT ||--o| RECORDING : "has"
    RECORDING ||--o{ RECORDING_CHUNK : "contains"

    ATTEMPT ||--o{ PROCTOR_EVENT : "logs"
    USER o|--o{ AUDIT_LOG : "performs"

    INSTITUTION {
        int id PK
        string name UK
        string timezone
        string email
        bool is_active
        datetime created_at
    }

    USER {
        int id PK
        string username UK
        string email UK
        string role "ADMIN, TEACHER, STUDENT"
        int institution_id FK
        datetime date_joined
    }

    STUDENT_PROFILE {
        int id PK
        int user_id FK
        string student_id
        string phone
        int class_batch_id FK
        datetime created_at
    }

    CLASS_BATCH {
        int id PK
        int institution_id FK
        string name
        string academic_year
        text description
        bool is_active
    }

    EXAM {
        int id PK
        int institution_id FK
        int teacher_id FK
        string title
        text description
        text instructions
        string status "DRAFT, PUBLISHED, ARCHIVED"
        int duration_minutes
        datetime starts_at
        datetime ends_at
        bool shuffle_questions
        bool shuffle_options
        decimal passing_marks
        bool show_results_immediately
        bool show_answer_key
        int max_attempts
        bool camera_mandatory
        int violation_limit
        int recording_retention_days
    }

    QUESTION {
        int id PK
        int exam_id FK
        text text
        string image
        decimal marks
        decimal negative_marks
        int order
    }

    OPTION {
        int id PK
        int question_id FK
        string text
        bool is_correct
        int order
    }

    EXAM_ASSIGNMENT {
        int id PK
        int exam_id FK
        int class_batch_id FK
        int student_id FK
    }

    ATTEMPT {
        int id PK
        int exam_id FK
        int student_id FK
        int attempt_number
        string status "IN_PROGRESS, SUBMITTED, AUTO_SUBMITTED, INVALIDATED"
        datetime started_at
        datetime ends_at
        datetime submitted_at
        decimal score
        int current_question_order
        string reviewed_status "PENDING, REVIEWED, SUSPICIOUS"
        int reviewed_by_id FK
    }

    ANSWER {
        int id PK
        int attempt_id FK
        int question_id FK
        int selected_option_id FK
        datetime answered_at
        bool is_correct
        decimal awarded_marks
    }

    RECORDING {
        int id PK
        int attempt_id FK
        string file
        string content_type
        bigint size_bytes
        datetime completed_at
        datetime expires_at
    }

    RECORDING_CHUNK {
        int id PK
        int recording_id FK
        int sequence
        string file
        bigint size_bytes
        datetime uploaded_at
    }

    PROCTOR_EVENT {
        int id PK
        int attempt_id FK
        string event_type
        string severity "INFO, WARNING, CRITICAL"
        datetime occurred_at
        json details
    }

    AUDIT_LOG {
        int id PK
        int actor_id FK
        string action
        string entity_type
        string entity_id
        string ip_address
        json details
        datetime created_at
    }
```
