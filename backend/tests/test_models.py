import pytest
from pydantic import ValidationError

from app.domain.models import Claim


def test_all_sample_records_parse(records):
    claims = [Claim.model_validate(r) for r in records]
    assert len(claims) == 50
    assert len({c.claim_id for c in claims}) == 50


def test_missing_required_field_is_rejected(records):
    del records[0]["incident"]["circumstances_text"]
    with pytest.raises(ValidationError):
        Claim.model_validate(records[0])


def test_wrong_type_is_rejected(records):
    records[0]["vehicle"]["drivable"] = "maybe"
    with pytest.raises(ValidationError):
        Claim.model_validate(records[0])


def test_unknown_fields_are_kept_not_rejected(records):
    records[0]["new_feed_field"] = "x"
    claim = Claim.model_validate(records[0])
    assert claim.model_dump()["new_feed_field"] == "x"
