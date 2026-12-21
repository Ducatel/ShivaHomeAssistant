"""Unit tests for the planning/cost estimation helpers."""

from __future__ import annotations

from datetime import date

import pytest

from custom_components.shiva.estimation import (
    compute_estimates,
    month_bounds,
    next_month_bounds,
    parse_weekly_planning,
    planning_hours_between,
)


def test_parse_simple_slot():
    assert parse_weekly_planning("jeudi=3") == {3: 3.0}


def test_parse_multiple_slots_and_decimal():
    # Note: the comma is the slot separator, decimals use a dot
    planning = parse_weekly_planning("jeudi=3, samedi=1.5 ; lundi=2.25")
    assert planning == {3: 3.0, 5: 1.5, 0: 2.25}


def test_parse_colon_separator_and_newlines():
    planning = parse_weekly_planning("mercredi:2\nvendredi: 4")
    assert planning == {2: 2.0, 4: 4.0}


def test_parse_same_day_slots_are_summed():
    assert parse_weekly_planning("jeudi=1.5, jeudi=1.5") == {3: 3.0}


def test_parse_english_days_and_prefixes():
    assert parse_weekly_planning("thursday=2") == {3: 2.0}
    assert parse_weekly_planning("jeu=2, sam=1") == {3: 2.0, 5: 1.0}


def test_parse_invalid_slot_raises():
    with pytest.raises(ValueError):
        parse_weekly_planning("jeudi trois")
    with pytest.raises(ValueError):
        parse_weekly_planning("foo=3")
    with pytest.raises(ValueError):
        parse_weekly_planning("jeudi=0")
    with pytest.raises(ValueError):
        parse_weekly_planning("jeudi=-2")
    with pytest.raises(ValueError):
        parse_weekly_planning("jeudi=")
    with pytest.raises(ValueError):
        parse_weekly_planning("   ")
    with pytest.raises(ValueError):
        parse_weekly_planning(",;;,")  # separators only


def test_parse_is_case_insensitive_and_tolerates_whitespace():
    assert parse_weekly_planning("  JEUDI = 3  ") == {3: 3.0}
    assert parse_weekly_planning("Jeudi=3,\n\tSamedi=1.5") == {3: 3.0, 5: 1.5}


def test_parse_ambiguous_prefix_raises():
    # 'm' matches both 'mardi' and 'monday', 's' matches several days
    with pytest.raises(ValueError, match="inconnu"):
        parse_weekly_planning("m=2")
    with pytest.raises(ValueError, match="inconnu"):
        parse_weekly_planning("s=1")


def test_parse_large_hours_value():
    assert parse_weekly_planning("dimanche=12.5") == {6: 12.5}


def test_hours_between_counts_weekday_occurrences():
    planning = {3: 3.0}  # 3h each Thursday
    # December 2026: Thursdays are the 3, 10, 17, 24, 31
    assert planning_hours_between(planning, date(2026, 12, 1), date(2026, 12, 31)) == 15.0
    # From Dec 5 (Saturday) to Dec 31: Thursdays 10, 17, 24, 31
    assert planning_hours_between(planning, date(2026, 12, 5), date(2026, 12, 31)) == 12.0


def test_month_bounds():
    assert month_bounds(date(2026, 12, 18)) == (date(2026, 12, 1), date(2026, 12, 31))
    assert month_bounds(date(2028, 2, 10)) == (date(2028, 2, 1), date(2028, 2, 29))


def test_next_month_bounds_including_year_rollover():
    assert next_month_bounds(date(2026, 12, 18)) == (date(2027, 1, 1), date(2027, 1, 31))
    assert next_month_bounds(date(2026, 1, 5)) == (date(2026, 2, 1), date(2026, 2, 28))


def test_estimated_cost_for_user_case():
    """3h every Thursday: cost = hours * price + fixed fees."""
    planning = parse_weekly_planning("jeudi=3")
    prix, frais = 20.0, 15.0
    hours = planning_hours_between(planning, date(2026, 12, 1), date(2026, 12, 31))
    assert hours == 15.0
    assert hours * prix + frais == 315.0


def test_compute_estimates_without_credit_impot():
    """December 2026 has 5 Thursdays (3, 10, 17, 24, 31); Dec 10 is a Thursday."""
    planning = parse_weekly_planning("jeudi=3")
    estimates = compute_estimates(
        planning, date(2026, 12, 10), cumul_hours=3.0,
        prix_horaire=20.0, frais_fixes=15.0,
    )
    # Elapsed planned slots (Dec 1-10): Thursdays 3 and 10 -> 6h. cumul (3h)
    # lags behind: max(3, 6) = 6h + remaining Thursdays (17, 24, 31) = 15h.
    assert estimates["hours_current"] == 15.0
    assert estimates["cost_current_brut"] == 315.0
    assert estimates["cost_current_net"] == 315.0
    # January 2027 has 4 Thursdays: 7, 14, 21, 28
    assert estimates["hours_next"] == 12.0
    assert estimates["cost_next_net"] == 255.0


def test_compute_estimates_covers_uninvoiced_hours():
    """When Shiva has not invoiced yet (cumul=0), elapsed slots still count."""
    planning = parse_weekly_planning("jeudi=3")
    estimates = compute_estimates(
        planning, date(2026, 12, 10), cumul_hours=0.0,
        prix_horaire=20.0, frais_fixes=15.0,
    )
    assert estimates["hours_current"] == 15.0


def test_compute_estimates_extra_billed_hours_are_kept():
    """Extra sessions billed by Shiva are not lost to the planning."""
    planning = parse_weekly_planning("jeudi=3")
    estimates = compute_estimates(
        planning, date(2026, 12, 10), cumul_hours=9.0,
        prix_horaire=20.0, frais_fixes=15.0,
    )
    # max(9, 6) = 9h consumed + 9h remaining = 18h
    assert estimates["hours_current"] == 18.0


def test_compute_estimates_with_credit_impot_divides_by_two():
    planning = parse_weekly_planning("jeudi=3")
    estimates = compute_estimates(
        planning, date(2026, 12, 10), cumul_hours=3.0,
        prix_horaire=20.0, frais_fixes=15.0, credit_impot=True,
    )
    assert estimates["cost_current_brut"] == 315.0
    assert estimates["cost_current_net"] == 157.5
    assert estimates["cost_next_net"] == 127.5
    # Raw costs stay available for the attributes
    assert estimates["cost_current_brut"] == 315.0
