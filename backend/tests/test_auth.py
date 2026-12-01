from playwright.sync_api import Page, expect


def test_student_login_success(page: Page, frontend_url, student):
    page.goto(f"{frontend_url}/index.html")
    page.fill("#usernameInput", "student1")
    page.fill("#passwordInput", "Pass12345!")
    page.click("#loginBtn")

    expect(page.locator("#loginCard")).to_be_hidden()
    expect(page.locator("#appSidebar")).to_be_visible()
    expect(page.locator("#topbarUserRole")).to_have_text("STUDENT")


def test_login_wrong_password(page: Page, frontend_url, student):
    page.goto(f"{frontend_url}/index.html")
    page.fill("#usernameInput", "student1")
    page.fill("#passwordInput", "wrong-password")
    page.click("#loginBtn")

    expect(page.locator("#toastMessage")).to_be_visible()
    expect(page.locator("#loginCard")).to_be_visible()


def test_teacher_sees_teacher_nav(page: Page, frontend_url, teacher, login_as):
    login_as("teacher1")
    expect(page.locator("#teacherNavSection")).to_be_visible()
    expect(page.locator("#studentNavSection")).to_be_hidden()


def test_student_cannot_see_teacher_nav(page: Page, frontend_url, student, login_as):
    login_as("student1")
    expect(page.locator("#studentNavSection")).to_be_visible()
    expect(page.locator("#teacherNavSection")).to_be_hidden()


def test_logout(page: Page, frontend_url, student, login_as):
    login_as("student1")
    page.click("#userProfileBtn")
    page.click("#dropdownItemLogout")
    expect(page.locator("#loginCard")).to_be_visible()
