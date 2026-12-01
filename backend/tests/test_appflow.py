import re
from playwright.sync_api import Page, expect
import pytest
from django.apps import apps
from django.contrib.auth import get_user_model
from playwright.sync_api import Page, expect


@pytest.fixture
def setup_test_data(transactional_db):
    from core.models import ClassBatch

    # 1. Create the required parent Institution first
    inst_field = ClassBatch._meta.get_field("institution")
    InstitutionModel = inst_field.related_model
    inst_fields = {f.name for f in InstitutionModel._meta.fields}
    inst_defaults = {}
    if "name" in inst_fields:
        inst_defaults["name"] = "ProctorLens Main Institution"
    if "code" in inst_fields:
        inst_defaults["code"] = "MAIN"
    if "is_active" in inst_fields:
        inst_defaults["is_active"] = True
    institution, _ = InstitutionModel.objects.get_or_create(id=1, defaults=inst_defaults)

    # 2. Create ClassBatch ID 1 linked to that Institution
    ClassBatch.objects.get_or_create(
        id=1,
        defaults={
            "institution": institution,
            "name": "Batch 1",
            "is_active": True,
        },
    )

    User = get_user_model()
    user_fields = {f.name for f in User._meta.fields}
    user_defaults = {
        "email": "disharakkasagimath@gmail.com",
        "role": "ADMIN",  # Change to "TEACHER" if Disha's role is TEACHER in your model
        "is_approved": True,
    }
    if "institution" in user_fields:
        user_defaults["institution"] = institution

    disha, _ = User.objects.get_or_create(username="Disha", defaults=user_defaults)
    disha.set_password("Disha@2006")
    disha.save()


@pytest.mark.django_db
def test_example(page: Page, frontend_url, setup_test_data) -> None:
    page.goto("http://localhost:5500/index.html")
    page.get_by_role("button", name="Create Account").click()
    page.get_by_role("textbox", name="Username *").click()
    page.get_by_role("textbox", name="Username *").fill("Student1")
    page.get_by_role("textbox", name="First Name").click()
    page.get_by_role("textbox", name="First Name").fill("Rohit")
    page.get_by_role("textbox", name="Email Address *").click()
    page.get_by_role("textbox", name="Email Address *").fill("rohit@gmail.com")
    page.get_by_role("textbox", name="Last Name").click()
    page.get_by_role("textbox", name="Last Name").fill("S")
    page.get_by_role("textbox", name="Roll / Student ID").click()
    page.get_by_role("textbox", name="Roll / Student ID").fill("789")
    page.get_by_label("Class / Batch", exact=True).select_option("1")
    page.get_by_role("textbox", name="Password *").click()
    page.get_by_role("textbox", name="Password *").fill("Stud@123")
    page.locator("#signupBtn").click()
    page.get_by_role("button", name="Live Now").click()
    page.get_by_role("button", name="Upcoming").click()
    page.locator("#tabStudentExams").click()
    page.get_by_role("button", name="Completed").click()
    page.get_by_role("button", name="All Tests").click()
    page.get_by_role("button", name="👤 My Profile & Batch").click()
    page.locator("#sessionBatchSelect").select_option("1")
    page.get_by_role("button", name="Save Batch").click()
    page.get_by_role("button", name="Save Batch").press("ArrowDown")
    page.get_by_role("button", name="📝 My Exams").click()
    page.get_by_text("ProctorLens Main Institution R Rohit S STUDENT Rohit S rohit@gmail.com 👤 My").click()
    page.get_by_role("button", name="Toggle navigation").click()
    page.get_by_role("button", name="R Rohit S STUDENT").click()
    page.get_by_role("button", name="R Rohit S STUDENT").click()
    page.get_by_text("ProctorLens Main Institution R Rohit S STUDENT Rohit S rohit@gmail.com 👤 My").click()
    page.get_by_role("button", name="R Rohit S STUDENT").click()
    page.get_by_role("button", name="🚪 Sign Out").click()
    page.get_by_role("button", name="Sign In").click()
    page.get_by_role("textbox", name="Username *").click()
    page.get_by_role("textbox", name="Username *").fill("Disha")
    page.get_by_role("textbox", name="Password *").click()
    page.get_by_role("textbox", name="Password *").fill("Disha@2006")
    page.locator("#loginBtn").click()
    page.get_by_role("button", name="+ Create New Exam").click()
    page.get_by_role("textbox", name="Exam Title *").click()
    page.get_by_role("textbox", name="Exam Title *").fill("MathsExam2026")
    page.get_by_role("textbox", name="Description").click()
    page.get_by_role("textbox", name="Description").fill("UNIT 2")
    page.get_by_role("spinbutton", name="Duration (minutes) *").click()
    page.get_by_role("spinbutton", name="Duration (minutes) *").fill("10")
    page.get_by_role("textbox", name="Start Window (Asia/Kolkata) *").fill("2026-11-16T11:00")  
    page.get_by_text("Exam Title * Description").click()
    page.get_by_role("button", name="Create Draft Exam").click()
    page.get_by_role("spinbutton", name="Passing Marks").click()
    page.get_by_role("spinbutton", name="Passing Marks").fill("3")
    page.get_by_role("spinbutton", name="Violation Limit (Auto-Submit)").click()
    page.get_by_role("spinbutton", name="Violation Limit (Auto-Submit)").fill("2")
    page.locator("label").filter(has_text="Show Results Immediately").click()
    page.get_by_role("checkbox", name="Show Results Immediately").check()
    page.get_by_role("button", name="Save Exam Settings").click()
    page.locator("body").press("ControlOrMeta+-")
    page.locator("body").press("ControlOrMeta+-")
    page.get_by_role("button", name="+ Add MCQ Question").click()
    page.get_by_role("button", name="+ Add MCQ Question").press("ControlOrMeta++")
    page.get_by_role("button", name="+ Add MCQ Question").press("ControlOrMeta++")
    page.get_by_role("textbox", name="Question prompt (e.g. What is").click()
    page.locator("#appLayout").click()
    page.get_by_role("textbox", name="Question prompt (e.g. What is").fill("2+2")
    page.get_by_role("textbox", name="Option 1").click()
    page.get_by_role("textbox", name="Option 1").fill("4")
    page.get_by_role("textbox", name="Option 2").click()
    page.get_by_label("", exact=True).nth(1).dblclick()
    page.get_by_role("textbox", name="Option 2").fill("6---")
    page.get_by_role("textbox", name="Option 2").press("ControlOrMeta+-")
    page.get_by_role("textbox", name="Option 2").press("ControlOrMeta+-")
    page.get_by_role("textbox", name="Option 3").click()
    page.locator("#appLayout").dblclick()
    page.get_by_role("textbox", name="Option 3").fill("10")
    page.get_by_role("button", name="Save Question").click()
    page.get_by_role("button", name="+ Add MCQ Question").click()
    page.get_by_role("textbox", name="Question prompt (e.g. What is").nth(1).click()
    page.get_by_role("textbox", name="Question prompt (e.g. What is").nth(1).fill(".Enter question prompt here..")
    page.locator("#appMainContent").click()
    page.get_by_role("textbox", name="Question prompt (e.g. What is").nth(1).fill("2*2")
    page.get_by_label("", exact=True).nth(5).click()
    page.get_by_role("textbox", name="Option").nth(5).fill("4")
    page.get_by_label("", exact=True).nth(5).check()
    page.get_by_label("", exact=True).nth(4).click()
    page.get_by_role("textbox", name="Option").nth(4).fill("15")
    page.locator(".options-builder-list").nth(1).locator("input[type='radio']").nth(1).check()    
    page.get_by_role("textbox", name="Option 3").nth(1).fill("6")
    page.get_by_text("Q2 ▲ ▼ Marks: Neg Marks: × × × × + Add Option Save Question 📋 Duplicate 🗑").click()
    page.get_by_role("textbox", name="Option 4").nth(1).fill("7")
    page.get_by_role("button", name="Save Question").nth(1).click()
    page.locator("div").filter(has_text="+ Add MCQ Question").nth(2).click()
    page.locator("body").press("ControlOrMeta+-")
    page.locator("body").press("ControlOrMeta+-")
    page.get_by_role("button", name="+ Add MCQ Question").click()
    page.locator("#appLayout").click()
    page.get_by_role("textbox", name="Question prompt (e.g. What is").nth(2).click()
    page.locator("#appMainContent").click()
    page.get_by_role("textbox", name="Question prompt (e.g. What is").nth(2).fill("3+3")
    page.get_by_text("Q3 ▲ ▼ Marks: Neg Marks: × × × × + Add Option Save Question 📋 Duplicate 🗑").click()
    page.get_by_role("textbox", name="Option 2").nth(2).fill("6")
    page.locator("div:nth-child(3) > .options-builder-list > div:nth-child(2)").click()
    page.locator(".options-builder-list").nth(2).locator("input[type='radio']").nth(1).check()
    page.locator("div:nth-child(3) > .options-builder-list > div > .radio-correct-label").first.click()
    page.get_by_role("textbox", name="Option 1").nth(2).fill("9")
    page.locator("div:nth-child(3) > .options-builder-list > div:nth-child(3)").click()
    page.get_by_role("textbox", name="Option 3").nth(2).fill("3")
    page.get_by_role("button", name="Save Question").nth(2).click()
    page.get_by_role("button", name="🚀 Publish Exam").click()
    page.get_by_label("Assign to Class / Batch").select_option("1")
    page.get_by_role("button", name="Confirm & Publish").click()
    page.get_by_text("ProctorLens Main Institution D Disha ADMIN Disha disharakkasagimath@gmail.com").click()
    page.get_by_text("ProctorLens Main Institution D Disha ADMIN Disha disharakkasagimath@gmail.com").click()
    page.locator("body").press("ControlOrMeta+-")
    page.locator("body").press("ControlOrMeta+-")
    page.locator("body").press("ControlOrMeta+-")
    page.locator("#appLayout").click()
    page.locator("body").press("ControlOrMeta+-")
    page.locator("body").press("ControlOrMeta+-")
    page.locator("body").press("ControlOrMeta++")
    page.locator("body").press("ControlOrMeta++")
    page.locator("body").press("ControlOrMeta++")
    page.locator("body").press("ControlOrMeta++")
    page.locator("body").press("ControlOrMeta++")
    page.get_by_role("button", name="D Disha ADMIN").click()
    page.get_by_role("button", name="🚪 Sign Out").click()
    page.locator("body").press("ControlOrMeta+-")
    page.locator("body").press("ControlOrMeta+-")
    page.locator("body").press("ControlOrMeta+-")
    page.get_by_role("textbox", name="Username *").dblclick()
    page.get_by_role("textbox", name="Username *").fill("Student1")
    page.locator("div").filter(has_text="Welcome to ProctorLens Secure").nth(1).click()
    page.get_by_role("textbox", name="Password *").fill("Stud@123")
    page.get_by_role("textbox", name="Password *").press("Enter")
    page.locator("div").filter(has_text="🚀 Start Live Exam").nth(3).click()
    page.get_by_role("button", name="🚀 Start Live Exam").click()
    page.get_by_role("checkbox", name="I acknowledge and consent to").check()
    page.get_by_role("button", name="I Agree — Begin Exam").click()
    page.locator("body").press("ControlOrMeta+-")
    page.locator("body").press("ControlOrMeta+-")
    page.locator("body").press("ControlOrMeta+-")
    page.locator("body").press("ControlOrMeta++")
    page.locator("body").press("ControlOrMeta++")
    page.locator("#liveQuestionContainer").get_by_text("4", exact=True).click()
    page.get_by_role("radio", name="4").check()
    page.get_by_role("button", name="Next Question →").click()
    page.reload()
    page.get_by_role("button", name="Resume Exam ⏱").click()

    # Answer and step through every question (1 of 4 -> 4 of 4) until "Final Submit Exam" appears
    for _ in range(10):
        # Wait until options are visible on the current question and pick the first one
        first_option = page.locator("#liveQuestionContainer label").first
        expect(first_option).to_be_visible()
        first_option.click()

        final_submit = page.get_by_role("button", name="Final Submit Exam")
        if final_submit.is_visible():
            final_submit.click()
            break

        # Capture current "Question X of Y" text so we can wait for it to advance
        progress_el = page.locator("#liveQuestionContainer span").filter(has_text="Question ")
        current_q = progress_el.inner_text()

        next_btn = page.get_by_role("button", name="Next Question →")
        expect(next_btn).to_be_visible()
        next_btn.click()

        # Wait until the UI finishes rendering the next question before looping
        expect(progress_el).not_to_have_text(current_q)

    # Verify completion screen and return to dashboard
    return_btn = page.get_by_role("button", name="Return to My Exams")
    expect(return_btn).to_be_visible()
    return_btn.click()