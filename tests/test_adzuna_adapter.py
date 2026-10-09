from app.adapters.adzuna import AdzunaAdapter
from app.adapters.rate_limit import MonthlyCallLimiter
from app.db.models import ApplyType

SAMPLE_RESPONSE = {
    "results": [
        {
            "id": 999,
            "title": "LLM Engineer",
            "company": {"display_name": "Acme Inc"},
            "location": {"display_name": "Remote"},
            "description": "Build <b>LLM</b> pipelines.",
            "redirect_url": "https://example.com/jobs/999",
            "created": "2026-08-15T12:00:00Z",
        }
    ]
}


def _configured_adapter(tmp_path, mocker, keywords="LLM Engineer", location="Remote"):
    mocker.patch("app.adapters.adzuna.settings.adzuna_app_id", "test-id")
    mocker.patch("app.adapters.adzuna.settings.adzuna_app_key", "test-key")
    limiter = MonthlyCallLimiter(tmp_path / "usage.json", monthly_limit=1000)
    return AdzunaAdapter(keywords, location, limiter=limiter), limiter


def test_fetch_maps_fields_correctly(tmp_path, mocker):
    adapter, limiter = _configured_adapter(tmp_path, mocker)
    mocker.patch("app.adapters.adzuna.get_json", return_value=SAMPLE_RESPONSE)

    postings = adapter.fetch()

    assert len(postings) == 1
    posting = postings[0]
    assert posting.source == "adzuna"
    assert posting.external_id == "999"
    assert posting.company == "Acme Inc"
    assert posting.title == "LLM Engineer"
    assert posting.location == "Remote"
    assert posting.description == "Build LLM pipelines."
    assert posting.apply_url == "https://example.com/jobs/999"
    assert posting.apply_type == ApplyType.form
    assert limiter.remaining() == 999


def test_fetch_skipped_when_credentials_missing(mocker):
    mocker.patch("app.adapters.adzuna.settings.adzuna_app_id", "")
    mocker.patch("app.adapters.adzuna.settings.adzuna_app_key", "")
    get_json = mocker.patch("app.adapters.adzuna.get_json")

    adapter = AdzunaAdapter("LLM Engineer", "Remote")
    assert adapter.fetch() == []
    get_json.assert_not_called()


def test_fetch_skipped_when_monthly_limit_exhausted(tmp_path, mocker):
    adapter, limiter = _configured_adapter(tmp_path, mocker)
    for _ in range(1000):
        limiter.record_call()
    get_json = mocker.patch("app.adapters.adzuna.get_json")

    assert adapter.fetch() == []
    get_json.assert_not_called()


def test_call_is_recorded_even_on_http_error(tmp_path, mocker):
    adapter, limiter = _configured_adapter(tmp_path, mocker)
    mocker.patch("app.adapters.adzuna.get_json", side_effect=RuntimeError("boom"))

    assert adapter.fetch() == []
    assert limiter.remaining() == 999
