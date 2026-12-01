# ProctorLens — Online Exam & Proctoring Platform

ProctorLens is a web-based online exam creation and proctoring platform built with Django 5 + Django REST Framework on the backend and HTML5 / CSS3 / Vanilla JavaScript on the frontend.

---



## Workspace Structure

```
ProctorLens/
├── backend/
│   ├── .env.example            # Environment template (configured for 'proctorlens' database)
│   ├── .env                    # Local environment variables
│   ├── requirements.txt        # Python dependencies
│   ├── manage.py               # Django management script
│   ├── config/                 # Project configuration & settings
│   ├── accounts/               # Custom User (Admin, Teacher, Student), StudentProfile, Auth & JWT
│   ├── core/                   # Exam, Question, Option, Assignment, Attempt models & APIs
│   └── docs/                   # ER diagram & API documentation (Phase 1 & Phase 2)
├── frontend/
│   ├── index.html              # Google Forms-inspired exam builder & student simulator
│   ├── styles.css              # Clean Material/Google Forms styling
│   └── app.js                  # Vanilla JS frontend client
└── PROJECT_SPEC.md             # Source of truth specification
```

---

## How to Run and Test

### 1. Database Configuration
Ensure MySQL 8 is running with the `proctorlens` database, and configure `backend/.env`:

```ini
DB_NAME=proctorlens
DB_USER=root
DB_PASSWORD=your_mysql_password
```

### 2. Run Migrations & Start Backend
In PowerShell:
```powershell
cd d:\Haegl\ProctorLens\backend
.\.venv\Scripts\Activate.ps1
python manage.py migrate
python manage.py runserver 127.0.0.1:8000
```

### 3. Run Automated Tests
```powershell
python manage.py test accounts core
```
*(Runs all 14 tests for Phase 1 and Phase 2).*

### 4. Interactive URLs
- **Swagger Documentation:** [http://127.0.0.1:8000/api/docs/](http://127.0.0.1:8000/api/docs/)
- **Django Admin Panel:** [http://127.0.0.1:8000/admin/](http://127.0.0.1:8000/admin/)
- **Frontend App:** Open `frontend/index.html` or run:
  ```powershell
  cd d:\Haegl\ProctorLens\frontend
  python -m http.server 5500
  ```
  Navigate to [http://127.0.0.1:5500](http://127.0.0.1:5500).


playwright codegen http://localhost:5500/index.html
pytest tests/test_appflow.py --headed
