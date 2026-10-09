from app.scoring.redflags import (
    check_requests_government_id,
    check_requests_payment_or_bank_details,
    check_salary_too_good_for_seniority,
    evaluate_red_flags,
)

AUTO_SKIP_FLAGS = [
    "requests government ID before interview",
    "requests payment or bank details",
    "salary too good to be true for stated seniority",
]


def test_check_requests_government_id_true():
    assert check_requests_government_id("Please upload your passport before we proceed.")


def test_check_requests_government_id_false():
    assert not check_requests_government_id("We value diverse backgrounds.")


def test_check_requests_payment_true():
    assert check_requests_payment_or_bank_details("A small registration fee applies to all applicants.")


def test_check_requests_payment_false():
    assert not check_requests_payment_or_bank_details("Competitive salary and benefits.")


def test_check_salary_too_good_lpa_triggers_for_entry_level():
    assert check_salary_too_good_for_seniority("Fresher role, salary up to 75 LPA.", is_entry_level=True)


def test_check_salary_too_good_lpa_ignored_for_senior():
    assert not check_salary_too_good_for_seniority("Staff role, salary up to 75 LPA.", is_entry_level=False)


def test_check_salary_too_good_usd_triggers_for_entry_level():
    assert check_salary_too_good_for_seniority("Entry level, $350k/year.", is_entry_level=True)


def test_check_salary_reasonable_does_not_trigger():
    assert not check_salary_too_good_for_seniority("Fresher role, salary up to 8 LPA.", is_entry_level=True)


def test_evaluate_red_flags_returns_only_triggered_flags():
    text = "Entry level. Please upload your passport."
    triggered = evaluate_red_flags(text, AUTO_SKIP_FLAGS, is_entry_level=True)
    assert triggered == ["requests government ID before interview"]


def test_evaluate_red_flags_returns_empty_for_clean_text():
    text = "Entry level role building software."
    triggered = evaluate_red_flags(text, AUTO_SKIP_FLAGS, is_entry_level=True)
    assert triggered == []


def test_evaluate_red_flags_unrecognized_flag_is_skipped_not_errored():
    triggered = evaluate_red_flags("Some text.", ["completely novel red flag phrase"], is_entry_level=False)
    assert triggered == []
