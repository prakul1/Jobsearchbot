from app.db.models import ApplyType, Job
from app.scoring.rule_based import RuleBasedScorer


def make_job(**overrides) -> Job:
    defaults = dict(
        source="greenhouse",
        external_id="1",
        company="Acme Inc",
        title="LLM Engineer",
        location="Remote - India",
        description="Entry level role building RAG pipelines.",
        apply_url="https://example.com/1",
        apply_type=ApplyType.form,
    )
    defaults.update(overrides)
    return Job(**defaults)


def test_full_match_scores_maximum(sample_profile):
    job = make_job(
        title="LLM Engineer",
        location="Remote - India",
        description="Entry level role, junior friendly, building RAG pipelines.",
    )
    result = RuleBasedScorer().score(job, sample_profile)
    assert result.score == 100.0
    assert result.breakdown["role_match"]["priority"] == 1
    assert result.breakdown["seniority_match"]["points"] == 20.0
    assert result.breakdown["location_match"]["points"] == 30.0
    assert result.scam_risk_flag is False


def test_lower_priority_role_scores_fewer_points(sample_profile):
    job = make_job(title="Data Analyst", location="Chandigarh", description="Entry level analyst role.")
    result = RuleBasedScorer().score(job, sample_profile)
    assert result.breakdown["role_match"]["priority"] == 4
    assert result.breakdown["role_match"]["points"] == 12.5  # 50 / 4


def test_no_role_match_scores_zero(sample_profile):
    job = make_job(title="Sales Executive", location="Remote - India", description="Sell things.")
    result = RuleBasedScorer().score(job, sample_profile)
    assert result.score == 0.0
    assert result.breakdown["role_match"]["matched_keywords"] == []


def test_remote_location_matches_when_open_to_remote(sample_profile):
    job = make_job(title="Python Developer", location="Remote", description="")
    result = RuleBasedScorer().score(job, sample_profile)
    assert result.breakdown["location_match"]["points"] == 30.0


def test_unmatched_location_scores_no_location_points(sample_profile):
    job = make_job(title="Python Developer", location="Berlin, Germany", description="")
    result = RuleBasedScorer().score(job, sample_profile)
    assert result.breakdown["location_match"]["points"] == 0.0


def test_missing_seniority_terms_scores_no_seniority_points(sample_profile):
    job = make_job(
        title="LLM Engineer",
        location="Remote - India",
        description="10+ years experience required, staff level.",
    )
    result = RuleBasedScorer().score(job, sample_profile)
    assert result.breakdown["seniority_match"]["points"] == 0.0


def test_government_id_request_sets_scam_flag(sample_profile):
    job = make_job(
        title="LLM Engineer",
        description="Entry level. Please upload a copy of your passport to proceed.",
    )
    result = RuleBasedScorer().score(job, sample_profile)
    assert result.scam_risk_flag is True
    assert any("government ID" in reason for reason in result.flag_reasons)


def test_payment_request_sets_scam_flag(sample_profile):
    job = make_job(
        title="LLM Engineer",
        description="Entry level. A refundable deposit is required before onboarding.",
    )
    result = RuleBasedScorer().score(job, sample_profile)
    assert result.scam_risk_flag is True


def test_implausible_salary_for_entry_level_sets_scam_flag(sample_profile):
    job = make_job(
        title="LLM Engineer",
        description="Entry level fresher role. Salary: 80 LPA.",
    )
    result = RuleBasedScorer().score(job, sample_profile)
    assert result.scam_risk_flag is True


def test_clean_job_description_has_no_flags(sample_profile):
    job = make_job(title="LLM Engineer", description="Entry level role, junior friendly.")
    result = RuleBasedScorer().score(job, sample_profile)
    assert result.scam_risk_flag is False
    assert result.flag_reasons == []
