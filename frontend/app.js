// ProctorLens — Institutional Exam & Proctoring Modern Suite
// Frontend Client Controller

const API_BASE = window.__API_BASE__ ||"http://127.0.0.1:8000/api/v1";

const state = {
  accessToken: localStorage.getItem("proctorlens_access_token") || null,
  refreshToken: localStorage.getItem("proctorlens_refresh_token") || null,
  user: JSON.parse(localStorage.getItem("proctorlens_user") || "null"),
  currentExam: null,
  previewData: null,
  previewCurrentIndex: 0,
  previewAnswers: {},
  previewTimerInterval: null,
  // Phase 3 Student Live Exam State
  activeAttempt: null,
  activeAttemptTimerInterval: null,
  currentStudentQuestion: null,
  studentSelectedOptionId: null,
  studentExamFilter: "",
  // Phase 4 Camera & Proctoring State
  mediaStream: null,
  mediaRecorder: null,
  chunkSequence: 1,
  pendingStartExamId: null,
  isProctoringActive: false,
  isCameraReady: false,
  // Phase 5 Teacher Dashboard & Student Management
  cachedStudents: [],
  cachedExams: [],
  currentAnalyticsExamId: null,
  cachedAttempts: [],
  currentReviewAttemptId: null,
  currentReviewData: null,
  currentChunksList: [],
  currentChunkIndex: 0,
  cachedStudentExams: [],
  // Live exam runtime (attempt-scoped)
  activeAttemptId: null,
  attemptSubmitted: false,
  attemptDeadline: null,
};

// ==========================================
// Timezone Helpers (Stored in UTC, Displayed in Asia/Kolkata)
// ==========================================

function formatKolkataDisplay(isoString) {
  if (!isoString) return "-";
  const d = new Date(isoString);
  return d.toLocaleString("en-IN", {
    timeZone: "Asia/Kolkata",
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: true,
  }) + " IST";
}

function toKolkataInputValue(isoString) {
  if (!isoString) return "";
  const d = new Date(isoString);
  const formatter = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });
  const parts = formatter.formatToParts(d);
  const p = {};
  parts.forEach((item) => (p[item.type] = item.value));
  return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
}

function fromKolkataInputValue(val) {
  if (!val) return null;
  const kolkataIso = `${val}:00+05:30`;
  const d = new Date(kolkataIso);
  return isNaN(d.getTime()) ? null : d.toISOString();
}

function getDefaultKolkataSchedule() {
  const now = new Date();
  const startDate = new Date(now.getTime() + 60 * 60 * 1000);
  startDate.setMinutes(0, 0, 0);
  const endDate = new Date(startDate.getTime() + 24 * 60 * 60 * 1000);
  return {
    startVal: toKolkataInputValue(startDate.toISOString()),
    endVal: toKolkataInputValue(endDate.toISOString()),
  };
}

// ==========================================
// Network & Error Handling
// ==========================================

function formatApiError(errData, fallbackMsg = "An error occurred") {
  if (!errData) return fallbackMsg;
  if (typeof errData === "string") return errData;
  if (errData.detail) return errData.detail;
  if (errData.non_field_errors && errData.non_field_errors.length) {
    return errData.non_field_errors.join(", ");
  }

  const entries = Object.entries(errData);
  if (entries.length > 0) {
    return entries
      .map(([field, msgs]) => {
        const fieldName = field.replace(/_/g, " ");
        const fieldUpper = fieldName.charAt(0).toUpperCase() + fieldName.slice(1);
        let msgText = "";
        if (Array.isArray(msgs)) {
          msgText = msgs.map((m) => (typeof m === "object" ? JSON.stringify(m) : String(m))).join(", ");
        } else if (typeof msgs === "object") {
          msgText = JSON.stringify(msgs);
        } else {
          msgText = String(msgs);
        }
        return `${fieldUpper}: ${msgText}`;
      })
      .join(" | ");
  }
  return fallbackMsg;
}

async function authFetch(url, options = {}) {
  const headers = options.headers || {};
  if (state.accessToken) {
    headers["Authorization"] = `Bearer ${state.accessToken}`;
  }
  if (!headers["Content-Type"] && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }
  options.headers = headers;

  const res = await fetch(url, options);
  if (res.status === 401 && state.refreshToken) {
    const refreshed = await tryRefreshToken();
    if (refreshed) {
      options.headers["Authorization"] = `Bearer ${state.accessToken}`;
      return fetch(url, options);
    }
  }
  return res;
}

async function tryRefreshToken() {
  try {
    const res = await fetch(`${API_BASE}/auth/refresh/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh: state.refreshToken }),
    });
    if (res.ok) {
      const data = await res.json();
      state.accessToken = data.access;
      localStorage.setItem("proctorlens_access_token", data.access);
      // SimpleJWT is configured with ROTATE_REFRESH_TOKENS, so persist the new one.
      if (data.refresh) {
        state.refreshToken = data.refresh;
        localStorage.setItem("proctorlens_refresh_token", data.refresh);
      }
      return true;
    }
  } catch (err) {}
  return false;
}

const toastEl = document.getElementById("toastMessage");
function showToast(msg, type = "info") {
  if (!toastEl) return;
  toastEl.textContent = msg;
  toastEl.className = `toast-message ${type}`;
  toastEl.classList.remove("hidden");
  setTimeout(() => {
    toastEl.classList.add("hidden");
  }, 4500);
}

// ==========================================
// Navigation & View Switching
// ==========================================

function isTeacherOrAdminUser(user) {
  if (!user) return false;
  return user.role === "TEACHER" || user.role === "ADMIN" || !!user.is_staff;
}

function switchTab(viewId) {
  if (!viewId) return;

  // Exam lockdown: a student must not be able to wander off mid-attempt.
  const livePanel = document.getElementById("tabStudentLiveExam");
  if (
    state.isProctoringActive &&
    viewId !== "tabStudentLiveExam" &&
    livePanel &&
    !livePanel.classList.contains("hidden")
  ) {
    showToast("You cannot leave the exam while it is in progress. Submit to finish.", "error");
    return;
  }

  // Hide all view panels
  document.querySelectorAll(".view-panel").forEach((panel) => {
    panel.classList.add("hidden");
  });

  // Show target panel
  const target = document.getElementById(viewId);
  if (target) {
    target.classList.remove("hidden");
  }

  // Update active sidebar nav button
  document.querySelectorAll(".sidebar-nav .nav-link").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.view === viewId);
  });

  // Kiosk helper follows the exam view (hidden whenever the exam is not on screen).
  updateFullscreenReentryUI();

  // Call relevant data loader
  if (viewId === "tabDashboard") {
    loadDashboardHome();
  } else if (viewId === "tabExams") {
    loadExamsList();
  } else if (viewId === "tabStudents") {
    loadTeacherStudentsList();
  } else if (viewId === "tabAnalytics") {
    loadAnalyticsView();
  } else if (viewId === "tabRecordings") {
    loadTeacherRecordingsList();
  } else if (viewId === "tabStudentExams") {
    loadStudentExams();
  } else if (viewId === "tabProfile") {
    renderProfileView();
  }
}

function setupGlobalEventListeners() {
  document.querySelectorAll(".sidebar-nav .nav-link").forEach((btn) => {
    btn.addEventListener("click", () => {
      switchTab(btn.dataset.view);
    });
  });

  const sidebarToggleBtn = document.getElementById("sidebarToggleBtn");
  const appSidebar = document.getElementById("appSidebar");
  if (sidebarToggleBtn && appSidebar) {
    sidebarToggleBtn.addEventListener("click", () => {
      appSidebar.classList.toggle("collapsed");
    });
  }

  const userProfileMenu = document.getElementById("userProfileMenu");
  const userProfileBtn = document.getElementById("userProfileBtn");
  const userDropdownMenuCard = document.getElementById("userDropdownMenuCard");
  if (userProfileBtn && userDropdownMenuCard) {
    userProfileBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      userDropdownMenuCard.classList.toggle("hidden");
    });

    document.addEventListener("click", (e) => {
      if (userProfileMenu && !userProfileMenu.contains(e.target)) {
        userDropdownMenuCard.classList.add("hidden");
      }
    });

    const dropdownAccount = document.getElementById("dropdownItemAccount");
    if (dropdownAccount) {
      dropdownAccount.addEventListener("click", () => {
        userDropdownMenuCard.classList.add("hidden");
        switchTab("tabProfile");
      });
    }

    const dropdownPwd = document.getElementById("dropdownItemChangePwd");
    if (dropdownPwd) {
      dropdownPwd.addEventListener("click", () => {
        userDropdownMenuCard.classList.add("hidden");
        openPasswordModal();
      });
    }

    const dropdownLogout = document.getElementById("dropdownItemLogout");
    if (dropdownLogout) {
      dropdownLogout.addEventListener("click", () => {
        userDropdownMenuCard.classList.add("hidden");
        logout();
      });
    }
  }

  const btnProfileBack = document.getElementById("btnProfileBack");
  if (btnProfileBack) {
    btnProfileBack.addEventListener("click", () => {
      switchTab(isTeacherOrAdminUser(state.user) ? "tabDashboard" : "tabStudentExams");
    });
  }
}

// ==========================================
// Authentication State Management
// ==========================================

function applyRoleNavVisibility() {
  const teacherNavSection = document.getElementById("teacherNavSection");
  const studentNavSection = document.getElementById("studentNavSection");
  const appSidebar = document.getElementById("appSidebar");
  const loggedIn = !!(state.user && state.accessToken);
  const isTeacherOrAdmin = isTeacherOrAdminUser(state.user);

  if (appSidebar) {
    if (loggedIn) {
      appSidebar.classList.remove("hidden");
      appSidebar.classList.remove("collapsed");
    } else {
      appSidebar.classList.add("hidden");
    }
  }

  if (teacherNavSection) {
    teacherNavSection.classList.toggle("hidden", !loggedIn || !isTeacherOrAdmin);
    if (loggedIn && isTeacherOrAdmin) teacherNavSection.classList.remove("hidden");
  }
  if (studentNavSection) {
    studentNavSection.classList.toggle("hidden", !loggedIn || isTeacherOrAdmin);
    if (loggedIn && !isTeacherOrAdmin) studentNavSection.classList.remove("hidden");
  }
}

function renderAuthState() {
  const loginCard = document.getElementById("loginCard");
  const userProfileMenu = document.getElementById("userProfileMenu");
  const dropdownAdminLink = document.getElementById("dropdownAdminLink");
  const isTeacherOrAdmin = isTeacherOrAdminUser(state.user);

  try {
    if (state.user && state.accessToken) {
      if (loginCard) loginCard.classList.add("hidden");
      applyRoleNavVisibility();
      if (userProfileMenu) userProfileMenu.classList.remove("hidden");

      const fullName =
        [state.user.first_name, state.user.last_name].filter(Boolean).join(" ") ||
        state.user.username ||
        "User";

      const elUserName = document.getElementById("topbarUserName");
      if (elUserName) elUserName.textContent = fullName;

      const elUserRole = document.getElementById("topbarUserRole");
      if (elUserRole) elUserRole.textContent = state.user.role || "";

      const elAvatar = document.getElementById("topbarAvatar");
      if (elAvatar) elAvatar.textContent = (fullName[0] || "U").toUpperCase();

      const elDropdownName = document.getElementById("dropdownFullName");
      if (elDropdownName) elDropdownName.textContent = fullName;

      const elDropdownEmail = document.getElementById("dropdownEmail");
      if (elDropdownEmail) elDropdownEmail.textContent = state.user.email || "";

      const elInstName = document.getElementById("topbarInstitutionName");
      if (elInstName && state.user.institution_name) {
        elInstName.textContent = state.user.institution_name;
      }

      if (dropdownAdminLink) {
        dropdownAdminLink.classList.toggle(
          "hidden",
          state.user.role !== "ADMIN" && !state.user.is_staff
        );
      }

      if (isTeacherOrAdmin) {
        switchTab("tabDashboard");
      } else {
        switchTab("tabStudentExams");
      }
    } else {
      if (loginCard) loginCard.classList.remove("hidden");
      applyRoleNavVisibility();
      if (userProfileMenu) userProfileMenu.classList.add("hidden");
      document.querySelectorAll(".view-panel").forEach((p) => p.classList.add("hidden"));
    }
  } catch (err) {
    console.error("renderAuthState failed", err);
    applyRoleNavVisibility();
  }
}

async function initApp() {
  setupGlobalEventListeners();
  loadClassesForSignup();

  if (state.accessToken) {
    applyRoleNavVisibility();
    try {
      const res = await authFetch(`${API_BASE}/auth/me/`);
      if (res.ok) {
        state.user = await res.json();
        localStorage.setItem("proctorlens_user", JSON.stringify(state.user));
      } else if (res.status === 401) {
        state.user = null;
        state.accessToken = null;
        state.refreshToken = null;
        localStorage.removeItem("proctorlens_access_token");
        localStorage.removeItem("proctorlens_refresh_token");
        localStorage.removeItem("proctorlens_user");
      }
    } catch (err) {
      // Keep the cached localStorage session so a network blip does not blank the sidebar.
    }
  }

  renderAuthState();
}
// Sign In Form Submission
const loginForm = document.getElementById("loginForm");
if (loginForm) {
  loginForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("loginBtn");
    btn.disabled = true;
    btn.textContent = "Signing In...";

    const username = document.getElementById("usernameInput").value.trim();
    const password = document.getElementById("passwordInput").value;

    try {
      const res = await fetch(`${API_BASE}/auth/login/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      const data = await res.json();

      if (res.ok) {
        state.accessToken = data.access;
        state.refreshToken = data.refresh;
        state.user = data.user;
        localStorage.setItem("proctorlens_access_token", data.access);
        localStorage.setItem("proctorlens_refresh_token", data.refresh);
        localStorage.setItem("proctorlens_user", JSON.stringify(data.user));

        showToast(`Welcome back, ${data.user.username}!`, "success");
        renderAuthState();
      } else {
        showToast(formatApiError(data, "Invalid credentials."), "error");
      }
    } catch (err) {
      showToast("Network error during login. Please check server.", "error");
    } finally {
      btn.disabled = false;
      btn.textContent = "Sign In";
    }
  });
}

// Sign Up Tab Switcher
const authTabLogin = document.getElementById("authTabLogin");
const authTabSignup = document.getElementById("authTabSignup");
const authLoginPane = document.getElementById("authLoginPane");
const authSignupPane = document.getElementById("authSignupPane");

if (authTabLogin && authTabSignup) {
  authTabLogin.addEventListener("click", () => {
    authTabLogin.classList.add("active");
    authTabSignup.classList.remove("active");
    authLoginPane.classList.remove("hidden");
    authSignupPane.classList.add("hidden");
  });

  authTabSignup.addEventListener("click", () => {
    authTabSignup.classList.add("active");
    authTabLogin.classList.remove("active");
    authSignupPane.classList.remove("hidden");
    authLoginPane.classList.add("hidden");
    loadClassesForSignup();
  });
}

// Sign Up Role Selector (Student vs. Teacher)
const roleBtnStudent = document.getElementById("roleBtnStudent");
const roleBtnTeacher = document.getElementById("roleBtnTeacher");
const signupRoleInput = document.getElementById("signupRole");
const signupStudentIdGroup = document.getElementById("signupStudentIdGroup");
const signupClassBatchGroup = document.getElementById("signupClassBatchGroup");

function setSignupRole(role) {
  signupRoleInput.value = role;
  roleBtnStudent.classList.toggle("active", role === "STUDENT");
  roleBtnTeacher.classList.toggle("active", role === "TEACHER");
  signupStudentIdGroup.classList.toggle("hidden", role !== "STUDENT");
  signupClassBatchGroup.classList.toggle("hidden", role !== "STUDENT");
}

if (roleBtnStudent && roleBtnTeacher) {
  roleBtnStudent.addEventListener("click", () => setSignupRole("STUDENT"));
  roleBtnTeacher.addEventListener("click", () => setSignupRole("TEACHER"));
}

// Populate Class Batches for Signup
// Populate Class Batches across ALL dropdowns in the platform
async function loadClassesForSignup() {
  const signupSelect = document.getElementById("signupClassBatch");
  const sessionSelect = document.getElementById("sessionBatchSelect");
  const editSelect = document.getElementById("editStudentBatchSelect");
  const publishSelect = document.getElementById("publishClassSelect");
  const filterSelect = document.getElementById("studentsBatchFilter");

  try {
    const res = await fetch(`${API_BASE}/classes/`);
    if (res.ok) {
      const data = await res.json();
      const batches = data.results || data || [];

      // 1. Signup & Session Batch Dropdowns
      let defaultOpts = '<option value="">-- Select Class / Batch --</option>';
      batches.forEach((b) => {
        defaultOpts += `<option value="${b.id}">${escapeHtml(b.name)} (${b.academic_year || "Current"})</option>`;
      });

      if (signupSelect) signupSelect.innerHTML = defaultOpts;
      if (sessionSelect) sessionSelect.innerHTML = defaultOpts;
      if (publishSelect) publishSelect.innerHTML = defaultOpts;

      // 2. Teacher Filter Dropdown (Students Tab)
      if (filterSelect) {
        let filterOpts = '<option value="">All Class Batches</option>';
        batches.forEach((b) => {
          filterOpts += `<option value="${b.id}">${escapeHtml(b.name)}</option>`;
        });
        filterSelect.innerHTML = filterOpts;
      }

      // 3. Edit Student Batch Dropdown
      if (editSelect) {
        let editOpts = '<option value="">-- No Class Batch Assigned --</option>';
        batches.forEach((b) => {
          editOpts += `<option value="${b.id}">${escapeHtml(b.name)}</option>`;
        });
        editSelect.innerHTML = editOpts;
      }
    }
  } catch (err) {
    console.error("Error loading class batches:", err);
  }
}

// Sign Up Form Submission
const signupForm = document.getElementById("signupForm");
if (signupForm) {
  signupForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("signupBtn");
    btn.disabled = true;
    btn.textContent = "Creating Account...";

    const errBox = document.getElementById("signupErrorBox");
    errBox.classList.add("hidden");

    const payload = {
      username: document.getElementById("signupUsername").value.trim(),
      email: document.getElementById("signupEmail").value.trim(),
      first_name: document.getElementById("signupFirstName").value.trim(),
      last_name: document.getElementById("signupLastName").value.trim(),
      role: signupRoleInput.value,
      password: document.getElementById("signupPassword").value,
    };

    if (payload.role === "STUDENT") {
      const studentId = document.getElementById("signupStudentId").value.trim();
      const batchId = document.getElementById("signupClassBatch").value;
      if (studentId) payload.student_id = studentId;
      if (batchId) payload.class_batch = parseInt(batchId, 10);
    }

    try {
      const res = await fetch(`${API_BASE}/auth/register/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();

      if (res.ok) {
        showToast("Account created successfully! Logging you in...", "success");
        // Auto-login with the new credentials
        const loginRes = await fetch(`${API_BASE}/auth/login/`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ username: payload.username, password: payload.password }),
        });
        if (loginRes.ok) {
          const loginData = await loginRes.json();
          state.accessToken = loginData.access;
          state.refreshToken = loginData.refresh;
          state.user = loginData.user;
          localStorage.setItem("proctorlens_access_token", loginData.access);
          localStorage.setItem("proctorlens_refresh_token", loginData.refresh);
          localStorage.setItem("proctorlens_user", JSON.stringify(loginData.user));
          renderAuthState();
        }
      } else {
        errBox.textContent = formatApiError(data, "Registration failed.");
        errBox.classList.remove("hidden");
      }
    } catch (err) {
      errBox.textContent = "Network error during registration.";
      errBox.classList.remove("hidden");
    } finally {
      btn.disabled = false;
      btn.textContent = "Create Account";
    }
  });
}

function logout() {
  // Tear down any live-exam runtime before clearing the session.
  state.isProctoringActive = false;
  state.activeAttemptId = null;
  state.attemptSubmitted = false;
  state.attemptDeadline = null;
  if (state.activeAttemptTimerInterval) {
    clearInterval(state.activeAttemptTimerInterval);
    state.activeAttemptTimerInterval = null;
  }
  if (state.mediaStream || state.mediaRecorder) {
    stopWebmChunkRecording();
  }
  updateFullscreenReentryUI();
  exitExamFullscreen();

  state.accessToken = null;
  state.refreshToken = null;
  state.user = null;
  localStorage.removeItem("proctorlens_access_token");
  localStorage.removeItem("proctorlens_refresh_token");
  localStorage.removeItem("proctorlens_user");
  showToast("You have been signed out.", "info");
  renderAuthState();
}

// ==========================================
// View 1: Teacher Dashboard Overview Logic
// ==========================================

async function loadDashboardHome() {
  try {
    // 1. Fetch Exams
    const examsRes = await authFetch(`${API_BASE}/exams/`);
    let exams = [];
    let totalExams = 0;
    if (examsRes.ok) {
      const data = await examsRes.json();
      exams = data.results || data || [];
      totalExams = typeof data.count === "number" ? data.count : exams.length;
      state.cachedExams = exams;
    }

    // 2. Fetch Students
    const studentsRes = await authFetch(`${API_BASE}/auth/students/`);
    let students = [];
    let totalStudents = 0;
    if (studentsRes.ok) {
      const data = await studentsRes.json();
      students = data.results || data || [];
      totalStudents = typeof data.count === "number" ? data.count : students.length;
      state.cachedStudents = students;
    }

    // Compute Metrics
    const drafts = exams.filter(e => e.status === "DRAFT").length;
    const liveExams = exams.filter(e => e.computed_status === "LIVE").length;

    document.getElementById("dashTotalExams").textContent = totalExams;
    document.getElementById("dashDraftExams").textContent = `${drafts} Drafts`;
    document.getElementById("dashLiveExams").textContent = liveExams;
    document.getElementById("dashTotalStudents").textContent = totalStudents;

    // Active & Scheduled Exams Quick List
    const activeContainer = document.getElementById("dashActiveExamsList");
    const activeOrUpcoming = exams.filter(e => e.computed_status === "LIVE" || e.computed_status === "SCHEDULED" || e.status === "PUBLISHED");

    if (activeOrUpcoming.length === 0) {
      activeContainer.innerHTML = '<div class="empty-state">No live or scheduled exams right now. Click "+ Create New Exam" to schedule one.</div>';
    } else {
      activeContainer.innerHTML = "";
      activeOrUpcoming.slice(0, 5).forEach((exam) => {
        const item = document.createElement("div");
        item.className = "exam-item-card";
        item.style.padding = "14px";
        item.innerHTML = `
          <div class="exam-item-header">
            <div>
              <strong style="font-size:0.95rem;">${escapeHtml(exam.title)}</strong>
              <div style="font-size:0.75rem;color:var(--text-muted);margin-top:2px;">Window: ${formatKolkataDisplay(exam.starts_at)} → ${formatKolkataDisplay(exam.ends_at)}</div>
            </div>
            <span class="status-tag ${(exam.computed_status || exam.status || '').toLowerCase()}">${exam.computed_status || exam.status}</span>
          </div>
          <div style="display:flex;gap:8px;margin-top:10px;">
            <button type="button" class="btn btn-secondary btn-sm" onclick="openExamInBuilder(${exam.id})">Edit in Builder</button>
            <button type="button" class="btn btn-primary btn-sm" onclick="openExamAnalyticsModal(${exam.id})">Results & Analytics</button>
          </div>
        `;
        activeContainer.appendChild(item);
      });
    }

    // Recent Activity Feed
    const feedContainer = document.getElementById("dashActivityFeed");
    const recRes = await authFetch(`${API_BASE}/teacher/recordings/`);
    let recordings = [];
    if (recRes.ok) {
      const recData = await recRes.json();
      recordings = recData.results || recData || [];
    }

    if (recordings.length === 0) {
      feedContainer.innerHTML = '<div class="empty-state">No student exam activity recorded yet.</div>';
    } else {
      feedContainer.innerHTML = "";
      recordings.slice(0, 5).forEach((rec) => {
        const item = document.createElement("div");
        item.style.cssText = "display:flex;justify-content:space-between;align-items:center;padding:10px 12px;background:var(--bg-subtle);border-radius:6px;font-size:0.85rem;";
        const isFlagged = rec.violation_count > 0;
        item.innerHTML = `
          <div>
            <strong>${escapeHtml(rec.student_name || rec.student_username)}</strong> submitted attempt for <em>${escapeHtml(rec.exam_id ? 'Exam #' + rec.exam_id : 'Exam')}</em>
            <div style="font-size:0.75rem;color:var(--text-muted);">${formatKolkataDisplay(rec.submitted_at || rec.started_at)}</div>
          </div>
          <div style="text-align:right;">
            <span class="badge-status-chip ${isFlagged ? 'badge-suspicious' : 'badge-reviewed'}">${isFlagged ? rec.violation_count + ' Violations' : 'Clear'}</span>
          </div>
        `;
        feedContainer.appendChild(item);
      });
    }

  } catch (err) {}
}

const btnDashboardCreateExam = document.getElementById("btnDashboardCreateExam");
if (btnDashboardCreateExam) {
  btnDashboardCreateExam.addEventListener("click", () => openCreateExamModal());
}
const btnViewAllExams = document.getElementById("btnViewAllExams");
if (btnViewAllExams) {
  btnViewAllExams.addEventListener("click", () => switchTab("tabExams"));
}

// ==========================================
// View 2: Teacher Exams Management Logic
// ==========================================

let activeExamFilter = "";
let examSearchQuery = "";

const examsSearchInput = document.getElementById("examsSearchInput");
if (examsSearchInput) {
  examsSearchInput.addEventListener("input", (e) => {
    examSearchQuery = e.target.value.toLowerCase().trim();
    filterAndRenderExamsList();
  });
}

document.querySelectorAll("#tabExams .filter-pill").forEach((pill) => {
  pill.addEventListener("click", () => {
    document.querySelectorAll("#tabExams .filter-pill").forEach((p) => p.classList.remove("active"));
    pill.classList.add("active");
    activeExamFilter = pill.dataset.filter;
    loadExamsList();
  });
});

async function loadExamsList() {
  const container = document.getElementById("examsListContainer");
  container.innerHTML = '<div class="empty-state">Loading exams...</div>';

  let url = `${API_BASE}/exams/`;
  if (activeExamFilter) url += `?status=${activeExamFilter}`;

  try {
    const res = await authFetch(url);
    if (!res.ok) {
      container.innerHTML = '<div class="empty-state text-danger">Failed to load exams.</div>';
      return;
    }
    const data = await res.json();
    state.cachedExams = data.results || data || [];
    filterAndRenderExamsList();
  } catch (err) {
    container.innerHTML = '<div class="empty-state text-danger">Network error loading exams.</div>';
  }
}

function filterAndRenderExamsList() {
  const container = document.getElementById("examsListContainer");
  let filtered = state.cachedExams;

  if (examSearchQuery) {
    filtered = filtered.filter(e => (e.title || "").toLowerCase().includes(examSearchQuery));
  }

  if (filtered.length === 0) {
    container.innerHTML = '<div class="empty-state">No exams found matching your filter.</div>';
    return;
  }

  container.innerHTML = "";
  filtered.forEach((exam) => {
    const card = document.createElement("div");
    card.className = "exam-item-card";

    const statusClass = (exam.computed_status || exam.status || "draft").toLowerCase();
    card.innerHTML = `
      <div class="exam-item-header">
        <div>
          <h3 class="exam-item-title">${escapeHtml(exam.title)}</h3>
          <p style="font-size:0.84rem;color:var(--text-muted);margin-top:2px;">${escapeHtml(exam.description || "No description provided.")}</p>
        </div>
        <span class="status-tag ${statusClass}">${exam.computed_status || exam.status}</span>
      </div>

      <div class="exam-meta-row">
        <span>⏱ Duration: <strong>${exam.duration_minutes} mins</strong> • Marks: <strong>${exam.total_marks || 0}</strong> (Pass: ${exam.passing_marks || 0})</span>
        <span>❓ Questions: <strong>${exam.question_count || 0}</strong></span>
        <span>📅 Window: <strong>${formatKolkataDisplay(exam.starts_at)} → ${formatKolkataDisplay(exam.ends_at)}</strong></span>
      </div>

      <div class="exam-actions-row">
        <button type="button" class="btn btn-primary btn-sm btn-edit-builder" data-id="${exam.id}">Edit in Builder</button>
        <button type="button" class="btn btn-secondary btn-sm btn-analytics-results" data-id="${exam.id}">📊 Analytics & Results</button>
        <button type="button" class="btn btn-outline btn-sm btn-preview-exam" data-id="${exam.id}">👁 Preview</button>
        ${
          exam.status === "DRAFT"
            ? `<button type="button" class="btn btn-secondary btn-sm btn-publish-modal" data-id="${exam.id}">🚀 Publish</button>`
            : `<button type="button" class="btn btn-outline btn-sm btn-unpublish" data-id="${exam.id}">Unpublish</button>`
        }
        <button type="button" class="btn btn-danger-outline btn-sm btn-delete-exam" data-id="${exam.id}">Delete</button>
      </div>
    `;
    container.appendChild(card);
  });

  container.querySelectorAll(".btn-edit-builder").forEach((b) =>
    b.addEventListener("click", () => openExamInBuilder(b.dataset.id))
  );
  container.querySelectorAll(".btn-analytics-results").forEach((b) =>
    b.addEventListener("click", () => openExamAnalyticsModal(b.dataset.id))
  );
  container.querySelectorAll(".btn-preview-exam").forEach((b) =>
    b.addEventListener("click", () => startExamPreview(b.dataset.id))
  );
  container.querySelectorAll(".btn-publish-modal").forEach((b) =>
    b.addEventListener("click", () => openPublishModalForExam(b.dataset.id))
  );
  container.querySelectorAll(".btn-unpublish").forEach((b) =>
    b.addEventListener("click", () => unpublishExam(b.dataset.id))
  );
  container.querySelectorAll(".btn-delete-exam").forEach((b) =>
    b.addEventListener("click", () => deleteExam(b.dataset.id))
  );
}

// ==========================================
// View 3: Teacher Students Management Logic
// ==========================================

let studentSearchQuery = "";
let studentBatchFilterVal = "";

async function loadTeacherStudentsList() {
  const tbody = document.getElementById("teacherStudentsTableBody");
  tbody.innerHTML = '<tr><td colspan="6" class="text-center" style="padding:40px;color:var(--text-muted);">Loading registered students...</td></tr>';

  try {
    const res = await authFetch(`${API_BASE}/auth/students/`);
    if (!res.ok) {
      tbody.innerHTML = '<tr><td colspan="6" class="text-center text-danger" style="padding:30px;">Failed to load students list.</td></tr>';
      return;
    }
    const data = await res.json();
    state.cachedStudents = data.results || data || [];
    document.getElementById("totalStudentsCount").textContent =
      typeof data.count === "number" ? data.count : state.cachedStudents.length;

    // Populate batches filter
    await loadClassesForSignup();
    const batchSelect = document.getElementById("studentsBatchFilter");
    if (batchSelect && batchSelect.options.length <= 1) {
      const classesRes = await fetch(`${API_BASE}/classes/`);
      if (classesRes.ok) {
        const classes = await classesRes.json();
        const list = classes.results || classes || [];
        batchSelect.innerHTML = '<option value="">All Class Batches</option>' + list.map(b => `<option value="${b.id}">${escapeHtml(b.name)}</option>`).join("");
      }
    }

    filterAndRenderStudentsTable();
  } catch (err) {
    tbody.innerHTML = '<tr><td colspan="6" class="text-center text-danger" style="padding:30px;">Network error loading students.</td></tr>';
  }
}

function filterAndRenderStudentsTable() {
  const tbody = document.getElementById("teacherStudentsTableBody");
  let filtered = state.cachedStudents;

  if (studentSearchQuery) {
    filtered = filtered.filter(s => {
      const q = studentSearchQuery.toLowerCase();
      const profile = s.student_profile || {};
      return (s.username || "").toLowerCase().includes(q) ||
             (s.first_name || "").toLowerCase().includes(q) ||
             (s.last_name || "").toLowerCase().includes(q) ||
             (s.email || "").toLowerCase().includes(q) ||
             (profile.student_id || "").toLowerCase().includes(q);
    });
  }

  if (studentBatchFilterVal) {
    filtered = filtered.filter(s => {
      const profile = s.student_profile || {};
      return String(profile.class_batch) === String(studentBatchFilterVal);
    });
  }

  if (filtered.length === 0) {
    tbody.innerHTML = '<tr><td colspan="6" class="text-center" style="padding:40px;color:var(--text-muted);">No students found matching your criteria.</td></tr>';
    return;
  }

  tbody.innerHTML = "";
  filtered.forEach((st) => {
    const tr = document.createElement("tr");
    const profile = st.student_profile || {};
    const fullName = [st.first_name, st.last_name].filter(Boolean).join(" ") || st.username;
    const batchName = profile.class_batch_name || "—";
    const dateJoined = st.date_joined ? new Date(st.date_joined).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "—";

    tr.innerHTML = `
      <td>
        <strong>${escapeHtml(fullName)}</strong>
        <div style="font-size:0.75rem;color:var(--text-muted);">@${escapeHtml(st.username)}</div>
      </td>
      <td><strong>${escapeHtml(profile.student_id || "Not Assigned")}</strong></td>
      <td>${escapeHtml(st.email)}</td>
      <td><span class="badge-status-chip ${profile.class_batch ? 'badge-reviewed' : 'badge-pending'}">${escapeHtml(batchName)}</span></td>
      <td>${dateJoined}</td>
      <td style="text-align:right;">
        <button type="button" class="btn btn-secondary btn-sm btn-edit-student" data-id="${st.id}">
          Edit Batch / ID
        </button>
      </td>
    `;
    tbody.appendChild(tr);
  });

  tbody.querySelectorAll(".btn-edit-student").forEach((btn) => {
    btn.addEventListener("click", () => openEditStudentModal(btn.dataset.id));
  });
}

const studentsSearchInput = document.getElementById("studentsSearchInput");
if (studentsSearchInput) {
  studentsSearchInput.addEventListener("input", (e) => {
    studentSearchQuery = e.target.value.toLowerCase().trim();
    filterAndRenderStudentsTable();
  });
}

const studentsBatchFilter = document.getElementById("studentsBatchFilter");
if (studentsBatchFilter) {
  studentsBatchFilter.addEventListener("change", (e) => {
    studentBatchFilterVal = e.target.value;
    filterAndRenderStudentsTable();
  });
}

// Edit Student Modal
let editingStudentId = null;
const editStudentModal = document.getElementById("editStudentModal");
const editStudentForm = document.getElementById("editStudentForm");

function openEditStudentModal(studentId) {
  editingStudentId = studentId;
  const student = state.cachedStudents.find(s => String(s.id) === String(studentId));
  if (!student) return;

  const profile = student.student_profile || {};
  document.getElementById("editStudentUsername").value = student.username;
  document.getElementById("editStudentRollId").value = profile.student_id || "";
  document.getElementById("editStudentBatchSelect").value = profile.class_batch || "";

  document.getElementById("editStudentErrorBox").classList.add("hidden");
  editStudentModal.classList.remove("hidden");
}

document.getElementById("closeEditStudentModalBtn").addEventListener("click", () => editStudentModal.classList.add("hidden"));
document.getElementById("cancelEditStudentBtn").addEventListener("click", () => editStudentModal.classList.add("hidden"));

if (editStudentForm) {
  editStudentForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!editingStudentId) return;

    const btn = document.getElementById("saveEditStudentBtn");
    btn.disabled = true;
    btn.textContent = "Saving...";

    const batchVal = document.getElementById("editStudentBatchSelect").value;
    const payload = {
      student_id: document.getElementById("editStudentRollId").value.trim(),
      class_batch_id: batchVal ? parseInt(batchVal, 10) : null,
    };

    try {
      const res = await authFetch(`${API_BASE}/auth/students/${editingStudentId}/`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      const data = await res.json();

      if (res.ok) {
        showToast("Student profile updated successfully!", "success");
        editStudentModal.classList.add("hidden");
        loadTeacherStudentsList();
      } else {
        const errBox = document.getElementById("editStudentErrorBox");
        errBox.textContent = formatApiError(data, "Failed to update student profile.");
        errBox.classList.remove("hidden");
      }
    } catch (err) {
      showToast("Network error updating student profile.", "error");
    } finally {
      btn.disabled = false;
      btn.textContent = "Save Changes";
    }
  });
}

// ==========================================
// View 4: Teacher Analytics & Results Logic
// ==========================================

async function loadAnalyticsView() {
  const selector = document.getElementById("analyticsExamSelector");
  const emptyPrompt = document.getElementById("analyticsEmptyPrompt");
  const contentWrapper = document.getElementById("analyticsContentWrapper");

  // Load published exams into selector
  if (state.cachedExams.length === 0) {
    const res = await authFetch(`${API_BASE}/exams/`);
    if (res.ok) {
      const data = await res.json();
      state.cachedExams = data.results || data || [];
    }
  }

  selector.innerHTML = '<option value="">-- Select an Exam to Review --</option>' +
    state.cachedExams.map(e => `<option value="${e.id}">${escapeHtml(e.title)} (${e.computed_status || e.status})</option>`).join("");

  if (state.currentAnalyticsExamId) {
    selector.value = state.currentAnalyticsExamId;
    loadExamAnalyticsInsideView(state.currentAnalyticsExamId);
  } else {
    emptyPrompt.classList.remove("hidden");
    contentWrapper.classList.add("hidden");
  }
}

document.getElementById("analyticsExamSelector").addEventListener("change", (e) => {
  const examId = e.target.value;
  if (examId) {
    state.currentAnalyticsExamId = examId;
    loadExamAnalyticsInsideView(examId);
  } else {
    document.getElementById("analyticsEmptyPrompt").classList.remove("hidden");
    document.getElementById("analyticsContentWrapper").classList.add("hidden");
  }
});

async function loadExamAnalyticsInsideView(examId) {
  const emptyPrompt = document.getElementById("analyticsEmptyPrompt");
  const contentWrapper = document.getElementById("analyticsContentWrapper");
  emptyPrompt.classList.add("hidden");
  contentWrapper.classList.remove("hidden");
  contentWrapper.innerHTML = '<div class="empty-state">Loading exam statistics and student scores...</div>';

  try {
    const [statsRes, attemptsRes] = await Promise.all([
      authFetch(`${API_BASE}/exams/${examId}/analytics/`),
      authFetch(`${API_BASE}/exams/${examId}/attempts/`),
    ]);

    if (!statsRes.ok || !attemptsRes.ok) {
      contentWrapper.innerHTML = '<div class="empty-state text-danger">Failed to load analytics for this exam.</div>';
      return;
    }

    const stats = await statsRes.json();
    const attemptsData = await attemptsRes.json();
    const attempts = attemptsData.results || attemptsData || [];

    contentWrapper.innerHTML = `
      <div class="metrics-grid" style="margin-bottom:24px;">
        <div class="metric-card">
          <span class="metric-title">TOTAL ASSIGNED</span>
          <strong class="metric-value">${stats.total_assigned_students}</strong>
          <span class="metric-sub">${stats.not_attempted_count} Not Attempted</span>
        </div>
        <div class="metric-card">
          <span class="metric-title">COMPLETED SUBMISSIONS</span>
          <strong class="metric-value">${stats.completed_count}</strong>
          <span class="metric-sub">${stats.in_progress_count} In Progress</span>
        </div>
        <div class="metric-card">
          <span class="metric-title">AVERAGE SCORE</span>
          <strong class="metric-value">${Number(stats.average_score || 0).toFixed(2)}</strong>
          <span class="metric-sub">High: ${Number(stats.highest_score || 0).toFixed(2)} / Low: ${Number(stats.lowest_score || 0).toFixed(2)}</span>
        </div>
        <div class="metric-card">
          <span class="metric-title">PASS RATE</span>
          <strong class="metric-value text-success">${stats.pass_percentage}%</strong>
          <span class="metric-sub">${stats.pass_count} Passed</span>
        </div>
        <div class="metric-card">
          <span class="metric-title">VIOLATIONS FLAGGED</span>
          <strong class="metric-value text-danger">${stats.total_violations}</strong>
          <span class="metric-sub">${stats.flagged_suspicious_count} Suspicious Attempts</span>
        </div>
      </div>

      <div class="card-panel">
        <div class="card-panel-header">
          <h3>Student Results & Proctoring Audits</h3>
          <button type="button" class="btn btn-secondary btn-sm" onclick="downloadExamCSVById(${examId})">
            📥 Download CSV Results
          </button>
        </div>

        <div class="table-responsive">
          <table class="data-table">
            <thead>
              <tr>
                <th>Student</th>
                <th>Roll / ID</th>
                <th>Class / Batch</th>
                <th>Status</th>
                <th>Score / Max</th>
                <th>Violations</th>
                <th>Review Status</th>
                <th style="text-align:right;">Action</th>
              </tr>
            </thead>
            <tbody>
              ${
                attempts.length === 0
                  ? '<tr><td colspan="8" class="text-center" style="padding:30px;color:var(--text-muted);">No attempts recorded for this exam yet.</td></tr>'
                  : attempts.map(att => `
                    <tr>
                      <td>
                        <strong>${escapeHtml(att.student_name || att.student_username)}</strong>
                        <div style="font-size:0.75rem;color:var(--text-muted);">${escapeHtml(att.student_email)}</div>
                      </td>
                      <td>${escapeHtml(att.roll_number || "—")}</td>
                      <td>${escapeHtml(att.class_batch_name || "—")}</td>
                      <td><span class="status-tag ${(att.status || '').toLowerCase()}">${att.status}</span></td>
                      <td><strong>${att.score !== null ? Number(att.score).toFixed(2) : '—'}</strong> / ${Number(att.max_marks).toFixed(2)}</td>
                      <td><span class="badge-violations-count">${att.violation_count || 0}</span></td>
                      <td><span class="badge-status-chip badge-${(att.reviewed_status || 'pending').toLowerCase()}">${att.reviewed_status || 'PENDING'}</span></td>
                      <td style="text-align:right;">
                        <button type="button" class="btn btn-secondary btn-sm" onclick="openAttemptReviewModal(${att.id})">
                          Review Attempt ${att.has_recording ? '📹' : ''}
                        </button>
                      </td>
                    </tr>
                  `).join('')
              }
            </tbody>
          </table>
        </div>
      </div>
    `;
  } catch (err) {
    contentWrapper.innerHTML = '<div class="empty-state text-danger">Error loading analytics.</div>';
  }
}

// Modal Analytics Opener (from Exam card)
const examResultsModal = document.getElementById("examResultsModal");
async function openExamAnalyticsModal(examId) {
  state.currentAnalyticsExamId = examId;
  examResultsModal.classList.remove("hidden");

  // Reset fields
  document.getElementById("resultsSearchInput").value = "";
  document.getElementById("resultsStatusFilter").value = "";
  document.getElementById("resultsReviewFilter").value = "";
  document.getElementById("studentResultsTableBody").innerHTML = '<tr><td colspan="8" class="text-center" style="padding:30px;color:var(--text-muted);">Loading student results...</td></tr>';

  try {
    const [statsRes, attemptsRes] = await Promise.all([
      authFetch(`${API_BASE}/exams/${examId}/analytics/`),
      authFetch(`${API_BASE}/exams/${examId}/attempts/`),
    ]);

    if (statsRes.ok) {
      const stats = await statsRes.json();
      document.getElementById("analyticsModalTitle").textContent = `${stats.exam_title} — Results & Analytics`;
      document.getElementById("metricAssigned").textContent = stats.total_assigned_students;
      document.getElementById("metricNotAttempted").textContent = `${stats.not_attempted_count} Not Attempted`;
      document.getElementById("metricCompleted").textContent = stats.completed_count;
      document.getElementById("metricInProgress").textContent = `${stats.in_progress_count} In Progress`;
      document.getElementById("metricAvgScore").textContent = Number(stats.average_score || 0).toFixed(2);
      document.getElementById("metricScoreRange").textContent = `High: ${Number(stats.highest_score || 0).toFixed(2)} / Low: ${Number(stats.lowest_score || 0).toFixed(2)}`;
      document.getElementById("metricPassRate").textContent = `${stats.pass_percentage}%`;
      document.getElementById("metricPassCount").textContent = `${stats.pass_count} / ${stats.completed_count} Passed`;
      document.getElementById("metricViolations").textContent = stats.total_violations;
      document.getElementById("metricSuspicious").textContent = `${stats.flagged_suspicious_count} Flagged Suspicious`;
    }

    if (attemptsRes.ok) {
      const attData = await attemptsRes.json();
      state.cachedAttempts = attData.results || attData || [];
      renderModalAttemptsTable(state.cachedAttempts);
    }
  } catch (err) {
    showToast("Error loading analytics data.", "error");
  }
}

function renderModalAttemptsTable(attempts) {
  const tbody = document.getElementById("studentResultsTableBody");
  if (!attempts || attempts.length === 0) {
    tbody.innerHTML = '<tr><td colspan="8" class="text-center" style="padding:30px;color:var(--text-muted);">No student attempts recorded for this exam yet.</td></tr>';
    return;
  }

  tbody.innerHTML = "";
  attempts.forEach((att) => {
    const tr = document.createElement("tr");
    const scoreDisplay = att.score !== null ? `${Number(att.score).toFixed(2)} / ${Number(att.max_marks).toFixed(2)}` : "—";
    const passIndicator = att.passed === true ? " <span style='color:var(--success);font-weight:600;'>✓</span>" : att.passed === false ? " <span style='color:var(--danger);font-weight:600;'>✗</span>" : "";

    tr.innerHTML = `
      <td>
        <strong>${escapeHtml(att.student_name || att.student_username)}</strong>
        <div style="font-size:0.75rem;color:var(--text-muted);">${escapeHtml(att.student_email)}</div>
      </td>
      <td>${escapeHtml(att.roll_number || "—")}</td>
      <td>${escapeHtml(att.class_batch_name || "—")}</td>
      <td><span class="status-tag ${(att.status || '').toLowerCase()}">${att.status}</span></td>
      <td><strong>${scoreDisplay}</strong>${passIndicator}</td>
      <td><span class="badge-violations-count">${att.violation_count || 0}</span></td>
      <td><span class="badge-status-chip badge-${(att.reviewed_status || 'pending').toLowerCase()}">${att.reviewed_status || "PENDING"}</span></td>
      <td style="text-align:right;">
        <button type="button" class="btn btn-secondary btn-sm btn-open-modal-review" data-attempt-id="${att.id}">
          Review ${att.has_recording ? '📹' : ''}
        </button>
      </td>
    `;
    tbody.appendChild(tr);
  });

  tbody.querySelectorAll(".btn-open-modal-review").forEach((btn) => {
    btn.addEventListener("click", () => openAttemptReviewModal(btn.dataset.attemptId));
  });
}

document.getElementById("closeExamResultsBtn").addEventListener("click", () => examResultsModal.classList.add("hidden"));
document.getElementById("closeExamResultsBottomBtn").addEventListener("click", () => examResultsModal.classList.add("hidden"));

// CSV Download Handlers
async function downloadExamCSVById(examId) {
  try {
    const res = await authFetch(`${API_BASE}/exams/${examId}/export-csv/`);
    if (!res.ok) {
      showToast("Failed to export results CSV.", "error");
      return;
    }
    const blob = await res.blob();
    const url = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `proctorlens_exam_${examId}_results.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.URL.revokeObjectURL(url);
    showToast("CSV downloaded successfully!", "success");
  } catch (err) {
    showToast("Error downloading CSV file.", "error");
  }
}

document.getElementById("btnExportCSV").addEventListener("click", () => {
  if (state.currentAnalyticsExamId) downloadExamCSVById(state.currentAnalyticsExamId);
});

// ==========================================
// View 5: Teacher Recordings Management
// ==========================================

async function loadTeacherRecordingsList() {
  const tbody = document.getElementById("recordingsTableBody");
  tbody.innerHTML = '<tr><td colspan="7" class="text-center" style="padding:40px;color:var(--text-muted);">Loading webcam recordings...</td></tr>';

  try {
    const filter = document.getElementById("recordingsReviewFilter").value;
    let url = `${API_BASE}/teacher/recordings/`;
    if (filter) url += `?reviewed_status=${filter}`;

    const res = await authFetch(url);
    if (!res.ok) {
      tbody.innerHTML = '<tr><td colspan="7" class="text-center text-danger" style="padding:30px;">Failed to load recordings.</td></tr>';
      return;
    }
    const data = await res.json();
    const list = data.results || data || [];

    if (list.length === 0) {
      tbody.innerHTML = '<tr><td colspan="7" class="text-center" style="padding:40px;color:var(--text-muted);">No student webcam recordings uploaded yet.</td></tr>';
      return;
    }

    tbody.innerHTML = "";
    list.forEach((rec) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>
          <strong>${escapeHtml(rec.student_name || rec.student_username)}</strong>
          <div style="font-size:0.75rem;color:var(--text-muted);">Roll: ${escapeHtml(rec.roll_number || 'N/A')}</div>
        </td>
        <td>Exam #${rec.exam_id}</td>
        <td>Attempt #${rec.attempt_number}</td>
        <td><span class="badge-chunk">${rec.chunk_count || 1} Chunks</span></td>
        <td><span class="badge-violations-count">${rec.violation_count || 0}</span></td>
        <td><span class="badge-status-chip badge-${(rec.reviewed_status || 'pending').toLowerCase()}">${rec.reviewed_status || 'PENDING'}</span></td>
        <td style="text-align:right;">
          <button type="button" class="btn btn-primary btn-sm btn-watch-recording" data-attempt-id="${rec.id}">
            Audit Recording 📹
          </button>
        </td>
      `;
      tbody.appendChild(tr);
    });

    tbody.querySelectorAll(".btn-watch-recording").forEach((btn) => {
      btn.addEventListener("click", () => openAttemptReviewModal(btn.dataset.attemptId));
    });

  } catch (err) {
    tbody.innerHTML = '<tr><td colspan="7" class="text-center text-danger" style="padding:30px;">Network error loading recordings.</td></tr>';
  }
}

document.getElementById("recordingsReviewFilter").addEventListener("change", loadTeacherRecordingsList);

// ==========================================
// Modal: Attempt Deep Review & Video Player
// ==========================================

const attemptReviewModal = document.getElementById("attemptReviewModal");
const reviewVideoPlayer = document.getElementById("reviewVideoPlayer");
const videoNoStreamNotice = document.getElementById("videoNoStreamNotice");
const chunkPlaylistContainer = document.getElementById("chunkPlaylistContainer");
const currentChunkIndicator = document.getElementById("currentChunkIndicator");
const proctorTimelineList = document.getElementById("proctorTimelineList");
const timelineViolationsCount = document.getElementById("timelineViolationsCount");
const reviewAnswersList = document.getElementById("reviewAnswersList");

async function openAttemptReviewModal(attemptId) {
  state.currentReviewAttemptId = attemptId;
  attemptReviewModal.classList.remove("hidden");
  reviewVideoPlayer.pause();
  reviewVideoPlayer.src = "";

  try {
    const res = await authFetch(`${API_BASE}/teacher/attempts/${attemptId}/review/`);
    if (!res.ok) {
      showToast("Failed to load attempt review data.", "error");
      attemptReviewModal.classList.add("hidden");
      return;
    }
    const data = await res.json();
    state.currentReviewData = data;
    renderAttemptReviewModal(data);
  } catch (err) {
    showToast("Network error loading review.", "error");
  }
}

function renderAttemptReviewModal(data) {
  const att = data.attempt;
  document.getElementById("reviewModalTitle").textContent = `Attempt Review — ${att.student_name || att.student_username}`;
  document.getElementById("reviewStudentName").textContent = att.student_name || att.student_username;
  document.getElementById("reviewStudentMeta").textContent = `${att.student_username} • Roll: ${att.roll_number || "N/A"} • Class: ${att.class_batch_name || "N/A"}`;

  document.getElementById("reviewScoreVal").textContent = att.score !== null ? Number(att.score).toFixed(2) : "0.00";
  document.getElementById("reviewMaxMarks").textContent = `/ ${Number(att.max_marks).toFixed(2)}`;

  const passBadge = document.getElementById("reviewPassBadge");
  if (att.passed) {
    passBadge.textContent = "PASSED";
    passBadge.className = "badge-status-chip badge-reviewed";
  } else if (att.score !== null) {
    passBadge.textContent = "FAILED";
    passBadge.className = "badge-status-chip badge-suspicious";
  } else {
    passBadge.textContent = att.status;
    passBadge.className = "badge-status-chip badge-pending";
  }

  updateReviewMetaStatusDisplay(att.reviewed_status, att.reviewed_by_name);

  // 1. Video Chunks Player
  state.currentChunksList = (data.recording && data.recording.chunks) || [];
  chunkPlaylistContainer.innerHTML = "";
  if (state.currentChunksList.length > 0) {
    reviewVideoPlayer.classList.remove("hidden");
    videoNoStreamNotice.classList.add("hidden");

    state.currentChunksList.forEach((chunk, idx) => {
      const pill = document.createElement("button");
      pill.type = "button";
      pill.className = `chunk-pill ${idx === 0 ? "active" : ""}`;
      pill.textContent = `Clip ${chunk.sequence} (${((chunk.size_bytes || 0) / 1024).toFixed(0)} KB)`;
      pill.addEventListener("click", () => playVideoChunk(idx));
      chunkPlaylistContainer.appendChild(pill);
    });

    playVideoChunk(0);
  } else {
    reviewVideoPlayer.classList.add("hidden");
    videoNoStreamNotice.classList.remove("hidden");
    currentChunkIndicator.textContent = "No Video Recorded";
  }

  // 2. Timeline
  const events = data.proctor_events || [];
  timelineViolationsCount.textContent = `${events.length} Events`;
  proctorTimelineList.innerHTML = "";

  if (events.length === 0) {
    proctorTimelineList.innerHTML = '<div style="padding:14px;color:var(--text-muted);font-size:0.84rem;text-align:center;">No security violations detected.</div>';
  } else {
    events.forEach((ev) => {
      const item = document.createElement("div");
      const sevClass = (ev.severity || "warning").toLowerCase();
      item.className = `timeline-item ${sevClass}`;

      const timeStr = formatKolkataDisplay(ev.occurred_at || ev.created_at);
      item.innerHTML = `
        <span class="timeline-time">${timeStr}</span>
        <div>
          <span class="timeline-type">${escapeHtml(ev.event_type)}</span>
          <span style="font-size:0.75rem;color:var(--text-muted);margin-left:6px;">[${ev.severity}]</span>
          ${ev.details && Object.keys(ev.details).length > 0 ? `<div style="font-size:0.75rem;color:#777;margin-top:2px;">${escapeHtml(JSON.stringify(ev.details))}</div>` : ""}
        </div>
      `;
      proctorTimelineList.appendChild(item);
    });
  }

  // 3. Question-by-Question Answers Sheet
  const answers = data.answer_key || [];
  reviewAnswersList.innerHTML = "";
  if (answers.length === 0) {
    reviewAnswersList.innerHTML = '<div style="padding:16px;color:var(--text-muted);font-size:0.86rem;">No answers recorded for this attempt.</div>';
  } else {
    answers.forEach((ans, idx) => {
      const card = document.createElement("div");
      let statusClass = "status-skipped";
      let statusBadge = "SKIPPED";
      if (ans.is_correct === true) {
        statusClass = "status-correct";
        statusBadge = `CORRECT (+${ans.awarded_marks || ans.marks})`;
      } else if (ans.is_correct === false) {
        statusClass = "status-wrong";
        statusBadge = `WRONG (-${ans.negative_marks || 0})`;
      }

      let optionsRows = "";
      if (ans.options && ans.options.length > 0) {
        optionsRows = ans.options
          .map((opt) => {
            const isCorrect = opt.id === ans.correct_option_id;
            const isSelected = opt.id === ans.selected_option_id;
            let optClass = "ak-opt-row";
            let tag = "";
            if (isCorrect) {
              optClass += " is-correct-opt";
              tag = '<span style="font-size:0.75rem;font-weight:600;">✓ Correct Key</span>';
            }
            if (isSelected && !isCorrect) {
              optClass += " is-selected-wrong";
              tag = '<span style="font-size:0.75rem;font-weight:600;">✗ Selected by Student</span>';
            } else if (isSelected && isCorrect) {
              tag = '<span style="font-size:0.75rem;font-weight:600;">✓ Student Selected (Correct)</span>';
            }
            return `<div class="${optClass}"><span>${escapeHtml(opt.text)}</span>${tag}</div>`;
          })
          .join("");
      }

      card.className = `answer-key-card ${statusClass}`;
      card.innerHTML = `
        <div class="ak-q-header">
          <span style="font-size:0.82rem;font-weight:600;color:var(--text-muted);">Question ${idx + 1}</span>
          <span class="ak-badge ${statusBadge.toLowerCase().includes('correct') ? 'correct' : statusBadge.toLowerCase().includes('wrong') ? 'wrong' : 'skipped'}">
            ${statusBadge}
          </span>
        </div>
        <div class="ak-q-text">${escapeHtml(ans.question_text)}</div>
        <div class="ak-options-list">${optionsRows}</div>
      `;
      reviewAnswersList.appendChild(card);
    });
  }
}

function playVideoChunk(index) {
  if (!state.currentChunksList || state.currentChunksList.length === 0 || index >= state.currentChunksList.length) return;
  state.currentChunkIndex = index;
  const chunk = state.currentChunksList[index];

  chunkPlaylistContainer.querySelectorAll(".chunk-pill").forEach((pill, idx) => {
    pill.classList.toggle("active", idx === index);
  });

  currentChunkIndicator.textContent = `Clip ${chunk.sequence} of ${state.currentChunksList.length}`;

  reviewVideoPlayer.pause();
  reviewVideoPlayer.src = ""; // Force DOM release
  reviewVideoPlayer.src = chunk.file_url;
  reviewVideoPlayer.load();

  reviewVideoPlayer.play().catch((err) => {
    console.warn("Playback requires user interaction or codec loading:", err);
  });
}

reviewVideoPlayer.addEventListener("ended", () => {
  if (state.currentChunkIndex + 1 < state.currentChunksList.length) {
    playVideoChunk(state.currentChunkIndex + 1);
  }
});

async function updateAttemptReviewStatus(newStatus) {
  if (!state.currentReviewAttemptId) return;
  try {
    const res = await authFetch(`${API_BASE}/teacher/attempts/${state.currentReviewAttemptId}/review/`, {
      method: "PATCH",
      body: JSON.stringify({ reviewed_status: newStatus }),
    });
    if (!res.ok) {
      showToast("Failed to update review status.", "error");
      return;
    }
    const data = await res.json();
    showToast(`Attempt updated to: ${newStatus}`, "success");
    updateReviewMetaStatusDisplay(newStatus, data.reviewed_by);
    if (state.currentAnalyticsExamId) {
      loadExamAnalyticsInsideView(state.currentAnalyticsExamId);
    }
    // If modal results list is open, refresh that too
    const resultsModal = document.getElementById("examResultsModal");
    if (resultsModal && !resultsModal.classList.contains("hidden") && state.currentAnalyticsExamId) {
      openExamAnalyticsModal(state.currentAnalyticsExamId);
    }
    // If on recordings tab, refresh recordings list
    const recordingsTab = document.getElementById("tabRecordings");
    if (recordingsTab && !recordingsTab.classList.contains("hidden")) {
      loadTeacherRecordingsList();
    }
  } catch (err) {
    showToast("Network error updating review status.", "error");
  }
}


function closeReviewModalAndRefresh() {
  reviewVideoPlayer.pause();
  reviewVideoPlayer.src = "";
  attemptReviewModal.classList.add("hidden");

  // Re-fetch current analytics view to reflect updated review badges
  if (state.currentAnalyticsExamId) {
    loadExamAnalyticsInsideView(state.currentAnalyticsExamId);
  }
}

document.getElementById("closeAttemptReviewBtn").addEventListener("click", closeReviewModalAndRefresh);
document.getElementById("closeAttemptReviewBottomBtn").addEventListener("click", closeReviewModalAndRefresh);
function updateReviewMetaStatusDisplay(status, reviewer) {
  const metaText = document.getElementById("reviewMetaStatusText");
  const reviewerStr = reviewer ? `by ${reviewer}` : "";
  metaText.textContent = `Status: ${status || "PENDING"} ${reviewerStr}`;
}

document.getElementById("btnMarkReviewed").addEventListener("click", () => updateAttemptReviewStatus("REVIEWED"));
document.getElementById("btnMarkSuspicious").addEventListener("click", () => updateAttemptReviewStatus("SUSPICIOUS"));
document.getElementById("btnMarkPending").addEventListener("click", () => updateAttemptReviewStatus("PENDING"));

// ==========================================
// View 6: Teacher Exam Builder & Questions Logic
// ==========================================

const createExamModal = document.getElementById("createExamModal");
const createExamForm = document.getElementById("createExamForm");

function openCreateExamModal() {
  const sched = getDefaultKolkataSchedule();
  document.getElementById("createExamStartsAt").value = sched.startVal;
  document.getElementById("createExamEndsAt").value = sched.endVal;
  document.getElementById("createExamErrorBox").classList.add("hidden");
  createExamModal.classList.remove("hidden");
}

document.getElementById("openCreateExamModalBtn").addEventListener("click", openCreateExamModal);
document.getElementById("closeCreateExamModalBtn").addEventListener("click", () => createExamModal.classList.add("hidden"));
document.getElementById("cancelCreateExamBtn").addEventListener("click", () => createExamModal.classList.add("hidden"));

if (createExamForm) {
  createExamForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("confirmCreateExamBtn");
    btn.disabled = true;
    btn.textContent = "Creating...";

    const errBox = document.getElementById("createExamErrorBox");
    errBox.classList.add("hidden");

    const payload = {
      title: document.getElementById("createExamTitle").value.trim(),
      description: document.getElementById("createExamDesc").value.trim(),
      duration_minutes: parseInt(document.getElementById("createExamDuration").value, 10),
      starts_at: fromKolkataInputValue(document.getElementById("createExamStartsAt").value),
      ends_at: fromKolkataInputValue(document.getElementById("createExamEndsAt").value),
    };

    try {
      const res = await authFetch(`${API_BASE}/exams/`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      const data = await res.json();

      if (res.ok) {
        showToast("Draft exam created!", "success");
        createExamModal.classList.add("hidden");
        openExamInBuilder(data.id);
      } else {
        errBox.textContent = formatApiError(data, "Could not create exam.");
        errBox.classList.remove("hidden");
      }
    } catch (err) {
      errBox.textContent = "Network error creating exam.";
      errBox.classList.remove("hidden");
    } finally {
      btn.disabled = false;
      btn.textContent = "Create Draft Exam";
    }
  });
}

async function openExamInBuilder(examId) {
  switchTab("tabBuilder");
  try {
    const res = await authFetch(`${API_BASE}/exams/${examId}/`);
    if (!res.ok) {
      showToast("Failed to load exam in builder.", "error");
      return;
    }
    const exam = await res.json();
    state.currentExam = exam;

    document.getElementById("builderExamStatus").textContent = exam.computed_status || exam.status;
    document.getElementById("builderExamTitle").value = exam.title;
    document.getElementById("builderExamDesc").value = exam.description || "";
    document.getElementById("builderExamInstructions").value = exam.instructions || "";

    document.getElementById("settingDuration").value = exam.duration_minutes;
    document.getElementById("settingPassingMarks").value = exam.passing_marks || 0;
    document.getElementById("settingStartsAt").value = toKolkataInputValue(exam.starts_at);
    document.getElementById("settingEndsAt").value = toKolkataInputValue(exam.ends_at);
    document.getElementById("settingMaxAttempts").value = exam.max_attempts || 1;
    document.getElementById("settingViolationLimit").value = exam.violation_limit || "";

    document.getElementById("settingCameraMandatory").checked = !!exam.camera_mandatory;
    document.getElementById("settingShuffleQuestions").checked = !!exam.shuffle_questions;
    document.getElementById("settingShuffleOptions").checked = !!exam.shuffle_options;
    document.getElementById("settingShowResults").checked = !!exam.show_results_immediately;
    document.getElementById("settingShowAnswerKey").checked = !!exam.show_answer_key;

    renderBuilderQuestions(exam.questions || []);
  } catch (err) {
    showToast("Network error opening builder.", "error");
  }
}

document.getElementById("backToExamsBtn").addEventListener("click", () => switchTab("tabExams"));

// Save Settings Button
document.getElementById("saveExamSettingsBtn").addEventListener("click", async () => {
  if (!state.currentExam) return;
  const btn = document.getElementById("saveExamSettingsBtn");
  const statusMsg = document.getElementById("settingsSaveStatus");
  btn.disabled = true;
  statusMsg.textContent = "Saving...";

  const payload = {
    title: document.getElementById("builderExamTitle").value.trim(),
    description: document.getElementById("builderExamDesc").value.trim(),
    instructions: document.getElementById("builderExamInstructions").value.trim(),
    duration_minutes: parseInt(document.getElementById("settingDuration").value, 10),
    passing_marks: parseFloat(document.getElementById("settingPassingMarks").value) || 0,
    starts_at: fromKolkataInputValue(document.getElementById("settingStartsAt").value),
    ends_at: fromKolkataInputValue(document.getElementById("settingEndsAt").value),
    max_attempts: parseInt(document.getElementById("settingMaxAttempts").value, 10) || 1,
    camera_mandatory: document.getElementById("settingCameraMandatory").checked,
    shuffle_questions: document.getElementById("settingShuffleQuestions").checked,
    shuffle_options: document.getElementById("settingShuffleOptions").checked,
    show_results_immediately: document.getElementById("settingShowResults").checked,
    show_answer_key: document.getElementById("settingShowAnswerKey").checked,
  };

  const limitVal = document.getElementById("settingViolationLimit").value;
  payload.violation_limit = limitVal ? parseInt(limitVal, 10) : null;

  try {
    const res = await authFetch(`${API_BASE}/exams/${state.currentExam.id}/`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (res.ok) {
      state.currentExam = data;
      statusMsg.textContent = "Saved ✓";
      showToast("Exam settings saved!", "success");
      setTimeout(() => (statusMsg.textContent = ""), 3000);
    } else {
      statusMsg.textContent = formatApiError(data, "Save failed.");
    }
  } catch (err) {
    statusMsg.textContent = "Network error.";
  } finally {
    btn.disabled = false;
  }
});

// Render Questions in Builder (Google Forms-like Interactive Form Cards)
function renderBuilderQuestions(questions) {
  const container = document.getElementById("builderQuestionsList");
  document.getElementById("builderQuestionCount").textContent = questions.length;

  let totalMarks = 0;
  questions.forEach((q) => { totalMarks += parseFloat(q.marks || 0); });
  document.getElementById("builderTotalMarks").textContent = totalMarks.toFixed(2);

  if (questions.length === 0) {
    container.innerHTML = '<div class="empty-state">No questions added yet. Click "+ Add MCQ Question" below to add a question!</div>';
    return;
  }

  container.innerHTML = "";
  questions.forEach((q, index) => {
    const card = document.createElement("div");
    card.className = "question-card";
    card.dataset.id = q.id;

    let optionsHtml = "";
    (q.options || []).forEach((opt, optIdx) => {
      optionsHtml += `
        <div class="option-builder-row" data-opt-id="${opt.id || ''}">
          <label class="radio-correct-label" title="Mark as correct answer">
            <input type="radio" name="correct_opt_${q.id}" ${opt.is_correct ? "checked" : ""}>
          </label>
          <input type="text" class="option-text-input" value="${escapeHtml(opt.text)}" placeholder="Option ${optIdx + 1}">
          <button type="button" class="btn-remove-opt" title="Remove option">&times;</button>
        </div>
      `;
    });

    card.innerHTML = `
      <div class="question-card-top">
        <div style="display:flex;align-items:center;gap:8px;">
          <span class="question-num-pill">Q${index + 1}</span>
          <div class="question-reorder-btns">
            <button type="button" class="btn-icon-tiny btn-q-up" title="Move Up">▲</button>
            <button type="button" class="btn-icon-tiny btn-q-down" title="Move Down">▼</button>
          </div>
        </div>
        <div class="question-marks-config">
          <label>Marks: <input type="number" class="q-marks-input" min="0" step="0.5" value="${q.marks}"></label>
          <label>Neg Marks: <input type="number" class="q-neg-input" min="0" step="0.5" value="${q.negative_marks || 0}"></label>
        </div>
      </div>

      <input type="text" class="question-text-input" value="${escapeHtml(q.text)}" placeholder="Question prompt (e.g. What is the unit of power?)">

      <div class="options-builder-list">
        ${optionsHtml}
      </div>

      <button type="button" class="btn-add-option">+ Add Option</button>

      <div class="question-card-footer">
        <button type="button" class="btn btn-primary btn-sm btn-save-q">Save Question</button>
        <button type="button" class="btn btn-secondary btn-sm btn-dup-q" title="Duplicate">📋 Duplicate</button>
        <button type="button" class="btn btn-danger-outline btn-sm btn-del-q" title="Delete">🗑 Delete</button>
      </div>
    `;

    attachQuestionCardListeners(card, q, index, questions.length);
    container.appendChild(card);
  });
}

function attachQuestionCardListeners(card, q, index, totalQuestions) {
  const optionsContainer = card.querySelector(".options-builder-list");

  // 1. Add Option Button (2 to 6 options)
  card.querySelector(".btn-add-option").addEventListener("click", () => {
    const count = optionsContainer.querySelectorAll(".option-builder-row").length;
    if (count >= 6) {
      showToast("Maximum 6 options allowed per MCQ question.", "error");
      return;
    }
    const row = document.createElement("div");
    row.className = "option-builder-row";
    row.innerHTML = `
      <label class="radio-correct-label" title="Mark as correct answer">
        <input type="radio" name="correct_opt_${q.id}">
      </label>
      <input type="text" class="option-text-input" placeholder="Option ${count + 1}">
      <button type="button" class="btn-remove-opt" title="Remove option">&times;</button>
    `;
    row.querySelector(".btn-remove-opt").addEventListener("click", () => {
      const rows = optionsContainer.querySelectorAll(".option-builder-row");
      if (rows.length <= 2) {
        showToast("An MCQ question must have at least 2 options.", "error");
        return;
      }
      row.remove();
    });
    optionsContainer.appendChild(row);
  });

  // 2. Remove Option Buttons
  optionsContainer.querySelectorAll(".btn-remove-opt").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      const rows = optionsContainer.querySelectorAll(".option-builder-row");
      if (rows.length <= 2) {
        showToast("An MCQ question must have at least 2 options.", "error");
        return;
      }
      e.target.closest(".option-builder-row").remove();
    });
  });

  // 3. Save Question Button
  card.querySelector(".btn-save-q").addEventListener("click", async () => {
    const saveBtn = card.querySelector(".btn-save-q");
    saveBtn.disabled = true;
    saveBtn.textContent = "Saving...";

    const text = card.querySelector(".question-text-input").value.trim();
    const marks = parseFloat(card.querySelector(".q-marks-input").value) || 1;
    const negative_marks = parseFloat(card.querySelector(".q-neg-input").value) || 0;

    const optRows = optionsContainer.querySelectorAll(".option-builder-row");
    if (optRows.length < 2 || optRows.length > 6) {
      showToast("A question must have between 2 and 6 options.", "error");
      saveBtn.disabled = false;
      saveBtn.textContent = "Save Question";
      return;
    }

    const options = [];
    let hasCorrect = false;
    optRows.forEach((r, idx) => {
      const optText = r.querySelector(".option-text-input").value.trim();
      const isCorrect = r.querySelector("input[type=radio]").checked;
      if (isCorrect) hasCorrect = true;
      const optId = r.dataset.optId ? parseInt(r.dataset.optId, 10) : undefined;
      options.push({ id: optId, text: optText, is_correct: isCorrect, order: idx + 1 });
    });

    if (!hasCorrect) {
      showToast("Please select exactly one option as the correct answer.", "error");
      saveBtn.disabled = false;
      saveBtn.textContent = "Save Question";
      return;
    }

    try {
      const res = await authFetch(`${API_BASE}/questions/${q.id}/`, {
        method: "PATCH",
        body: JSON.stringify({ text, marks, negative_marks, options }),
      });
      if (res.ok) {
        showToast("Question saved successfully!", "success");
        openExamInBuilder(state.currentExam.id);
      } else {
        const err = await res.json();
        showToast(formatApiError(err, "Error saving question."), "error");
        saveBtn.disabled = false;
        saveBtn.textContent = "Save Question";
      }
    } catch (err) {
      showToast("Network error saving question.", "error");
      saveBtn.disabled = false;
      saveBtn.textContent = "Save Question";
    }
  });

  // 4. Duplicate Question Button
  card.querySelector(".btn-dup-q").addEventListener("click", async () => {
    try {
      const res = await authFetch(`${API_BASE}/questions/${q.id}/duplicate/`, { method: "POST" });
      if (res.ok) {
        showToast("Question duplicated!", "success");
        openExamInBuilder(state.currentExam.id);
      }
    } catch (err) {
      showToast("Error duplicating question.", "error");
    }
  });

  // 5. Delete Question Button
  card.querySelector(".btn-del-q").addEventListener("click", async () => {
    if (!confirm("Are you sure you want to delete this question?")) return;
    try {
      const res = await authFetch(`${API_BASE}/questions/${q.id}/`, { method: "DELETE" });
      if (res.ok) {
        showToast("Question deleted.", "info");
        openExamInBuilder(state.currentExam.id);
      } else {
        const err = await res.json();
        showToast(formatApiError(err, "Cannot delete question."), "error");
      }
    } catch (err) {
      showToast("Error deleting question.", "error");
    }
  });

  // 6. Move Up / Down
  card.querySelector(".btn-q-up").addEventListener("click", () => moveQuestion(index, index - 1));
  card.querySelector(".btn-q-down").addEventListener("click", () => moveQuestion(index, index + 1));
}

// Reorder Questions
async function moveQuestion(fromIdx, toIdx) {
  const questions = (state.currentExam && state.currentExam.questions) || [];
  if (toIdx < 0 || toIdx >= questions.length) return;

  const temp = questions[fromIdx];
  questions[fromIdx] = questions[toIdx];
  questions[toIdx] = temp;

  const orderPayload = questions.map((q, idx) => ({ id: q.id, order: idx + 1 }));

  try {
    const res = await authFetch(`${API_BASE}/exams/${state.currentExam.id}/questions/reorder/`, {
      method: "POST",
      body: JSON.stringify({ question_orders: orderPayload }),
    });
    if (res.ok) {
      openExamInBuilder(state.currentExam.id);
    }
  } catch (err) {}
}

// Add Question Handler (Directly adds a new MCQ form card without browser popups)
document.getElementById("addQuestionBtn").addEventListener("click", async () => {
  if (!state.currentExam) return;
  const examId = state.currentExam.id;

  const defaultQuestion = {
    text: "Enter question prompt here...",
    marks: 1.0,
    negative_marks: 0.0,
    options: [
      { text: "Option A", is_correct: true, order: 1 },
      { text: "Option B", is_correct: false, order: 2 },
      { text: "Option C", is_correct: false, order: 3 },
      { text: "Option D", is_correct: false, order: 4 },
    ],
  };

  try {
    const res = await authFetch(`${API_BASE}/exams/${examId}/questions/`, {
      method: "POST",
      body: JSON.stringify(defaultQuestion),
    });
    if (res.ok) {
      showToast("New MCQ question added! Customize the options below.", "success");
      openExamInBuilder(examId);
    } else {
      const err = await res.json();
      showToast(formatApiError(err, "Failed to add question."), "error");
    }
  } catch (err) {
    showToast("Network error adding question.", "error");
  }
});


async function duplicateQuestion(qId) {
  try {
    const res = await authFetch(`${API_BASE}/questions/${qId}/duplicate/`, { method: "POST" });
    if (res.ok) {
      showToast("Question duplicated!", "success");
      openExamInBuilder(state.currentExam.id);
    }
  } catch (err) {}
}

async function deleteQuestion(qId) {
  if (!confirm("Are you sure you want to delete this question?")) return;
  try {
    const res = await authFetch(`${API_BASE}/questions/${qId}/`, { method: "DELETE" });
    if (res.ok) {
      showToast("Question deleted.", "info");
      openExamInBuilder(state.currentExam.id);
    }
  } catch (err) {}
}

// Publish Exam Modal Logic
const publishModal = document.getElementById("publishModal");
let publishingExamId = null;

async function openPublishModalForExam(examId) {
  publishingExamId = examId;
  const errorBox = document.getElementById("publishErrorBox");
  if (errorBox) errorBox.classList.add("hidden");
  await loadClassesForSignup();
  publishModal.classList.remove("hidden");
}

document.getElementById("openPublishModalBtn").addEventListener("click", () => {
  if (state.currentExam) openPublishModalForExam(state.currentExam.id);
});
document.getElementById("closePublishModalBtn").addEventListener("click", () => publishModal.classList.add("hidden"));
document.getElementById("cancelPublishBtn").addEventListener("click", () => publishModal.classList.add("hidden"));

document.getElementById("confirmPublishBtn").addEventListener("click", async () => {
  if (!publishingExamId) return;
  const batchId = document.getElementById("publishClassSelect").value;
  const payload = {};
  if (batchId) payload.class_batch_ids = [parseInt(batchId, 10)];

  try {
    const res = await authFetch(`${API_BASE}/exams/${publishingExamId}/publish/`, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    const data = await res.json();
    if (res.ok) {
      showToast("Exam published successfully!", "success");
      publishModal.classList.add("hidden");
      if (state.currentExam && state.currentExam.id === publishingExamId) {
        openExamInBuilder(publishingExamId);
      } else {
        loadExamsList();
      }
    } else {
      document.getElementById("publishErrorBox").textContent = formatApiError(data, "Publish failed.");
      document.getElementById("publishErrorBox").classList.remove("hidden");
    }
  } catch (err) {
    showToast("Network error publishing exam.", "error");
  }
});

async function unpublishExam(examId) {
  if (!confirm("Unpublish this exam back to DRAFT?")) return;
  try {
    const res = await authFetch(`${API_BASE}/exams/${examId}/unpublish/`, { method: "POST" });
    if (res.ok) {
      showToast("Exam reverted to Draft.", "info");
      loadExamsList();
    } else {
      const err = await res.json();
      showToast(formatApiError(err, "Cannot unpublish."), "error");
    }
  } catch (err) {}
}

async function deleteExam(examId) {
  if (!confirm("Are you sure you want to delete this exam?")) return;
  try {
    const res = await authFetch(`${API_BASE}/exams/${examId}/`, { method: "DELETE" });
    if (res.ok) {
      showToast("Exam deleted.", "info");
      loadExamsList();
    } else {
      const err = await res.json();
      showToast(formatApiError(err, "Cannot delete exam."), "error");
    }
  } catch (err) {}
}

// ==========================================
// View 7: Student Preview Mode Simulator
// ==========================================

async function startExamPreview(examId) {
  switchTab("tabPreview");
  const container = document.getElementById("previewContainer");
  container.innerHTML = '<div class="empty-state">Loading preview...</div>';

  try {
    const res = await authFetch(`${API_BASE}/exams/${examId}/preview/`);
    if (!res.ok) {
      container.innerHTML = '<div class="empty-state text-danger">Failed to load preview.</div>';
      return;
    }
    const data = await res.json();
    state.previewData = data;
    state.previewCurrentIndex = 0;
    renderPreviewQuestion();
  } catch (err) {
    container.innerHTML = '<div class="empty-state text-danger">Network error.</div>';
  }
}

document.getElementById("previewInBuilderBtn").addEventListener("click", () => {
  if (state.currentExam) startExamPreview(state.currentExam.id);
});
document.getElementById("exitPreviewBtn").addEventListener("click", () => {
  if (state.currentExam) switchTab("tabBuilder");
  else switchTab("tabExams");
});

function renderPreviewQuestion() {
  const container = document.getElementById("previewContainer");
  const questions = state.previewData.questions || [];

  if (questions.length === 0) {
    container.innerHTML = '<div class="empty-state">This exam has no questions yet.</div>';
    return;
  }

  const q = questions[state.previewCurrentIndex];
  const isLast = state.previewCurrentIndex === questions.length - 1;

  container.innerHTML = `
    <div class="card-panel" style="max-width:760px;margin:0 auto;">
      <div style="display:flex;justify-content:space-between;margin-bottom:12px;font-size:0.85rem;color:var(--text-muted);">
        <span>Question ${state.previewCurrentIndex + 1} of ${questions.length}</span>
        <span>Marks: ${q.marks}</span>
      </div>
      <h3 style="font-size:1.15rem;margin-bottom:16px;">${escapeHtml(q.text)}</h3>
      <div style="display:flex;flex-direction:column;gap:10px;margin-bottom:24px;">
        ${(q.options || []).map((opt) => `
          <label class="ak-opt-row" style="cursor:pointer;">
            <div style="display:flex;align-items:center;gap:10px;">
              <input type="radio" name="previewOpt" value="${opt.id}">
              <span>${escapeHtml(opt.text)}</span>
            </div>
          </label>
        `).join('')}
      </div>
      <div style="display:flex;justify-content:flex-end;">
        <button type="button" class="btn btn-primary" id="btnPreviewNext">
          ${isLast ? "Finish Preview" : "Next Question →"}
        </button>
      </div>
    </div>
  `;

  document.getElementById("btnPreviewNext").addEventListener("click", () => {
    if (!isLast) {
      state.previewCurrentIndex++;
      renderPreviewQuestion();
    } else {
      alert("Preview finished! No attempt data was saved.");
      switchTab("tabExams");
    }
  });
}

// ==========================================
// View 8 & 9: Student Live Exam & Proctoring
// ==========================================

let studentExamFilterVal = "ALL";

// Decides which filter tab an exam belongs to
// Decides which filter category tab an exam belongs to
function studentExamCategory(exam) {
  const status = (exam.computed_status || exam.status || "").toUpperCase();
  const used = exam.attempts_used || 0;
  const maxAttempts = exam.max_attempts || 1;

  // 1. Completed exams (by max attempts or window expiry)
  if (status === "COMPLETED" || used >= maxAttempts) {
    return "COMPLETED";
  }

  // 2. Active or live exam session
  if (exam.active_attempt_id || status === "LIVE") {
    return "LIVE";
  }

  // 3. Upcoming or scheduled exams
  if (status === "SCHEDULED" || status === "UPCOMING" || status === "PUBLISHED") {
    return "SCHEDULED";
  }

  return "SCHEDULED";
}

async function loadStudentExams() {
  const container = document.getElementById("studentExamsListContainer");
  const warning = document.getElementById("dashboardBatchWarning");
  if (container) {
    container.innerHTML = '<div class="empty-state">Loading your assigned examinations...</div>';
  }

  try {
    const meRes = await authFetch(`${API_BASE}/auth/me/`);
    if (meRes.ok) {
      const me = await meRes.json();
      state.user = me;
      localStorage.setItem("proctorlens_user", JSON.stringify(me));
      applyRoleNavVisibility();
      const profile = me.student_profile || {};
      if (warning) {
        warning.classList.toggle("hidden", !!profile.class_batch);
      }
    }

    const res = await authFetch(`${API_BASE}/student/exams/`);
    if (!res.ok) {
      if (container) {
        container.innerHTML = '<div class="empty-state text-danger">Failed to load examinations.</div>';
      }
      return;
    }
    const data = await res.json();
    state.cachedStudentExams = data.results || data || [];

    renderFilteredStudentExams();
  } catch (err) {
    if (container) {
      container.innerHTML = '<div class="empty-state text-danger">Network error loading examinations.</div>';
    }
  }
}

function renderFilteredStudentExams() {
  const container = document.getElementById("studentExamsListContainer");
  const allExams = state.cachedStudentExams || [];

  if (allExams.length === 0) {
    container.innerHTML = '<div class="empty-state">No exams assigned to you at this time. Check back later!</div>';
    return;
  }

  // Apply selected filter
  const exams = allExams.filter((e) => {
    if (!studentExamFilterVal || studentExamFilterVal === "ALL") return true;
    return studentExamCategory(e) === studentExamFilterVal;
  });

  if (exams.length === 0) {
    container.innerHTML = '<div class="empty-state">No exams found in this category.</div>';
    return;
  }

  container.innerHTML = "";
  exams.forEach((exam) => {
    const card = document.createElement("div");
    card.className = "exam-item-card";

    const status = exam.computed_status || "SCHEDULED";
    const statusClass = status.toLowerCase();

    const attemptsUsed = exam.attempts_used || 0;
    const activeAttemptId = exam.active_attempt_id || null;
    const canStart = status === "LIVE" && attemptsUsed < exam.max_attempts && !activeAttemptId;

    let actionBtn = "";
    if (activeAttemptId) {
      actionBtn = `<button type="button" class="btn btn-primary btn-sm btn-resume-exam" data-attempt-id="${activeAttemptId}">Resume Exam ⏱</button>`;
    } else if (canStart) {
      actionBtn = `<button type="button" class="btn btn-primary btn-sm btn-start-exam" data-id="${exam.id}">🚀 Start Live Exam</button>`;
    } else if (attemptsUsed >= exam.max_attempts) {
      actionBtn = `<span class="badge-status-chip badge-reviewed">Completed (${attemptsUsed}/${exam.max_attempts})</span>`;
    } else if (status === "COMPLETED") {
      actionBtn = `<span class="badge-status-chip">Window closed (not attempted)</span>`;
    } else {
      actionBtn = `<button type="button" class="btn btn-outline btn-sm" disabled>Window Not Open</button>`;
    }

    card.innerHTML = `
      <div class="exam-item-header">
        <div>
          <h3 class="exam-item-title">${escapeHtml(exam.title)}</h3>
          <p style="font-size:0.84rem;color:var(--text-muted);margin-top:2px;">${escapeHtml(exam.description || "Proctored Examination")}</p>
        </div>
        <span class="status-tag ${statusClass}">${status}</span>
      </div>

      <div class="exam-meta-row">
        <span>⏱ Duration: <strong>${exam.duration_minutes} mins</strong> • Total Marks: <strong>${exam.total_marks || 0}</strong></span>
        <span>📅 Window: <strong>${formatKolkataDisplay(exam.starts_at)} → ${formatKolkataDisplay(exam.ends_at)}</strong></span>
      </div>

      <div class="exam-actions-row">
        ${actionBtn}
      </div>
    `;
    container.appendChild(card);
  });

  container.querySelectorAll(".btn-start-exam").forEach(b =>
    b.addEventListener("click", () => promptSystemCheckForExam(b.dataset.id))
  );
  container.querySelectorAll(".btn-resume-exam").forEach(b =>
    b.addEventListener("click", () => resumeStudentExamAttempt(b.dataset.attemptId))
  );
}

// Make the filter buttons work
// Filter tab click listener
// Wire up student exams filter pills
document.querySelectorAll("#tabStudentExams .filter-pill").forEach((pill) => {
  pill.addEventListener("click", (e) => {
    // 1. Highlight active pill
    document.querySelectorAll("#tabStudentExams .filter-pill").forEach((p) => p.classList.remove("active"));
    const activePill = e.currentTarget;
    activePill.classList.add("active");

    // 2. Extract filter value checking both data attributes and text content
    const rawVal = (activePill.dataset.studentFilter || activePill.dataset.filter || activePill.textContent || "").toUpperCase().trim();

    if (rawVal.includes("LIVE")) {
      studentExamFilterVal = "LIVE";
    } else if (rawVal.includes("SCHEDULED") || rawVal.includes("UPCOMING")) {
      studentExamFilterVal = "SCHEDULED";
    } else if (rawVal.includes("COMPLETED")) {
      studentExamFilterVal = "COMPLETED";
    } else {
      studentExamFilterVal = "ALL";
    }

    // 3. Render immediately from cached state or refetch
    if (state.cachedStudentExams && state.cachedStudentExams.length > 0) {
      renderFilteredStudentExams();
    } else {
      loadStudentExams();
    }
  });
});

// Pre-Exam System Check Modal
const systemCheckModal = document.getElementById("systemCheckModal");
const systemCheckVideo = document.getElementById("systemCheckVideo");
const consentProctorCheckbox = document.getElementById("consentProctorCheckbox");
const btnConfirmStartExam = document.getElementById("btnConfirmStartExam");

function promptSystemCheckForExam(examId) {
  state.pendingStartExamId = examId;
  state.isCameraReady = false;
  systemCheckModal.classList.remove("hidden");
  consentProctorCheckbox.checked = false;
  btnConfirmStartExam.disabled = true;

  const cameraBadge = document.getElementById("checkCameraBadge");
  const cameraOverlay = document.getElementById("cameraStatusOverlay");
  document.getElementById("cameraStatusText").textContent = "Requesting Camera Access...";
  cameraOverlay.classList.remove("hidden");
  cameraBadge.className = "check-badge pending";
  cameraBadge.textContent = "Checking";
  document.getElementById("checkCameraSub").textContent = "Requesting camera & microphone access...";

  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    document.getElementById("cameraStatusText").textContent = "Camera API Unavailable";
    cameraBadge.className = "check-badge error";
    cameraBadge.textContent = "Unsupported";
    document.getElementById("checkCameraSub").textContent =
      "Camera access requires HTTPS or http://localhost.";
    showToast("Camera access requires a secure (HTTPS) or localhost origin.", "error");
    return;
  }

  // Release any stream left over from a previous attempt / cancelled system check.
  if (state.mediaStream) {
    state.mediaStream.getTracks().forEach((t) => t.stop());
    state.mediaStream = null;
  }

  navigator.mediaDevices.getUserMedia({ video: true, audio: true })
    .then((stream) => {
      state.mediaStream = stream;
      state.isCameraReady = true;
      systemCheckVideo.srcObject = stream;
      cameraOverlay.classList.add("hidden");
      cameraBadge.className = "check-badge ready";
      cameraBadge.textContent = "Active";
      document.getElementById("checkCameraSub").textContent = "Camera & microphone verified";
      updateStartButtonReady();
    })
    .catch((err) => {
      state.isCameraReady = false;
      const errName = (err && err.name) || "";
      let headline = "Camera Unavailable";
      let hint = "Allow camera and microphone access, then try again.";
      if (errName === "NotAllowedError" || errName === "SecurityError") {
        headline = "Camera Permission Denied";
        hint = "Your browser blocked the camera. Click the camera/lock icon in the address bar, allow access, then retry.";
      } else if (
        errName === "NotFoundError" ||
        errName === "DevicesNotFoundError" ||
        errName === "OverconstrainedError"
      ) {
        headline = "No Camera Detected";
        hint = "No webcam was found. Connect a camera (or enable the built-in one), then retry.";
      } else if (
        errName === "NotReadableError" ||
        errName === "TrackStartError" ||
        errName === "AbortError"
      ) {
        headline = "Camera Busy";
        hint = "Another app is using the camera. Close Zoom/Teams/Camera, then retry.";
      }

      document.getElementById("cameraStatusText").textContent = headline;
      cameraOverlay.classList.remove("hidden");
      cameraBadge.className = "check-badge error";
      cameraBadge.textContent = "Error";

      const sub = document.getElementById("checkCameraSub");
      sub.textContent = hint + " ";
      const retryBtn = document.createElement("button");
      retryBtn.type = "button";
      retryBtn.className = "btn btn-secondary btn-sm";
      retryBtn.style.marginLeft = "6px";
      retryBtn.textContent = "Retry Camera";
      retryBtn.addEventListener("click", () => {
        if (state.pendingStartExamId) promptSystemCheckForExam(state.pendingStartExamId);
      });
      sub.appendChild(retryBtn);

      updateStartButtonReady();
      showToast("Camera access is mandatory for this proctored exam.", "error");
    });
}

consentProctorCheckbox.addEventListener("change", updateStartButtonReady);
function updateStartButtonReady() {
  // Consent is the only gate. Camera state must never lock the student out of
  // starting the attempt — the live session re-requests the stream if needed.
  btnConfirmStartExam.disabled = !consentProctorCheckbox.checked;
}

document.getElementById("closeSystemCheckBtn").addEventListener("click", cancelSystemCheck);
document.getElementById("cancelSystemCheckBtn").addEventListener("click", cancelSystemCheck);

function cancelSystemCheck() {
  if (state.mediaStream) {
    state.mediaStream.getTracks().forEach(t => t.stop());
    state.mediaStream = null;
  }
  state.isCameraReady = false;
  systemCheckVideo.srcObject = null;
  btnConfirmStartExam.disabled = true;
  systemCheckModal.classList.add("hidden");
}

btnConfirmStartExam.addEventListener("click", async () => {
  if (!state.pendingStartExamId) return;
  if (!consentProctorCheckbox.checked) {
    showToast("Please accept the proctoring consent to begin.", "error");
    return;
  }

  // Best-effort fullscreen request while we still hold the user gesture.
  // requestExamFullscreen() swallows every failure (sync throw and rejection) and
  // surfaces a toast + the floating re-entry button instead of aborting the start.
  requestExamFullscreen();

  systemCheckModal.classList.add("hidden");
  await startStudentExamAttempt(state.pendingStartExamId);
});

// Start Exam Attempt
async function startStudentExamAttempt(examId) {
  try {
    const res = await authFetch(`${API_BASE}/student/exams/${examId}/start/`, { method: "POST" });
    const data = await res.json();

    if (!res.ok) {
      showToast(formatApiError(data, "Could not start exam."), "error");
      return;
    }

    // The server returns an already-finalized result when a previous attempt
    // expired between the dashboard load and the start click.
    if (data.result) {
      handleAttemptFinalized(data.result, true);
      return;
    }

    state.activeAttempt = data;
    enterLiveExamSession(data);
  } catch (err) {
    showToast("Network error starting exam.", "error");
  }
}

async function resumeStudentExamAttempt(attemptId) {
  enterLiveExamSession({ attempt_id: attemptId });
}

function resetLiveExamView() {
  const container = document.getElementById("liveQuestionContainer");
  const completedBox = document.getElementById("liveExamCompletedContainer");
  container.classList.remove("hidden");
  container.innerHTML = '<div class="empty-state">Loading your question...</div>';
  completedBox.classList.add("hidden");
  completedBox.innerHTML = "";
  const clock = document.getElementById("liveTimerClock");
  if (clock) {
    clock.textContent = "--:--";
    clock.classList.remove("urgent");
  }
}

function enterLiveExamSession(attemptData) {
  // `/student/exams/{id}/start/` serializes the Attempt with `id`,
  // while resume passes `attempt_id`. Normalize both.
  const attemptId = attemptData.attempt_id || attemptData.id;
  if (!attemptId) {
    showToast("Could not determine the attempt identifier.", "error");
    return;
  }

  state.activeAttemptId = attemptId;
  state.attemptSubmitted = false;
  state.isProctoringActive = true;
  state.chunkSequence = 1;

  resetLiveExamView();
  switchTab("tabStudentLiveExam");
  // The system-check preview shares the same stream; detach it to avoid double decoding.
  if (systemCheckVideo) systemCheckVideo.srcObject = null;

  // Kiosk mode. The click handler on "Begin Exam" already requested fullscreen while
  // it still held the user gesture; this covers resume/refresh paths too.
  requestExamFullscreen().then(() => updateFullscreenReentryUI());
  // Fallback: some browsers leave requestFullscreen() pending (no resolve/reject).
  // Show the helper after a short grace period; it hides itself if fullscreen is on.
  setTimeout(updateFullscreenReentryUI, 900);

  const titleEl = document.getElementById("liveExamTitle");
  if (titleEl) {
    const cached = (state.cachedStudentExams || []).find(
      (e) => String(e.id) === String(attemptData.exam)
    );
    titleEl.textContent =
      (cached && cached.title) || attemptData.exam_title || "Live Proctored Examination";
  }

  // Floating PIP Video
  const pipContainer = document.getElementById("webcamPipContainer");
  const pipVideo = document.getElementById("proctorWebcamVideo");
  pipContainer.classList.remove("hidden");

  // Start 10-second WebM chunk recording exactly once.
  if (state.mediaStream && state.mediaStream.active) {
    if (pipVideo) pipVideo.srcObject = state.mediaStream;
    watchCameraTrack(attemptId);
    startWebmChunkRecording(attemptId);
  } else if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    showToast("Camera API unavailable. Use HTTPS or http://localhost to enable proctoring.", "error");
    logProctorEvent(attemptId, "CAMERA_OFF", "CRITICAL", { reason: "media_devices_unavailable" });
  } else {
    navigator.mediaDevices.getUserMedia({ video: true, audio: true })
      .then((st) => {
        state.mediaStream = st;
        state.isCameraReady = true;
        if (pipVideo) pipVideo.srcObject = st;
        watchCameraTrack(attemptId);
        startWebmChunkRecording(attemptId);
      })
      .catch(() => {
        showToast("Warning: Camera access is required for proctoring.", "error");
        logProctorEvent(attemptId, "CAMERA_OFF", "CRITICAL", { reason: "camera_unavailable" });
      });
  }

  // Attach Anti-Cheating Event Listeners
  attachProctorSecurityListeners();

  // Fetch Current Question
  loadStudentCurrentQuestion(attemptId);
}
function getSupportedMimeType() {
  if (typeof MediaRecorder === "undefined" || !MediaRecorder.isTypeSupported) {
    return "video/webm";
  }
  const types = [
    "video/webm;codecs=vp8,opus",
    "video/webm;codecs=vp9,opus",
    "video/webm;codecs=h264,opus",
    "video/webm",
  ];
  for (const type of types) {
    if (MediaRecorder.isTypeSupported(type)) {
      return type;
    }
  }
  return "video/webm";
}
let recordingIntervalId = null;
let recordingSegmentTimer = null;

function startWebmChunkRecording(attemptId) {
  if (!state.mediaStream || !state.mediaStream.active) return;
  if (recordingIntervalId) return; // Already recording for this attempt.

  const mimeType = getSupportedMimeType();

  function startSegmentRecorder() {
    if (!state.mediaStream || !state.mediaStream.active || !state.isProctoringActive) return;

    try {
      state.mediaRecorder = new MediaRecorder(state.mediaStream, { mimeType });
      const currentSeq = state.chunkSequence++;

      state.mediaRecorder.ondataavailable = async (e) => {
        if (e.data && e.data.size > 0) {
          const formData = new FormData();
          formData.append("sequence", currentSeq);
          formData.append("chunk", e.data, `chunk_${attemptId}_${currentSeq}.webm`);

          try {
            await authFetch(`${API_BASE}/proctor/attempts/${attemptId}/chunks/`, {
              method: "POST",
              body: formData,
            });
          } catch (err) {
            console.error("Failed uploading chunk:", err);
          }
        }
      };

      // Record continuously for 10 seconds, then stop to emit a full WebM file
      state.mediaRecorder.start();
      const thisRecorder = state.mediaRecorder;
      recordingSegmentTimer = setTimeout(() => {
        if (thisRecorder && thisRecorder.state === "recording") {
          thisRecorder.stop();
        }
      }, 9800);

    } catch (err) {
      console.error("Error starting MediaRecorder:", err);
    }
  }

  // Record initial segment immediately
  startSegmentRecorder();

  // Trigger a new self-contained WebM segment every 10 seconds
  recordingIntervalId = setInterval(startSegmentRecorder, 10000);
}

// Stops the recorder only — keeps the camera stream alive.
function stopRecordingOnly() {
  if (recordingIntervalId) {
    clearInterval(recordingIntervalId);
    recordingIntervalId = null;
  }
  if (recordingSegmentTimer) {
    clearTimeout(recordingSegmentTimer);
    recordingSegmentTimer = null;
  }
  if (state.mediaRecorder) {
    try {
      if (state.mediaRecorder.state !== "inactive") {
        state.mediaRecorder.stop();
      }
    } catch (e) {}
    state.mediaRecorder = null;
  }
}

// Stops recording AND releases the camera (used on submit / logout).
function stopWebmChunkRecording() {
  stopRecordingOnly();
  if (state.mediaStream) {
    try {
      state.mediaStream.getTracks().forEach((track) => track.stop());
    } catch (e) {}
    state.mediaStream = null;
  }
  state.isCameraReady = false;
  const pipContainer = document.getElementById("webcamPipContainer");
  if (pipContainer) pipContainer.classList.add("hidden");
}

// ==========================================
// Anti-Cheating & Proctor Event Listeners
// ==========================================

let isProctorListenersAttached = false;

function isExamVisible() {
  const panel = document.getElementById("tabStudentLiveExam");
  return !!panel && !panel.classList.contains("hidden") && state.isProctoringActive;
}

// ==========================================
// Full-Screen Lockdown (Kiosk Mode)
// ==========================================

function getFullscreenElement() {
  return (
    document.fullscreenElement ||
    document.webkitFullscreenElement ||
    document.msFullscreenElement ||
    null
  );
}

// Best-effort fullscreen request. Never throws and never rejects: a browser that
// refuses the request (no user activation, site setting, unsupported) only gets a
// toast plus the floating "Re-enter Fullscreen" helper.
function requestExamFullscreen() {
  if (getFullscreenElement()) return Promise.resolve(true);

  const el = document.documentElement;
  const requestFn =
    el.requestFullscreen || el.webkitRequestFullscreen || el.msRequestFullscreen;

  if (typeof requestFn !== "function") {
    showToast(
      "This browser cannot enforce full-screen. Use Chrome or Edge for the proctored exam.",
      "warning"
    );
    updateFullscreenReentryUI();
    return Promise.resolve(false);
  }

  const onDenied = () => {
    showToast(
      "Full-screen was blocked. Allow full-screen for this site, then press “Re-enter Fullscreen”.",
      "error"
    );
    updateFullscreenReentryUI();
    return false;
  };

  try {
    const result = requestFn.call(el);
    if (result && typeof result.then === "function") {
      return result.then(() => true).catch(onDenied);
    }
    return Promise.resolve(true);
  } catch (err) {
    return Promise.resolve(onDenied());
  }
}

// Leaves fullscreen only for teardown (submit / logout) — never on tab switches,
// so the camera stream and recorder are left untouched.
function exitExamFullscreen() {
  if (!getFullscreenElement()) return;
  try {
    const exitFn = document.exitFullscreen || document.webkitExitFullscreen || document.msExitFullscreen;
    if (typeof exitFn === "function") {
      const result = exitFn.call(document);
      if (result && typeof result.catch === "function") result.catch(() => {});
    }
  } catch (e) {}
}

function updateFullscreenReentryUI() {
  const btn = document.getElementById("btnReenterFullscreen");
  if (!btn) return;
  const show =
    isExamVisible() && !state.attemptSubmitted && !getFullscreenElement();
  btn.classList.toggle("hidden", !show);
}

function describeShortcut(e) {
  const parts = [];
  if (e.ctrlKey) parts.push("Ctrl");
  if (e.metaKey) parts.push("Meta");
  if (e.altKey) parts.push("Alt");
  if (e.shiftKey) parts.push("Shift");
  const key = e.key && e.key.length === 1 ? e.key.toUpperCase() : e.key;
  if (key) parts.push(key);
  return parts.join("+") || "unknown";
}

const btnReenterFullscreen = document.getElementById("btnReenterFullscreen");
if (btnReenterFullscreen) {
  btnReenterFullscreen.addEventListener("click", () => {
    requestExamFullscreen().then(() => updateFullscreenReentryUI());
  });
}

let lastFullscreenExitLogAt = 0;

function attachProctorSecurityListeners() {
  if (isProctorListenersAttached) return;
  isProctorListenersAttached = true;

  // 1. Tab Visibility Change (Tab Switch)
  document.addEventListener("visibilitychange", () => {
    if (!isExamVisible()) return;
    if (document.hidden) {
      logProctorEvent(state.activeAttemptId, "TAB_SWITCH", "WARNING", { action: "tab_hidden" });
    } else {
      // Returned to tab: Ensure webcam stream and floating PIP box stay active
      ensureWebcamStreamActive(state.activeAttemptId);
    }
  });

  // 2. Window Blur (Focus Lost)
  window.addEventListener("blur", () => {
    // visibilitychange already covers tab switches; only log real focus loss.
    if (!isExamVisible() || document.hidden) return;
    logProctorEvent(state.activeAttemptId, "WINDOW_BLUR", "WARNING", { action: "window_blur" });
  });

  // 3. Context Menu (Right Click)
  document.addEventListener("contextmenu", (e) => {
    if (!isExamVisible()) return;
    e.preventDefault();
    logProctorEvent(state.activeAttemptId, "RIGHT_CLICK", "INFO", { action: "context_menu_blocked" });
  });

  // 4. Clipboard copy / cut / paste
  ["copy", "cut", "paste"].forEach((evtName) => {
    document.addEventListener(evtName, (e) => {
      if (!isExamVisible()) return;
      e.preventDefault();
      logProctorEvent(state.activeAttemptId, "CLIPBOARD_ACTION", "WARNING", { action: e.type });
    });
  });

  // 5. Disable text selection / drag inside the exam view
  ["selectstart", "dragstart"].forEach((evtName) => {
    document.addEventListener(evtName, (e) => {
      if (!isExamVisible()) return;
      e.preventDefault();
    });
  });

  // 6. High-risk keyboard shortcuts (DevTools, clipboard, print)
  document.addEventListener(
    "keydown",
    (e) => {
      if (!isExamVisible()) return;

      const key = (e.key || "").toLowerCase();
      const ctrl = e.ctrlKey || e.metaKey;
      const isFunctionKey = e.key === "F12" || e.keyCode === 123;

      const isDevTools =
        isFunctionKey ||
        (ctrl && e.shiftKey && (key === "i" || key === "j" || key === "c")) ||
        (ctrl && key === "u");
      const isClipboard = ctrl && (key === "c" || key === "v" || key === "x");
      const isPrint = ctrl && key === "p";

      if (!isDevTools && !isClipboard && !isPrint) return;

      e.preventDefault();
      e.stopPropagation();
      logProctorEvent(state.activeAttemptId, "KEYBOARD_SHORTCUT_BLOCKED", "WARNING", {
        action: describeShortcut(e),
      });
    },
    true
  );

  // 7. Fullscreen enforcement (standard + vendor-prefixed events)
  ["fullscreenchange", "webkitfullscreenchange", "msfullscreenchange"].forEach((evtName) => {
    document.addEventListener(evtName, () => {
      updateFullscreenReentryUI();
      if (!isExamVisible()) return;
      if (getFullscreenElement()) return;

      // Guard against browsers firing both the standard and prefixed event.
      const now = Date.now();
      if (now - lastFullscreenExitLogAt < 800) return;
      lastFullscreenExitLogAt = now;

      showToast(
        "Full-screen exited — please re-enter full-screen to continue the proctored exam.",
        "warning"
      );
      logProctorEvent(state.activeAttemptId, "FULLSCREEN_EXIT", "WARNING", {
        action: "exited_fullscreen",
      });
    });
  });

  // 8. Network loss
  window.addEventListener("offline", () => {
    if (!isExamVisible()) return;
    logProctorEvent(state.activeAttemptId, "NETWORK_DISCONNECT", "CRITICAL", { action: "offline" });
  });

  // 9. Warn before closing / refreshing mid-exam
  window.addEventListener("beforeunload", (e) => {
    if (!state.isProctoringActive) return;
    e.preventDefault();
    e.returnValue = "";
  });
}

function watchCameraTrack(attemptId) {
  if (!state.mediaStream) return;
  state.mediaStream.getVideoTracks().forEach((track) => {
    track.addEventListener("ended", () => {
      if (!state.isProctoringActive) return;
      showToast("Camera disconnected. Please reconnect immediately.", "error");
      logProctorEvent(attemptId, "CAMERA_OFF", "CRITICAL", { reason: "track_ended" });
      ensureWebcamStreamActive(attemptId);
    });
  });
}

function ensureWebcamStreamActive(attemptId) {
  if (!state.isProctoringActive) return;
  const id = attemptId || state.activeAttemptId;
  const pipContainer = document.getElementById("webcamPipContainer");
  const pipVideo = document.getElementById("proctorWebcamVideo");

  // Keep floating webcam container visible
  if (pipContainer) pipContainer.classList.remove("hidden");

  // If stream dropped or stopped, re-acquire and continue recording without resetting sequence
  if (!state.mediaStream || !state.mediaStream.active) {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) return;
    navigator.mediaDevices.getUserMedia({ video: true, audio: true })
      .then((stream) => {
        state.mediaStream = stream;
        state.isCameraReady = true;
        if (pipVideo) pipVideo.srcObject = stream;
        watchCameraTrack(id);
        if (!state.mediaRecorder || state.mediaRecorder.state === "inactive") {
          startWebmChunkRecording(id);
        }
      })
      .catch((err) => {
        console.warn("Could not re-acquire webcam stream:", err);
      });
  } else if (pipVideo && pipVideo.srcObject !== state.mediaStream) {
    pipVideo.srcObject = state.mediaStream;
  }
}

async function logProctorEvent(attemptId, eventType, severity, details = {}) {
  const id = attemptId || state.activeAttemptId;
  if (!id || state.attemptSubmitted) return;

  try {
    const res = await authFetch(`${API_BASE}/proctor/attempts/${id}/events/`, {
      method: "POST",
      body: JSON.stringify({
        event_type: eventType,
        severity: severity,
        details: details,
      }),
    });

    if (res.ok) {
      const data = await res.json();
      if (data.auto_submitted) {
        showToast("Maximum violation limit reached. Exam auto-submitted!", "error");
        
        // 1. Mark attempt submitted to block further requests
        state.attemptSubmitted = true;
        state.isProctoringActive = false;

        // 2. Clear countdown timer
        if (state.activeAttemptTimerInterval) {
          clearInterval(state.activeAttemptTimerInterval);
          state.activeAttemptTimerInterval = null;
        }

        // 3. Stop camera recording (using your project's function)
        stopWebmChunkRecording();

        // 4. Switch from question view to results screen
        await loadStudentAttemptResult(id, true);
      }
    }
  } catch (err) {
    console.error("Error logging proctor event:", err);
  }
}
let isQuestionLoading = false;

async function loadStudentCurrentQuestion(attemptId) {
  if (isQuestionLoading || state.attemptSubmitted) return;
  isQuestionLoading = true;

  const container = document.getElementById("liveQuestionContainer");

  // Ensure PIP container is visible when loading question
  ensureWebcamStreamActive(attemptId);

  try {
    const res = await authFetch(`${API_BASE}/student/attempts/${attemptId}/current-question/`);
    const data = await res.json();

    // The server auto-submits expired attempts and returns 200 with a `result` payload.
    if (data && data.auto_submitted && data.result) {
      handleAttemptFinalized(data.result, true);
      return;
    }

    // Already submitted (e.g. refresh after submitting): load the finalized results.
    if (!res.ok) {
      if (data && data.status && data.status !== "IN_PROGRESS") {
        await loadStudentAttemptResult(attemptId, data.status === "AUTO_SUBMITTED");
        return;
      }
      container.innerHTML = `<div class="empty-state text-danger">${formatApiError(data, "Could not load question.")}</div>`;
      return;
    }

    if (data.status === "SUBMITTED" || data.status === "AUTO_SUBMITTED") {
      await loadStudentAttemptResult(attemptId, data.status === "AUTO_SUBMITTED");
      return;
    }

    if (data.all_answered) {
      submitExamAttempt(attemptId, false);
      return;
    }

    if (data.question) {
      state.currentStudentQuestion = data.question;
      startLiveServerCountdown(data.time_remaining_seconds, attemptId);
      renderStudentLiveQuestion(data, attemptId);
    } else {
      // Fallback re-fetch if payload is momentarily empty
      setTimeout(() => {
        if (!state.attemptSubmitted) loadStudentCurrentQuestion(attemptId);
      }, 800);
    }
  } catch (err) {
    container.innerHTML = '<div class="empty-state text-danger">Network connection error. Re-trying...</div>';
    setTimeout(() => {
      if (!state.attemptSubmitted) loadStudentCurrentQuestion(attemptId);
    }, 2500);
  } finally {
    isQuestionLoading = false;
  }
}

// Fetch the finalized result payload (used when resuming a submitted attempt).
async function loadStudentAttemptResult(attemptId, isAutoSubmit = false) {
  try {
    const res = await authFetch(`${API_BASE}/student/attempts/${attemptId}/results/`);
    const data = await res.json();
    if (res.ok) {
      handleAttemptFinalized(data, isAutoSubmit || data.status === "AUTO_SUBMITTED");
    } else {
      handleAttemptFinalized({ status: "SUBMITTED" }, isAutoSubmit);
    }
  } catch (err) {
    handleAttemptFinalized({ status: "SUBMITTED" }, isAutoSubmit);
  }
}

function startLiveServerCountdown(remainingSeconds, attemptId) {
  if (state.activeAttemptTimerInterval) clearInterval(state.activeAttemptTimerInterval);

  const clock = document.getElementById("liveTimerClock");
  const total = Number(remainingSeconds);
  // Anchor to a local deadline so background-tab throttling cannot make the
  // client clock drift away from the server-authoritative end time.
  state.attemptDeadline = Date.now() + (Number.isFinite(total) && total > 0 ? total : 0) * 1000;

  function update() {
    const seconds = Math.max(0, Math.round((state.attemptDeadline - Date.now()) / 1000));
    const mins = Math.floor(seconds / 60);
    const secs = seconds % 60;
    clock.textContent = `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
    clock.classList.toggle("urgent", seconds <= 120);

    if (seconds <= 0) {
      clearInterval(state.activeAttemptTimerInterval);
      state.activeAttemptTimerInterval = null;
      showToast("Time expired! Submitting your exam...", "error");
      submitExamAttempt(attemptId, true);
    }
  }

  update();
  state.activeAttemptTimerInterval = setInterval(update, 1000);
}

function renderStudentLiveQuestion(data, attemptId) {
  const container = document.getElementById("liveQuestionContainer");
  const q = data.question;
  // Backend field is `is_last_question` (older payloads used `is_last`).
  const isLast = !!(data.is_last_question || data.is_last);
  const previouslySelected = data.selected_option_id;

  container.innerHTML = `
    <div class="card-panel live-question-card" style="max-width:780px;margin:20px auto;">
      <div style="display:flex;justify-content:space-between;margin-bottom:12px;font-size:0.84rem;color:var(--text-muted);">
        <span>Question ${data.current_question_order} of ${data.total_questions}</span>
        <span>Marks: <strong>${q.marks}</strong></span>
      </div>

      <h3 style="font-size:1.2rem;margin-bottom:16px;">${escapeHtml(q.text)}</h3>

      <div style="display:flex;flex-direction:column;gap:10px;margin-bottom:24px;">
        ${(q.options || []).map((opt) => `
          <label class="ak-opt-row" style="cursor:pointer;">
            <div style="display:flex;align-items:center;gap:12px;">
              <input type="radio" name="studentChoice" value="${opt.id}" ${previouslySelected === opt.id ? "checked" : ""}>
              <span style="font-size:0.92rem;">${escapeHtml(opt.text)}</span>
            </div>
          </label>
        `).join('')}
      </div>

      <div class="alert-box alert-warning" style="margin-bottom:20px;">
        <span>🔒 <strong>One-way Navigation:</strong> Once submitted, you cannot go back to change this answer.</span>
      </div>

      
      <div style="display:flex;justify-content:flex-end;">
        <button type="button" class="btn btn-primary" id="btnSubmitAnswerNext">
          ${isLast ? "Final Submit Exam" : "Next Question →"}
        </button>
      </div>
    </div>
  `;

  document.getElementById("btnSubmitAnswerNext").addEventListener("click", async () => {
    const selected = document.querySelector('input[name="studentChoice"]:checked');
    const optionId = selected ? parseInt(selected.value, 10) : null;

    const btn = document.getElementById("btnSubmitAnswerNext");
    btn.disabled = true;
    btn.textContent = "Saving...";

    try {
      const res = await authFetch(`${API_BASE}/student/attempts/${attemptId}/answer/`, {
        method: "POST",
        body: JSON.stringify({ option_id: optionId }),
      });
      const payload = await res.json();

      if (res.ok) {
        // The server tells us when the final answer was saved; trust it over local state.
        if (payload.all_answered || isLast) {
          submitExamAttempt(attemptId, false);
        } else {
          loadStudentCurrentQuestion(attemptId);
        }
      } else if (payload && payload.auto_submitted && payload.result) {
        handleAttemptFinalized(payload.result, true);
      } else {
        showToast(formatApiError(payload, "Failed to save answer."), "error");
        btn.disabled = false;
        btn.textContent = isLast ? "Final Submit Exam" : "Next Question →";
      }
    } catch (err) {
      showToast("Network error submitting answer.", "error");
      btn.disabled = false;
      btn.textContent = isLast ? "Final Submit Exam" : "Next Question →";
    }
  });
}

// Finalizes the client-side exam session and renders the result exactly once.
function handleAttemptFinalized(result, isAutoSubmit = false) {
  if (state.attemptSubmitted) return;
  state.attemptSubmitted = true;
  state.isProctoringActive = false;

  clearInterval(state.activeAttemptTimerInterval);
  state.activeAttemptTimerInterval = null;
  stopWebmChunkRecording();

  // Hide live question cards instantly
  const questionBox = document.getElementById("liveQuestionContainer");
  if (questionBox) questionBox.classList.add("hidden");

  // Kiosk teardown
  updateFullscreenReentryUI();
  exitExamFullscreen();

  const livePanel = document.getElementById("tabStudentLiveExam");
  if (livePanel && livePanel.classList.contains("hidden")) {
    switchTab("tabStudentLiveExam");
  }
  renderStudentExamCompleted(result, isAutoSubmit);
}

let submitInFlight = false;

async function submitExamAttempt(attemptId, isAutoSubmit = false) {
  if (state.attemptSubmitted || submitInFlight) return;
  submitInFlight = true;

  const btn = document.getElementById("btnSubmitAnswerNext");
  if (btn) {
    btn.disabled = true;
    btn.textContent = "Submitting...";
  }

  try {
    const res = await authFetch(`${API_BASE}/student/attempts/${attemptId}/submit/`, { method: "POST" });
    let data = {};
    try {
      data = await res.json();
    } catch (e) {}

    if (res.ok) {
      handleAttemptFinalized(data, isAutoSubmit || data.status === "AUTO_SUBMITTED");
    } else if (data && data.status && data.status !== "IN_PROGRESS") {
      // Already submitted server-side (auto-submit race) — show the final result.
      await loadStudentAttemptResult(attemptId, isAutoSubmit);
    } else {
      showToast(formatApiError(data, "Submission failed. Please retry."), "error");
      if (btn) {
        btn.disabled = false;
        btn.textContent = "Final Submit Exam";
      }
      // If the timer forced the submit there is no button to press — retry automatically.
      if (isAutoSubmit) {
        setTimeout(() => submitExamAttempt(attemptId, true), 3000);
      }
    }
  } catch (err) {
    showToast("Network error during final submission. Please retry.", "error");
    if (btn) {
      btn.disabled = false;
      btn.textContent = "Final Submit Exam";
    }
    if (isAutoSubmit) {
      setTimeout(() => submitExamAttempt(attemptId, true), 3000);
    }
  } finally {
    submitInFlight = false;
  }
}

function renderStudentExamCompleted(result, isAutoSubmit = false) {
  const container = document.getElementById("liveQuestionContainer");
  const completedBox = document.getElementById("liveExamCompletedContainer");
  container.classList.add("hidden");
  completedBox.classList.remove("hidden");

  let scoreHtml = "";
  if (result.score !== undefined && result.score !== null) {
    const passed = result.passed;
    scoreHtml = `
      <div class="attempt-summary-card" style="text-align:center;padding:24px;">
        <div style="font-size:0.85rem;color:var(--text-muted);text-transform:uppercase;font-weight:600;">Your Score</div>
        <div style="font-size:2.4rem;font-weight:700;color:var(--primary);margin:4px 0;">
          ${Number(result.score).toFixed(2)} / ${Number(result.total_marks || 0).toFixed(2)}
        </div>
        <div style="font-size:0.88rem;color:var(--text-muted);margin-bottom:12px;">Passing Marks: ${Number(result.passing_marks || 0).toFixed(2)}</div>
        <span class="badge-status-chip ${passed ? 'badge-reviewed' : 'badge-suspicious'}" style="font-size:0.9rem;padding:6px 16px;">
          ${passed ? '✓ PASSED' : '✗ NEEDS IMPROVEMENT'}
        </span>
      </div>
    `;
  } else {
    scoreHtml = `
      <div class="alert-box alert-warning" style="text-align:left;">
        <span>Your submission is recorded. Your teacher has not enabled immediate results,
        so your score and answer key will be published later.</span>
      </div>
    `;
  }

  let answerKeyHtml = "";
  if (result.show_answer_key && result.answer_key && result.answer_key.length > 0) {
    answerKeyHtml = `
      <div style="margin-top:28px;text-align:left;">
        <h4 style="font-size:1.15rem;margin-bottom:12px;">📋 Official Answer Key & Solutions</h4>
        ${result.answer_key.map((ak, idx) => `
          <div class="answer-key-card ${ak.is_correct ? 'status-correct' : ak.is_correct === false ? 'status-wrong' : 'status-skipped'}">
            <div class="ak-q-header">
              <span style="font-size:0.8rem;font-weight:600;color:var(--text-muted);">Question ${idx + 1}</span>
              <span class="ak-badge ${ak.is_correct ? 'correct' : ak.is_correct === false ? 'wrong' : 'skipped'}">
                ${ak.is_correct ? 'CORRECT' : ak.is_correct === false ? 'WRONG' : 'SKIPPED'}
              </span>
            </div>
            <div class="ak-q-text">${escapeHtml(ak.question_text)}</div>
            <div class="ak-options-list">
              ${(ak.options || []).map(opt => `
                <div class="ak-opt-row ${opt.id === ak.correct_option_id ? 'is-correct-opt' : opt.id === ak.selected_option_id && !ak.is_correct ? 'is-selected-wrong' : ''}">
                  <span>${escapeHtml(opt.text)}</span>
                  ${opt.id === ak.correct_option_id ? '<span style="font-size:0.75rem;font-weight:700;">✓ Correct Key</span>' : ''}
                  ${opt.id === ak.selected_option_id && !ak.is_correct ? '<span style="font-size:0.75rem;font-weight:700;">✗ Your Answer</span>' : ''}
                </div>
              `).join('')}
            </div>
          </div>
        `).join('')}
      </div>
    `;
  }

  completedBox.innerHTML = `
    <div class="card-panel" style="max-width:760px;margin:30px auto;text-align:center;">
      <div style="font-size:3rem;margin-bottom:10px;">${isAutoSubmit ? '⏰' : '🎉'}</div>
      <h2>${isAutoSubmit ? 'Examination Auto-Submitted' : 'Examination Submitted Successfully!'}</h2>
      <p style="color:var(--text-muted);margin:8px 0 20px;">Your responses have been securely finalized and recorded on the server.</p>

      ${scoreHtml}
      ${answerKeyHtml}

      <div style="margin-top:24px;">
        <button type="button" class="btn btn-primary" id="btnReturnToExamsDashboard">Return to My Exams</button>
      </div>
    </div>
  `;

  document.getElementById("btnReturnToExamsDashboard").addEventListener("click", () => {
    switchTab("tabStudentExams");
  });
}

// ==========================================
// View 10: Profile & Account Settings Logic
// ==========================================

function renderProfileView() {
  if (!state.user) return;
  const fullName = [state.user.first_name, state.user.last_name].filter(Boolean).join(" ") || state.user.username;
  
  // 1. Header & Avatar Badge
  document.getElementById("profileFullName").textContent = fullName;
  const avatarEl = document.getElementById("profileAvatarText");
  if (avatarEl) avatarEl.textContent = (fullName[0] || "U").toUpperCase();

  // 2. Account Details
  document.getElementById("profileUsername").textContent = state.user.username;
  document.getElementById("profileEmail").textContent = state.user.email;
  const emailDisplay = document.getElementById("profileEmailDisplay");
  if (emailDisplay) emailDisplay.textContent = state.user.email;

  document.getElementById("profileRole").textContent = state.user.role;
  document.getElementById("profileInstitution").textContent = state.user.institution_name || "Main Institution";

  // 3. Student Batch Details
  const profile = state.user.student_profile || {};
  document.getElementById("profileClassBatch").textContent = profile.class_batch_name || "No Batch Assigned";

  const isStudent = state.user.role === "STUDENT";
  const batchItem = document.getElementById("profileClassBatchItem");
  if (batchItem) batchItem.classList.toggle("hidden", !isStudent);
  
  const batchNotice = document.getElementById("studentBatchNotice");
  if (batchNotice) batchNotice.classList.toggle("hidden", !isStudent);

  // 4. Dynamic Back Navigation Button (Dashboard vs Exams)
  const backBtn = document.getElementById("btnProfileBack");
  if (backBtn) {
    backBtn.textContent = isStudent ? "← Back to My Exams" : "← Back to Dashboard";
    backBtn.onclick = () => switchTab(isStudent ? "tabStudentExams" : "tabDashboard");
  }

  if (isStudent) {
    loadClassesForSignup();
  }
}
// Save Student Batch updater
document.getElementById("btnAssignBatch").addEventListener("click", async () => {
  const batchId = document.getElementById("sessionBatchSelect").value;
  if (!batchId) {
    showToast("Please select a class batch.", "warning");
    return;
  }
  try {
    const res = await authFetch(`${API_BASE}/auth/update-batch/`, {
      method: "POST",
      body: JSON.stringify({ class_batch: parseInt(batchId, 10) }),
    });
    const data = await res.json();
    if (res.ok) {
      showToast("Class / Batch assigned successfully!", "success");
      state.user = data.user;
      localStorage.setItem("proctorlens_user", JSON.stringify(data.user));
      renderProfileView();
    } else {
      showToast(formatApiError(data, "Failed to update batch."), "error");
    }
  } catch (err) {
    showToast("Network error.", "error");
  }
});

const pwdModalCard = document.getElementById("pwdModalCard");
const changePwdForm = document.getElementById("changePwdForm");

function openPasswordModal() {
  pwdModalCard.classList.remove("hidden");
  document.getElementById("pwdErrorBox").classList.add("hidden");
}

document.getElementById("openPwdModalBtn").addEventListener("click", openPasswordModal);
document.getElementById("closePwdCardBtn").addEventListener("click", () => pwdModalCard.classList.add("hidden"));
document.getElementById("cancelPwdBtn").addEventListener("click", () => pwdModalCard.classList.add("hidden"));

if (changePwdForm) {
  changePwdForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("savePwdBtn");
    btn.disabled = true;
    btn.textContent = "Updating...";

    const current_password = document.getElementById("currentPwdInput").value;
    const new_password = document.getElementById("newPwdInput").value;

    try {
      const res = await authFetch(`${API_BASE}/auth/change-password/`, {
        method: "POST",
        body: JSON.stringify({ current_password, new_password }),
      });
      const data = await res.json();
      if (res.ok) {
        showToast("Password updated successfully!", "success");
        pwdModalCard.classList.add("hidden");
        changePwdForm.reset();
      } else {
        const errBox = document.getElementById("pwdErrorBox");
        errBox.textContent = formatApiError(data, "Failed to change password.");
        errBox.classList.remove("hidden");
      }
    } catch (err) {
      showToast("Network error.", "error");
    } finally {
      btn.disabled = false;
      btn.textContent = "Update Password";
    }
  });
}

const logoutBtn = document.getElementById("logoutBtn");
if (logoutBtn) logoutBtn.addEventListener("click", logout);
const refreshBtn = document.getElementById("refreshBtn");
if (refreshBtn) {
  refreshBtn.addEventListener("click", async () => {
    const success = await tryRefreshToken();
    showToast(success ? "Token refreshed successfully!" : "Token refresh failed.", success ? "success" : "error");
  });
}

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#039;");
}

// Initial App Boot is deferred to the end of this file (initApp).

// Create Class Batch Modal Handlers
const createClassModal = document.getElementById("createClassModal");
const createClassForm = document.getElementById("createClassForm");

const openCreateClassBtn = document.getElementById("openCreateClassModalBtn");
if (openCreateClassBtn) {
  openCreateClassBtn.addEventListener("click", () => {
    document.getElementById("createClassName").value = "";
    document.getElementById("createClassYear").value = "";
    document.getElementById("createClassDesc").value = "";
    document.getElementById("createClassErrorBox").classList.add("hidden");
    createClassModal.classList.remove("hidden");
  });
}

const closeCreateClassModalBtn = document.getElementById("closeCreateClassModalBtn");
if (closeCreateClassModalBtn) {
  closeCreateClassModalBtn.addEventListener("click", () => createClassModal.classList.add("hidden"));
}
const cancelCreateClassBtn = document.getElementById("cancelCreateClassBtn");
if (cancelCreateClassBtn) {
  cancelCreateClassBtn.addEventListener("click", () => createClassModal.classList.add("hidden"));
}

if (createClassForm) {
  createClassForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("confirmCreateClassBtn");
    btn.disabled = true;
    btn.textContent = "Creating...";

    const errBox = document.getElementById("createClassErrorBox");
    errBox.classList.add("hidden");

    const payload = {
      name: document.getElementById("createClassName").value.trim(),
      academic_year: document.getElementById("createClassYear").value.trim(),
      description: document.getElementById("createClassDesc").value.trim(),
    };
    if (state.user && state.user.institution) {
      payload.institution = state.user.institution;
    }

    try {
      const res = await authFetch(`${API_BASE}/classes/`, {
        method: "POST",
        body: JSON.stringify(payload),
      });
      const data = await res.json();

      if (res.ok) {
        showToast(`Class Batch "${data.name}" created successfully!`, "success");
        createClassModal.classList.add("hidden");
        await loadClassesForSignup();
        if (typeof loadTeacherStudentsList === "function") {
          loadTeacherStudentsList();
        } // Reload all class batch dropdowns across app
      } else {
        errBox.textContent = formatApiError(data, "Could not create class batch.");
        errBox.classList.remove("hidden");
      }
    } catch (err) {
      errBox.textContent = "Network error creating class batch.";
      errBox.classList.remove("hidden");
    } finally {
      btn.disabled = false;
      btn.textContent = "Create Class Batch";
    }
  });
}

initApp();

