from app.adapters.lever import LeverAdapter
from app.db.models import ApplyType

SAMPLE_RESPONSE = [
    {
        "id": "abc-123",
        "text": "Administrative Business Partner",
        "categories": {"location": "London, United Kingdom", "team": "Administrative"},
        "hostedUrl": "https://jobs.lever.co/acme/abc-123",
        "applyUrl": "https://jobs.lever.co/acme/abc-123/apply",
        "createdAt": 1711403416463,
        "descriptionPlain": "A world-changing company.",
    }
]


def test_fetch_maps_fields_correctly(mocker):
    mocker.patch("app.adapters.lever.get_json", return_value=SAMPLE_RESPONSE)

    adapter = LeverAdapter("acme", company_name="Acme Inc")
    postings = adapter.fetch()

    assert len(postings) == 1
    posting = postings[0]
    assert posting.source == "lever"
    assert posting.external_id == "abc-123"
    assert posting.company == "Acme Inc"
    assert posting.title == "Administrative Business Partner"
    assert posting.location == "London, United Kingdom"
    assert posting.description == "A world-changing company."
    assert posting.apply_url == "https://jobs.lever.co/acme/abc-123/apply"
    assert posting.apply_type == ApplyType.form
    assert posting.posted_date is not None
    assert posting.posted_date.year == 2024


def test_fetch_falls_back_to_hosted_url_when_no_apply_url(mocker):
    job = dict(SAMPLE_RESPONSE[0])
    del job["applyUrl"]
    mocker.patch("app.adapters.lever.get_json", return_value=[job])

    adapter = LeverAdapter("acme")
    postings = adapter.fetch()
    assert postings[0].apply_url == "https://jobs.lever.co/acme/abc-123"


def test_fetch_returns_empty_list_on_http_error(mocker):
    mocker.patch("app.adapters.lever.get_json", side_effect=RuntimeError("boom"))
    adapter = LeverAdapter("acme")
    assert adapter.fetch() == []
