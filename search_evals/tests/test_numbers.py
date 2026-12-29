"""Made-up numbers only."""
import pytest

from provider_search.pipelines.numbers import find, one

FORMS = ["5555550123", "555-555-0123", "555.555.0123", "555 555 0123", "(555) 555-0123", "(555)555-0123", "555/555-0123", "+1 555 555 0123", "+15555550123", "1-555-555-0123", "15555550123", "1 (555) 555-0123", "555-555-0123 x204",
         "(555) 555-0123 ext. 12", "555-555-0123, extension 9", "555 - 555 - 0123", "555\u2013555\u20130123", "555555 0123", "555 555 01 23", "5 5 5 5 5 5 0 1 2 3"]


@pytest.mark.parametrize("form", FORMS)
def test_every_form_becomes_the_same_digits(form):
    assert one(form) == "5555550123"
    full, seven, rest = find(f"who called me from {form}, thanks")
    assert (full, seven) == (["5555550123"], []) and "thanks" in rest and "555" not in rest


@pytest.mark.parametrize("form", ["1234567893", "1234 567 893", "1234-567-893", "123 456 7893", "NPI#1234567893", "npi: 1234567893", "1 2 3 4 5 6 7 8 9 3"])
def test_npis(form):
    assert one(form) == "1234567893"


def test_seven_digits_are_not_a_full_number():
    assert find("call 555-0123 please")[:2] == ([], ["5550123"]) and find("5550123")[:2] == ([], ["5550123"])


def test_other_numbers_stay():
    for text in ("dentist 94089", "94089-1234", "12 Main St Apt 4, 94089", "555-555-012", "555-555-01234", "Medicare 2026", "within 10 miles of 77002"):
        full, seven, rest = find(text)
        assert (full, seven) == ([], []), text
    assert find("94089 555-555-0123")[0] == ["5555550123"] and "94089" in find("94089 555-555-0123")[2]
    assert find("555-555-0123 or 555-555-0199")[0] == ["5555550123", "5555550199"]


def test_a_digit_is_never_changed_or_filled_in():
    assert one("555-555-012") == "555555012" and one("555-555-01239") == "55555501239"
