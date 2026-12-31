import pytest

from app.services.llm_review import LLMReviewUnavailable, _local_url


def test_local_llm_url_requires_loopback_ip():
    assert _local_url("http://127.0.0.1:1234/v1") == "http://127.0.0.1:1234/v1"


@pytest.mark.parametrize("url", [
    "https://127.0.0.1:1234/v1",
    "http://localhost:1234/v1",
    "http://192.168.1.9:1234/v1",
    "http://example.com/v1",
])
def test_local_llm_url_rejects_non_literal_loopback(url):
    with pytest.raises(LLMReviewUnavailable):
        _local_url(url)
