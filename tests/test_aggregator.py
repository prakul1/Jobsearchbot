import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.adapters.base import JobPosting
from app.aggregator import aggregate
from app.db.base import Base
from app.db.models import ApplyType, Job


@pytest.fixture
def db_session():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()


def _posting(**overrides) -> JobPosting:
    defaults = dict(
        source="greenhouse",
        external_id="1",
        company="Acme Inc",
        title="Backend Engineer",
        location="Remote",
        description="desc",
        apply_url="https://example.com/1",
        apply_type=ApplyType.form,
    )
    defaults.update(overrides)
    return JobPosting(**defaults)


def test_new_posting_is_inserted(db_session):
    result = aggregate(db_session, [_posting()])
    assert result == {"new": 1, "seen": 0}
    assert db_session.query(Job).count() == 1


def test_same_source_and_external_id_is_not_duplicated(db_session):
    aggregate(db_session, [_posting()])
    result = aggregate(db_session, [_posting()])
    assert result == {"new": 0, "seen": 1}
    assert db_session.query(Job).count() == 1


def test_fuzzy_duplicate_across_sources_is_deduped(db_session):
    aggregate(db_session, [_posting(source="greenhouse", external_id="1")])
    result = aggregate(
        db_session,
        [
            _posting(
                source="adzuna",
                external_id="999",
                company="Acme Inc.",
                title="Backend Engineer ",
                location="Remote",
            )
        ],
    )
    assert result == {"new": 0, "seen": 1}
    assert db_session.query(Job).count() == 1


def test_different_title_is_not_deduped(db_session):
    aggregate(db_session, [_posting(source="greenhouse", external_id="1", title="Backend Engineer")])
    result = aggregate(
        db_session,
        [_posting(source="adzuna", external_id="2", title="Frontend Engineer")],
    )
    assert result == {"new": 1, "seen": 0}
    assert db_session.query(Job).count() == 2


def test_same_title_different_seniority_is_not_deduped(db_session):
    aggregate(
        db_session,
        [_posting(source="lever", external_id="1", title="Software Engineer, Internship - Infrastructure", location="New York, NY")],
    )
    result = aggregate(
        db_session,
        [_posting(source="lever", external_id="2", title="Software Engineer, New Grad - Infrastructure", location="New York, NY")],
    )
    assert result == {"new": 1, "seen": 0}
    assert db_session.query(Job).count() == 2


def test_senior_vs_unqualified_title_is_not_deduped(db_session):
    aggregate(
        db_session,
        [_posting(source="lever", external_id="1", title="Backend Software Engineer - Application Development", location="New York, NY")],
    )
    result = aggregate(
        db_session,
        [_posting(source="lever", external_id="2", title="Senior Backend Software Engineer - Application Development", location="New York, NY")],
    )
    assert result == {"new": 1, "seen": 0}
    assert db_session.query(Job).count() == 2


def test_similar_but_substantively_different_titles_are_not_deduped(db_session):
    aggregate(
        db_session,
        [_posting(source="lever", external_id="1", title="Forward Deployed Engineer, Finance [Office of the CTO]", location="New York, NY")],
    )
    result = aggregate(
        db_session,
        [_posting(source="lever", external_id="2", title="Forward Deployed Engineer, Compliance [Office of the CTO]", location="New York, NY")],
    )
    assert result == {"new": 1, "seen": 0}
    assert db_session.query(Job).count() == 2


def test_different_company_is_not_deduped(db_session):
    aggregate(db_session, [_posting(source="greenhouse", external_id="1", company="Acme Inc")])
    result = aggregate(
        db_session,
        [_posting(source="adzuna", external_id="2", company="Globex Corp")],
    )
    assert result == {"new": 1, "seen": 0}
    assert db_session.query(Job).count() == 2
