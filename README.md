<h1 align="center">🎓 ProctorLens</h1>

<p align="center">
  <b>Online Exam Creation & Proctoring Platform</b><br>
  Build exams, assign them to students, and track every attempt, all through a clean role-based web app.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Django-5.0-092E20?logo=django&logoColor=white" alt="Django">
  <img src="https://img.shields.io/badge/DRF-REST_API-A30000" alt="DRF">
  <img src="https://img.shields.io/badge/MySQL-8-4479A1?logo=mysql&logoColor=white" alt="MySQL">
  <img src="https://img.shields.io/badge/JWT-Auth-000000?logo=jsonwebtokens&logoColor=white" alt="JWT">
  <img src="https://img.shields.io/badge/JavaScript-Vanilla-F7DF1E?logo=javascript&logoColor=black" alt="JavaScript">
  <img src="https://img.shields.io/badge/Tests-Playwright%20%2B%20Django-45BA4B?logo=playwright&logoColor=white" alt="Tests">
</p>

---

## 📸 Screenshots

<p align="center">
  <img src="assets/TeacherDashboard.png" width="48%" alt="Teacher dashboard">
  <img src="assets/StudentDashboard.png" width="48%" alt="Student Exam View">
</p>
<p align="center">
  <img src="assets/ExamRecordings.png" width="48%" alt="Exam Recordings">
  <img src="assets/Exam Builder.png" width="48%" alt="Exam Builder">
</p>

---

## ✨ Features

| Role | Capabilities |
|------|--------------|
| 👨‍🏫 **Teacher** | Create exams with questions and options, assign exams to students, review attempts |
| 🎓 **Student** | Take assigned exams, submit attempts, view results |
| ⚙️ **Admin** | Manage users, teachers, students, and all exam data via Django Admin |

**Highlights**
- Custom user model with **Admin / Teacher / Student** roles and student profiles
- **JWT authentication** for secure API access
- Exam → Question → Option → Assignment → Attempt data model
- **Google Forms-inspired** exam builder UI
- Interactive **Swagger / OpenAPI** documentation
- Automated **unit tests** (Django) and **end-to-end tests** (Playwright)

---

## 🛠️ Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | Django 5, Django REST Framework |
| Frontend | HTML5, CSS3, Vanilla JavaScript |
| Database | MySQL 8 |
| Auth | JWT (JSON Web Tokens) |
| API Docs | Swagger / OpenAPI |
| Testing | Django Test Framework, Pytest, Playwright |

---

## 🚀 Getting Started

### Prerequisites
- Python 3.11+
- MySQL 8 (running locally)
- Git

### 1. Clone the repository
```bash
git clone https://github.com/Disha200651/proctorlens-online-exam-proctoring.git
cd proctorlens-online-exam-proctoring/backend
```

### 2. Set up a virtual environment
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1      # Windows PowerShell
# source .venv/bin/activate       # macOS / Linux
pip install -r requirements.txt
```

### 3. Configure the environment
Create a `proctorlens` database in MySQL, then copy the template and fill in your values:

```bash
cp .env.example .env
```

```ini
DB_NAME=proctorlens
DB_USER=root
DB_PASSWORD=your_mysql_password
```

### 4. Migrate and run
```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver 127.0.0.1:8000
```

### 5. Start the frontend
```bash
cd ../frontend
python -m http.server 5500
```

---

## 🔗 Local URLs

| Service | URL |
|---------|-----|
| Frontend App | http://127.0.0.1:5500 |
| Swagger API Docs | http://127.0.0.1:8000/api/docs/ |
| Django Admin | http://127.0.0.1:8000/admin/ |

---

## 🧪 Testing

**Backend unit tests** (14 tests covering accounts and core):
```bash
cd backend
python manage.py test accounts core
```

**End-to-end tests** (Playwright):
```bash
pip install pytest playwright pytest-playwright
playwright install

pytest tests/test_appflow.py --headed
```

To record a new test flow:
```bash
playwright codegen http://localhost:5500/index.html
```

---

## 📁 Project Structure

<details>
<summary>Click to expand</summary>

```
ProctorLens/
├── backend/
│   ├── .env.example        # Environment template
│   ├── requirements.txt    # Python dependencies
│   ├── manage.py           # Django management script
│   ├── config/             # Project configuration & settings
│   ├── accounts/           # Custom User (Admin, Teacher, Student), StudentProfile, Auth & JWT
│   ├── core/               # Exam, Question, Option, Assignment, Attempt models & APIs
│   └── docs/               # ER diagram & API documentation
├── frontend/
│   ├── index.html          # Exam builder & student simulator
│   ├── styles.css          # Material / Google Forms-style UI
│   └── app.js              # Vanilla JS client
├── tests/                  # Playwright end-to-end tests
└── PROJECT_SPEC.md         # Project specification
```
</details>

---

## 🔮 Roadmap

- [ ] Webcam-based proctoring and face detection
- [ ] Tab-switch / focus-loss violation logging
- [ ] Timed exams with auto-submit
- [ ] Results analytics dashboard
- [ ] Docker setup and live deployment

---

## 👩‍💻 Author

**Disha B Rakkasagimath**
[GitHub](https://github.com/Disha200651) 

⭐ If you found this project useful, consider giving it a star!
