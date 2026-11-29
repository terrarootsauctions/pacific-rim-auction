import pytest
from app.services import outreach_autopush as o


@pytest.mark.parametrize("cap,sent,rem", [(50, 0, 50), (50, 49, 1), (50, 50, 0), (50, 80, 0)])
def test_remaining_today(cap, sent, rem):
    assert o.remaining_today(cap, sent) == rem


@pytest.mark.parametrize("rem,per,n", [(50, 10, 10), (3, 10, 3), (0, 10, 0), (500, 500, 200)])
def test_batch_size(rem, per, n):
    assert o.batch_size(rem, per) == n
