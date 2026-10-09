from app.adapters.greenhouse import GreenhouseAdapter
from app.db.models import ApplyType

SAMPLE_RESPONSE = {
    "jobs": [
        {
            "id": 12345,
            "title": "Backend Engineer",
            "location": {"name": "Remote - US"},
            "content": "<p>We are hiring a <b>Backend Engineer</b>.</p>",
            "absolute_url": "https://boards.greenhouse.io/acme/jobs/12345",
            "updated_at": "2026-08-01T10:00:00-04:00",
            "first_published": "2026-07-28T09:00:00-04:00",
        },
        {
            "id": 67890,
            "title": "Data Scientist",
            "location": {"name": "New York, NY"},
            "content": "<p>Analyze data.</p>",
            "absolute_url": "https://boards.greenhouse.io/acme/jobs/67890",
            "updated_at": "2026-08-02T10:00:00-04:00",
        },
    ]
}


def test_fetch_maps_fields_correctly(mocker):
    mocker.patch("app.adapters.greenhouse.get_json", return_value=SAMPLE_RESPONSE)

    adapter = GreenhouseAdapter("acme", company_name="Acme Inc")
    postings = adapter.fetch()

    assert len(postings) == 2
    first = postings[0]
    assert first.source == "greenhouse"
    assert first.external_id == "12345"
    assert first.company == "Acme Inc"
    assert first.title == "Backend Engineer"
    assert first.location == "Remote - US"
    assert "Backend Engineer" in first.description
    assert "<b>" not in first.description
    assert first.apply_url == "https://boards.greenhouse.io/acme/jobs/12345"
    assert first.apply_type == ApplyType.form
    assert first.posted_date is not None
    assert first.posted_date.year == 2026 and first.posted_date.month == 7


def test_fetch_defaults_company_name_to_slug(mocker):
    mocker.patch("app.adapters.greenhouse.get_json", return_value={"jobs": []})
    adapter = GreenhouseAdapter("acme")
    assert adapter.company_name == "acme"
    assert adapter.fetch() == []


def test_fetch_returns_empty_list_on_http_error(mocker):
    mocker.patch("app.adapters.greenhouse.get_json", side_effect=RuntimeError("boom"))
    adapter = GreenhouseAdapter("acme")
    assert adapter.fetch() == []
