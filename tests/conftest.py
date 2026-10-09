import pytest
from playwright.sync_api import sync_playwright

from app.profile import (
    Automation,
    Documents,
    Education,
    Experience,
    KeyProject,
    Personal,
    Profile,
    TargetRole,
    VoluntaryDisclosures,
    WorkAuthorization,
)


@pytest.fixture
def sample_profile() -> Profile:
    return Profile(
        personal=Personal(
            full_name="Jane Doe",
            email="jane@example.com",
            phone="+1-555-0100",
            current_location="Remote",
            willing_to_relocate=True,
            open_to_remote=True,
        ),
        work_authorization=WorkAuthorization(
            country="India", status="citizen", needs_sponsorship=False
        ),
        experience=Experience(
            current_title="Junior Developer",
            current_employer="Acme",
            total_years_experience=0.5,
            notice_period_days=30,
            currently_employed=True,
        ),
        education=Education(
            degree="B.E. Computer Science",
            institution="State University",
            graduation_year=2026,
            cgpa=7.5,
        ),
        target_roles=[
            TargetRole(
                title_keywords=["LLM Engineer", "AI Engineer", "Machine Learning Engineer"],
                seniority=["entry level", "junior", "fresher"],
                priority=1,
            ),
            TargetRole(
                title_keywords=["Python Developer", "Backend Developer"],
                seniority=["entry level", "junior"],
                priority=2,
            ),
            TargetRole(
                title_keywords=["Data Analyst"],
                seniority=["entry level"],
                priority=4,
            ),
        ],
        target_locations=["Remote - India", "Chandigarh", "Himachal Pradesh"],
        documents=Documents(resume="documents/resume.pdf"),
        key_skills=["Python", "SQL"],
        key_projects=[KeyProject(name="Example", stack="Python", one_liner="Does things.")],
        voluntary_disclosures=VoluntaryDisclosures(policy="decline_to_answer"),
        automation=Automation(
            daily_application_cap=15,
            human_review_required=True,
            auto_skip_flags=[
                "requests government ID before interview",
                "requests payment or bank details",
                "salary too good to be true for stated seniority",
            ],
        ),
    )


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture
def page(browser):
    p = browser.new_page()
    yield p
    p.close()
