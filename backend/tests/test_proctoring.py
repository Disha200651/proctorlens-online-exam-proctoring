from playwright.sync_api import Page, expect
import pytest

# Mark the test to use the Django database so the 'student' fixture can be created
@pytest.mark.django_db
def test_camera_stream_initialization(page: Page, student, login_as, frontend_url):
    # 1. Use your custom fixture to instantly log in as the student
    login_as(student.username)
    
    # 2. Wait for the frontend to load the dashboard/exam UI
    # Adjust this selector to whatever button a student clicks to start an exam
    page.get_by_role("button", name="Start Exam").click() 

    # 3. Verify the camera stream is active and bypassing permissions
    video_element = page.locator("video")
    
    # Playwright will automatically wait until the video element appears on screen
    expect(video_element).to_be_visible()
    
    # Optional: Verify it's actually playing a stream (the fake media clock)
    # by checking if the 'srcObject' is assigned
    is_playing = page.evaluate("document.querySelector('video').srcObject !== null")
    assert is_playing is True

@pytest.mark.django_db
def test_window_minimization_violation(page: Page, student, login_as, frontend_url):
    # 1. Log in and navigate to the active exam state
    login_as(student.username)
    page.get_by_role("button", name="Start Exam").click()
    
    # Ensure the stream is running before testing the violation
    expect(page.locator("video")).to_be_visible()

    # 2. Simulate the student minimizing the window or switching tabs
    # This triggers the 'blur' event you listen for in frontend/app.js
    page.evaluate("window.dispatchEvent(new Event('blur'));")

    # 3. Verify your custom violation modal appears
    # Targeting the #systemCheckModal ID visible in your styles.css
    violation_modal = page.locator("#systemCheckModal")
    expect(violation_modal).to_be_visible()
    
    # Verify the specific violation warning text
    expect(violation_modal).to_contain_text("Focus lost")