from app.db.models import Decision
from app.executor.field_mapping import CanonicalField, match_label, resolve_boolean_intent, resolve_text_value


def test_match_label_first_name():
    assert match_label("First Name *") == CanonicalField.first_name


def test_match_label_last_name_not_swallowed_by_generic_name():
    assert match_label("Last Name") == CanonicalField.last_name


def test_match_label_full_name_falls_back_to_generic():
    assert match_label("Your Name") == CanonicalField.full_name


def test_match_label_unrecognized_returns_none():
    assert match_label("What's your favorite programming language?") is None


def test_match_label_long_question_incidentally_containing_keyword_is_not_matched():
    """Regression test for a real bug found against a live GitLab
    Greenhouse posting: this exact 130-char legal screening question
    contains "current employer" as an incidental substring and was wrongly
    mapped to CanonicalField.current_employer, which would have filled a
    yes/no legal question with a company name."""
    label = (
        "Are you subject to any employment agreements and/or post-employment "
        "restrictions with your current employer or a past employer?*"
    )
    assert match_label(label) is None


def test_match_label_short_current_employer_label_still_matches():
    assert match_label("Current Employer") == CanonicalField.current_employer


def test_match_label_linkedin():
    assert match_label("LinkedIn Profile URL") == CanonicalField.linkedin_url


def test_resolve_text_value_splits_full_name(sample_profile):
    decision = Decision(draft_text="draft")
    assert resolve_text_value(CanonicalField.first_name, sample_profile, decision) == "Jane"
    assert resolve_text_value(CanonicalField.last_name, sample_profile, decision) == "Doe"


def test_resolve_text_value_cover_letter_uses_draft_text(sample_profile):
    decision = Decision(draft_text="Hi team, I'd love to join.")
    assert resolve_text_value(CanonicalField.cover_letter, sample_profile, decision) == "Hi team, I'd love to join."


def test_resolve_text_value_blank_optional_field_returns_none(sample_profile):
    decision = Decision(draft_text="draft")
    assert sample_profile.personal.linkedin_url == ""
    assert resolve_text_value(CanonicalField.linkedin_url, sample_profile, decision) is None


def test_resolve_boolean_intent_needs_sponsorship(sample_profile):
    assert resolve_boolean_intent(CanonicalField.needs_sponsorship, sample_profile) is False


def test_resolve_boolean_intent_work_authorized_for_citizen(sample_profile):
    assert resolve_boolean_intent(CanonicalField.work_authorized, sample_profile) is True


def test_resolve_boolean_intent_non_boolean_field_returns_none(sample_profile):
    assert resolve_boolean_intent(CanonicalField.email, sample_profile) is None
