from app.executor.sensitive_fields import label_requests_sensitive_info


def test_flags_passport():
    assert label_requests_sensitive_info("Please upload a copy of your passport")


def test_flags_bank_account():
    assert label_requests_sensitive_info("Bank Account Number")


def test_flags_ssn():
    assert label_requests_sensitive_info("SSN")


def test_does_not_flag_normal_field():
    assert not label_requests_sensitive_info("First Name")


def test_does_not_flag_resume_upload():
    assert not label_requests_sensitive_info("Resume/CV")
