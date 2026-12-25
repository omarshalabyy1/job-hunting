r"""not_for_egypt on the location texts the audit of 2026-11-22 found it got wrong, and the ones it must keep getting right.
Run: .venv\Scripts\python -m pytest tests/test_eligibility_regions.py"""
import pytest

from job_hunting.config import place_of
from job_hunting.eligibility import not_for_egypt


def barred(location, source="greenhouse", payload=None):
    return not_for_egypt(source, location, place_of(location) or "Unknown location", payload or {}) is not None


@pytest.mark.parametrize("location", [
    "Europe, Middle East and Africa", "Europe, Middle East & Africa", "Remote - Europe & Middle East", "Remote - Europe, Africa",
    "Remote (Europe/MENA)", "London (Remote, EMEA)", "Remote, Germany or Egypt", "Cairo or Remote - Europe", "Remote - Middle East",
    "Remote - Worldwide except US", "Remote (worldwide)", "Anywhere", "Remote", "Dubai, UAE", "Riyadh, Saudi Arabia", "Cairo, Egypt",
])
def test_a_job_open_to_someone_in_cairo_is_kept(location):
    assert not barred(location)


@pytest.mark.parametrize("location", [
    "Remote - Europe", "London, UK", "Remote - UK", "Remote - US", "United States (Remote)", "Toronto, Canada", "Alexandria, VA",
    "Remote (US or Canada)", "Remote - EU", "Remote - Americas", "Remote - North America", "Remote - LATAM", "Remote - APAC",
])
def test_a_job_tied_to_a_region_outside_egypt_is_barred(location):
    assert barred(location)


def test_a_board_field_still_decides_alone():
    assert barred("Remote", "freehire", {"countries": ["US"]})
    assert not barred("Remote", "freehire", {"countries": ["EG", "US"]})
    assert not barred("Europe, Africa", "himalayas")
    assert barred("United States", "himalayas")
