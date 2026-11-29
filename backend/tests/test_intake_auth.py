import pytest
from app.services.intake_auth import token_ok


@pytest.mark.parametrize("given,expected,ok", [("s3cret", "s3cret", True), ("wrong", "s3cret", False),
                                               ("", "s3cret", False), (None, "s3cret", False),
                                               ("x", "", False), ("", "", False), (None, None, False)])
def test_token_ok(given, expected, ok):
    assert token_ok(given, expected) is ok
