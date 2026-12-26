"""Check the ETA against queued work and the remaining URL request budget."""

import pytest

from openlinx.services.status import eta_is_lower_bound, eta_seconds


@pytest.mark.parametrize(
    ("queued", "rate", "max_urls", "requested", "expected"),
    [
        (300, 2.0, 200, 100, 50),
        (300, 2.0, None, 100, 150),
        (12, 2.0, 200, 100, 6),
        (300, 2.0, 200, 200, 0),
        (300, 2.0, 200, 210, 0),
        (11, 3.0, None, 0, 4),
        (300, 0.0, 200, 100, None),
        (300, None, 200, 100, None),
    ],
)
def test_the_url_limit_caps_the_eta(
    queued: int, rate: float | None, max_urls: int | None, requested: int, expected: int | None
) -> None:
    assert eta_seconds(queued, rate, max_urls=max_urls, requested=requested) == expected


def test_the_eta_of_a_crawl_in_follow_links_mode_is_a_lower_bound() -> None:
    assert eta_is_lower_bound("links", max_depth=None, running=True)


def test_the_eta_of_a_list_mode_crawl_is_not_a_lower_bound() -> None:
    assert not eta_is_lower_bound("list", max_depth=0, running=True)


def test_a_positive_depth_allows_a_running_list_crawl_to_discover_urls() -> None:
    assert eta_is_lower_bound("list", max_depth=1, running=True)


def test_a_non_running_crawl_has_no_remaining_discovery() -> None:
    assert not eta_is_lower_bound("links", max_depth=None, running=False)
