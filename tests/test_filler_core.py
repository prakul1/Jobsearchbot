from app.db.models import ApplyType, Decision, Job
from app.executor.base import ApplyOutcome
from app.executor.filler_core import fill_application_form

BASE_FORM = """
<form>
  <label for="first_name">First Name</label>
  <input id="first_name" type="text" required>

  <label for="last_name">Last Name</label>
  <input id="last_name" type="text" required>

  <label for="email">Email</label>
  <input id="email" type="email" required>

  <label for="phone">Phone</label>
  <input id="phone" type="tel">

  <label for="resume">Resume/CV</label>
  <input id="resume" type="file" required>

  <label for="cover_letter">Cover Letter</label>
  <textarea id="cover_letter"></textarea>

  <label for="linkedin">LinkedIn Profile</label>
  <input id="linkedin" type="text">

  <fieldset>
    <legend>Are you legally authorized to work in this country? *</legend>
    <input type="radio" id="auth_yes" name="work_auth"><label for="auth_yes">Yes</label>
    <input type="radio" id="auth_no" name="work_auth"><label for="auth_no">No</label>
  </fieldset>

  <fieldset>
    <legend>Gender</legend>
    <input type="radio" id="gender_male" name="gender"><label for="gender_male">Male</label>
    <input type="radio" id="gender_female" name="gender"><label for="gender_female">Female</label>
    <input type="radio" id="gender_decline" name="gender"><label for="gender_decline">Decline to self-identify</label>
  </fieldset>

  <button type="submit" id="submit_app" onclick="event.preventDefault(); document.getElementById('result').innerText='submitted';">Submit Application</button>
  <div id="result"></div>
</form>
"""


def make_job(**overrides) -> Job:
    defaults = dict(
        id=1,
        source="greenhouse",
        external_id="1",
        company="Acme Inc",
        title="Backend Engineer",
        location="Remote",
        description="desc",
        apply_url="https://example.com/apply",
        apply_type=ApplyType.form,
    )
    defaults.update(overrides)
    return Job(**defaults)


def make_decision(**overrides) -> Decision:
    defaults = dict(id=1, job_id=1, score=90.0, scam_risk_flag=False, draft_text="Hi team, excited to apply.")
    defaults.update(overrides)
    return Decision(**defaults)


def profile_with_resume(sample_profile, resume_path: str):
    return sample_profile.model_copy(
        update={"documents": sample_profile.documents.model_copy(update={"resume": resume_path})}
    )


def _make_resume(tmp_path):
    resume = tmp_path / "resume.pdf"
    resume.write_text("dummy resume content")
    return str(resume)


def test_fills_all_mappable_fields_and_dry_runs(page, sample_profile, tmp_path):
    profile = profile_with_resume(sample_profile, _make_resume(tmp_path))
    page.set_content(BASE_FORM)

    result = fill_application_form(
        page=page,
        job=make_job(),
        decision=make_decision(),
        profile=profile,
        dry_run=True,
        submit_selector="#submit_app",
    )

    assert result.outcome == ApplyOutcome.dry_run_ok
    assert page.locator("#first_name").input_value() == "Jane"
    assert page.locator("#last_name").input_value() == "Doe"
    assert page.locator("#email").input_value() == "jane@example.com"
    assert page.locator("#cover_letter").input_value() == "Hi team, excited to apply."
    assert page.locator("#auth_yes").is_checked()
    assert page.locator("#gender_decline").is_checked()
    # dry run must never click submit
    assert page.locator("#result").inner_text() == ""


def test_actually_submits_when_dry_run_false(page, sample_profile, tmp_path):
    profile = profile_with_resume(sample_profile, _make_resume(tmp_path))
    page.set_content(BASE_FORM)

    result = fill_application_form(
        page=page,
        job=make_job(),
        decision=make_decision(),
        profile=profile,
        dry_run=False,
        submit_selector="#submit_app",
    )

    assert result.outcome == ApplyOutcome.submitted
    assert page.locator("#result").inner_text() == "submitted"


def test_unmapped_required_field_routes_to_manual_review(page, sample_profile, tmp_path):
    profile = profile_with_resume(sample_profile, _make_resume(tmp_path))
    html = BASE_FORM.replace(
        "<button type=\"submit\"",
        '<label for="essay">Why do you want to work here?</label>'
        '<textarea id="essay" required></textarea>'
        '<button type="submit"',
    )
    page.set_content(html)

    result = fill_application_form(
        page=page,
        job=make_job(),
        decision=make_decision(),
        profile=profile,
        dry_run=True,
        submit_selector="#submit_app",
    )

    assert result.outcome == ApplyOutcome.needs_manual_review
    assert "Why do you want to work here?" in result.reason
    assert page.locator("#result").inner_text() == ""


def test_sensitive_field_routes_to_manual_review_without_filling(page, sample_profile, tmp_path):
    profile = profile_with_resume(sample_profile, _make_resume(tmp_path))
    html = BASE_FORM.replace(
        "<button type=\"submit\"",
        '<label for="passport">Passport Number</label>'
        '<input id="passport" type="text">'
        '<button type="submit"',
    )
    page.set_content(html)

    result = fill_application_form(
        page=page,
        job=make_job(),
        decision=make_decision(),
        profile=profile,
        dry_run=False,
        submit_selector="#submit_app",
    )

    assert result.outcome == ApplyOutcome.needs_manual_review
    assert "sensitive" in result.reason.lower()
    assert page.locator("#first_name").input_value() == ""
    assert page.locator("#result").inner_text() == ""


def test_greenhouse_style_aria_group_file_upload_is_detected_and_filled(page, sample_profile, tmp_path):
    """Regression test for a real bug found against a live GitLab Greenhouse
    posting: the actual <label for="resume"> reads "Attach" (not
    "Resume/CV"), and required-ness lives on the wrapping
    role="group"[aria-required], not the input itself. A naive label scan
    silently skips this instead of filling or flagging it."""
    profile = profile_with_resume(sample_profile, _make_resume(tmp_path))
    html = """
    <form>
      <label for="first_name">First Name</label>
      <input id="first_name" type="text" required>
      <label for="email">Email</label>
      <input id="email" type="email" required>

      <div role="group" aria-labelledby="upload-label-resume" aria-required="true" class="file-upload">
        <div id="upload-label-resume" class="label">Resume/CV<span>*</span></div>
        <button type="button">Attach</button>
        <label class="visually-hidden" for="resume">Attach</label>
        <input id="resume" class="visually-hidden" type="file">
      </div>

      <button type="submit" id="submit_app"
        onclick="event.preventDefault(); document.getElementById('result').innerText='submitted';">
        Submit
      </button>
      <div id="result"></div>
    </form>
    """
    page.set_content(html)

    result = fill_application_form(
        page=page,
        job=make_job(),
        decision=make_decision(),
        profile=profile,
        dry_run=True,
        submit_selector="#submit_app",
    )

    assert result.outcome == ApplyOutcome.dry_run_ok
    assert page.locator("#first_name").input_value() == "Jane"
    assert page.locator("#resume").evaluate("el => el.files.length") == 1


def test_greenhouse_style_aria_group_required_file_upload_without_file_is_flagged(page, sample_profile, tmp_path):
    """Same pattern as above, but with aria-required=false removed to prove
    a *missing* required upload is caught rather than silently passed --
    achieved here by making the group unreadable (no matching heading id),
    which must fall through to needs_manual_review, not a silent skip."""
    profile = profile_with_resume(sample_profile, _make_resume(tmp_path))
    html = """
    <form>
      <label for="first_name">First Name</label>
      <input id="first_name" type="text" required>

      <div role="group" aria-labelledby="missing-heading-id" aria-required="true" class="file-upload">
        <button type="button">Attach</button>
        <label class="visually-hidden" for="resume">Attach</label>
        <input id="resume" class="visually-hidden" type="file" required>
      </div>

      <button type="submit" id="submit_app"
        onclick="event.preventDefault(); document.getElementById('result').innerText='submitted';">
        Submit
      </button>
      <div id="result"></div>
    </form>
    """
    page.set_content(html)

    result = fill_application_form(
        page=page,
        job=make_job(),
        decision=make_decision(),
        profile=profile,
        dry_run=True,
        submit_selector="#submit_app",
    )

    assert result.outcome == ApplyOutcome.needs_manual_review


def test_captcha_present_routes_to_manual_application(page, sample_profile, tmp_path):
    profile = profile_with_resume(sample_profile, _make_resume(tmp_path))
    html = BASE_FORM.replace(
        "<button type=\"submit\"",
        '<div class="g-recaptcha" data-sitekey="test"></div><button type="submit"',
    )
    page.set_content(html)

    result = fill_application_form(
        page=page,
        job=make_job(),
        decision=make_decision(),
        profile=profile,
        dry_run=False,
        submit_selector="#submit_app",
    )

    assert result.outcome == ApplyOutcome.needs_manual_application
    assert page.locator("#first_name").input_value() == ""
