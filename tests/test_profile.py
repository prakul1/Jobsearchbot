import pytest
import yaml

from app.profile import ProfileLoadError, load_profile

VALID_PROFILE = {
    "personal": {
        "full_name": "Jane Doe",
        "email": "jane@example.com",
        "phone": "+1-555-0100",
        "current_location": "Remote",
        "willing_to_relocate": True,
        "open_to_remote": True,
    },
    "work_authorization": {
        "country": "United States",
        "status": "citizen",
        "needs_sponsorship": False,
    },
    "experience": {
        "current_title": "Software Engineer",
        "current_employer": "Acme",
        "total_years_experience": 1.0,
        "notice_period_days": 30,
        "currently_employed": True,
    },
    "education": {
        "degree": "B.S. Computer Science",
        "institution": "State University",
        "graduation_year": 2025,
        "cgpa": 3.5,
    },
    "target_roles": [
        {"title_keywords": ["Software Engineer"], "seniority": ["entry level"], "priority": 1}
    ],
    "target_locations": ["Remote"],
    "documents": {"resume": "documents/resume.pdf"},
    "key_skills": ["Python"],
    "key_projects": [{"name": "Example", "stack": "Python", "one_liner": "Does things."}],
    "voluntary_disclosures": {"policy": "decline_to_answer"},
    "automation": {"daily_application_cap": 15, "human_review_required": True},
}


def write_profile(tmp_path, data):
    path = tmp_path / "profile.yaml"
    path.write_text(yaml.dump(data))
    return path


def test_load_valid_profile(tmp_path):
    path = write_profile(tmp_path, VALID_PROFILE)
    profile = load_profile(path)
    assert profile.personal.full_name == "Jane Doe"
    assert profile.automation.human_review_required is True
    assert profile.target_roles[0].priority == 1


def test_missing_file_raises(tmp_path):
    with pytest.raises(ProfileLoadError, match="not found"):
        load_profile(tmp_path / "does_not_exist.yaml")


def test_missing_required_field_raises(tmp_path):
    data = {k: v for k, v in VALID_PROFILE.items() if k != "personal"}
    path = write_profile(tmp_path, data)
    with pytest.raises(ProfileLoadError, match="failed validation"):
        load_profile(path)


def test_invalid_enum_value_raises(tmp_path):
    data = {**VALID_PROFILE, "work_authorization": {**VALID_PROFILE["work_authorization"], "status": "not_a_real_status"}}
    path = write_profile(tmp_path, data)
    with pytest.raises(ProfileLoadError):
        load_profile(path)


def test_invalid_email_raises(tmp_path):
    data = {**VALID_PROFILE, "personal": {**VALID_PROFILE["personal"], "email": "not-an-email"}}
    path = write_profile(tmp_path, data)
    with pytest.raises(ProfileLoadError):
        load_profile(path)


def test_defaults_applied(tmp_path):
    path = write_profile(tmp_path, VALID_PROFILE)
    profile = load_profile(path)
    assert profile.personal.preferred_name == ""
    assert profile.documents.certificates == []
    assert profile.automation.auto_skip_flags == []
