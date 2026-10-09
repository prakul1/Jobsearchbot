from __future__ import annotations

import tempfile

from loguru import logger
from playwright.sync_api import Page

from app.db.models import Decision, Job
from app.executor.base import ApplyOutcome, ApplyResult
from app.executor.captcha import page_blocked_by_challenge, page_has_captcha
from app.executor.dom_scan import (
    RadioGroupDescriptor,
    Scope,
    TextFieldDescriptor,
    scan_all_fields,
    scan_radio_groups,
    select_options_text,
)
from app.executor.field_mapping import CanonicalField, match_label, resolve_boolean_intent, resolve_text_value
from app.executor.sensitive_fields import label_requests_sensitive_info
from app.profile import DisclosurePolicy, Profile

_EEO_FIELDS = {
    CanonicalField.eeo_gender,
    CanonicalField.eeo_race,
    CanonicalField.eeo_veteran,
    CanonicalField.eeo_disability,
}

_DECLINE_PHRASES = [
    "decline to self-identify",
    "decline to answer",
    "prefer not to say",
    "prefer not to answer",
    "do not wish to disclose",
    "don't wish to answer",
]


def _find_decline_option(option_labels: list[str]) -> str | None:
    for label in option_labels:
        if any(phrase in label.strip().lower() for phrase in _DECLINE_PHRASES):
            return label
    return None


def _fill_text_field(field: TextFieldDescriptor, profile: Profile, decision: Decision) -> str | None:
    """Attempts to fill a single mapped text/select/file field. Returns a
    reason string if it couldn't be confidently filled, else None."""
    canonical = match_label(field.label_text)
    if canonical is None:
        return field.label_text if field.required else None

    if canonical == CanonicalField.resume:
        if field.input_type != "file":
            return field.label_text if field.required else None
        field.locator.set_input_files(profile.documents.resume)
        return None

    if canonical in _EEO_FIELDS:
        if profile.voluntary_disclosures.policy != DisclosurePolicy.decline_to_answer:
            return field.label_text if field.required else None
        if field.input_type == "select":
            decline_option = _find_decline_option(select_options_text(field.locator))
            if decline_option is None:
                return field.label_text if field.required else None
            field.locator.select_option(label=decline_option)
        return None

    value = resolve_text_value(canonical, profile, decision)
    if value is None:
        return field.label_text if field.required else None

    if field.input_type == "file":
        with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False) as f:
            f.write(value)
            temp_path = f.name
        field.locator.set_input_files(temp_path)
    elif field.input_type == "select":
        try:
            field.locator.select_option(label=value)
        except Exception:
            logger.debug(f"Could not select option {value!r} for {field.label_text!r}; leaving default")
            return field.label_text if field.required else None
    else:
        field.locator.fill(value)
    return None


def _fill_radio_group(group: RadioGroupDescriptor, profile: Profile) -> str | None:
    """Returns a reason string if the group couldn't be confidently
    answered, else None."""
    canonical = match_label(group.question_text)
    if canonical is None:
        return group.question_text if group.required else None

    option_labels = [label for label, _ in group.options]

    if canonical in _EEO_FIELDS:
        if profile.voluntary_disclosures.policy != DisclosurePolicy.decline_to_answer:
            return group.question_text if group.required else None
        decline_option = _find_decline_option(option_labels)
        if decline_option is None:
            return group.question_text if group.required else None
        for label, radio in group.options:
            if label == decline_option:
                radio.check()
                return None
        return group.question_text if group.required else None

    intent = resolve_boolean_intent(canonical, profile)
    if intent is None:
        return group.question_text if group.required else None

    target = "yes" if intent else "no"
    for label, radio in group.options:
        if target in label.strip().lower():
            radio.check()
            return None
    return group.question_text if group.required else None


def fill_application_form(
    page: Page,
    job: Job,
    decision: Decision,
    profile: Profile,
    dry_run: bool,
    submit_selector: str,
    scope: Scope | None = None,
) -> ApplyResult:
    """scope is where form elements are looked up (the Page itself, or a
    FrameLocator when the form is embedded in an iframe); page is always
    the real top-level Page, used for captcha checks and post-submit waits.
    """
    scope = scope if scope is not None else page

    if (
        page_has_captcha(page)
        or (scope is not page and page_has_captcha(scope))
        or page_blocked_by_challenge(page)
    ):
        logger.warning(f"CAPTCHA/bot-check detected on job {job.id} ({job.apply_url}); routing to manual application")
        return ApplyResult(ApplyOutcome.needs_manual_application, "CAPTCHA or bot-check present on application form")

    text_fields = scan_all_fields(scope)
    radio_groups = scan_radio_groups(scope)

    for field in text_fields:
        if label_requests_sensitive_info(field.label_text):
            logger.warning(f"Job {job.id}: form requests sensitive info ('{field.label_text}'); routing to manual review")
            return ApplyResult(ApplyOutcome.needs_manual_review, f"Form requests sensitive info: {field.label_text}")
    for group in radio_groups:
        if label_requests_sensitive_info(group.question_text):
            logger.warning(f"Job {job.id}: form requests sensitive info ('{group.question_text}'); routing to manual review")
            return ApplyResult(ApplyOutcome.needs_manual_review, f"Form requests sensitive info: {group.question_text}")

    unmapped_required: list[str] = []

    for field in text_fields:
        reason = _fill_text_field(field, profile, decision)
        if reason:
            unmapped_required.append(reason)

    for group in radio_groups:
        reason = _fill_radio_group(group, profile)
        if reason:
            unmapped_required.append(reason)

    if unmapped_required:
        logger.warning(f"Job {job.id}: could not confidently map required field(s): {unmapped_required}")
        return ApplyResult(
            ApplyOutcome.needs_manual_review, f"Unmapped required field(s): {', '.join(unmapped_required)}"
        )

    if dry_run:
        logger.info(f"[DRY RUN] Job {job.id}: form filled successfully, submit was skipped")
        return ApplyResult(ApplyOutcome.dry_run_ok, "Dry run -- form filled but not submitted")

    scope.locator(submit_selector).first.click()
    try:
        page.wait_for_load_state("networkidle", timeout=15000)
    except Exception:
        logger.debug(f"Job {job.id}: networkidle wait after submit timed out; continuing anyway")
    logger.info(f"Job {job.id}: application submitted")
    return ApplyResult(ApplyOutcome.submitted, "Application submitted")
