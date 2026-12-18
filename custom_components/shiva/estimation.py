"""Planning and cost estimation helpers.

The estimation model is deliberately simple and generic: a weekly planning
made of recurring slots (``jour=heures``, e.g. ``jeudi=3``). Any fixed weekly
pattern can be expressed with one slot per weekday; several slots on the same
day are summed.

For more complex rules (holidays, vacations, extra sessions), the estimates
are approximations: a manual correction could be added later as an option.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

DAY_NAMES: dict[str, int] = {
    "lundi": 0,
    "mardi": 1,
    "mercredi": 2,
    "jeudi": 3,
    "vendredi": 4,
    "samedi": 5,
    "dimanche": 6,
    # English aliases
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}

_SLOT_RE = re.compile(
    r"^(?P<day>[A-Za-zéè]+)\s*[:=]\s*(?P<hours>\d+(?:[.,]\d+)?)$"
)


def _day_index(day_token: str) -> int:
    """Resolve a day name (full or 4+ letter prefix) to a weekday index."""
    token = day_token.strip().lower()
    if token in DAY_NAMES:
        return DAY_NAMES[token]
    # Accept common prefixes: "jeu", "mercre", "sam", ...
    matches = {idx for name, idx in DAY_NAMES.items() if name.startswith(token)}
    if len(matches) == 1:
        return matches.pop()
    raise ValueError(f"Jour inconnu : {day_token!r}")


def parse_weekly_planning(text: str) -> dict[int, float]:
    """Parse a weekly planning string into ``{weekday index: hours}``.

    Accepted format: slots separated by commas, semicolons or new lines,
    each slot written as ``jour=heures`` or ``jour:heures``. Hours may be
    decimal with a dot (``2.5``) — the comma is the slot separator.
    Example: ``jeudi=3, samedi=1.5``.
    """
    planning: dict[int, float] = {}
    for part in re.split(r"[,;\n]+", text or ""):
        part = part.strip()
        if not part:
            continue
        match = _SLOT_RE.match(part)
        if match is None:
            raise ValueError(
                f"Créneau invalide : {part!r} (format attendu : jeudi=3)"
            )
        day = _day_index(match.group("day"))
        hours = float(match.group("hours").replace(",", "."))
        if hours <= 0:
            raise ValueError(f"Nombre d'heures invalide : {part!r}")
        planning[day] = planning.get(day, 0.0) + hours
    if not planning:
        raise ValueError("Planning hebdomadaire vide")
    return planning


def planning_hours_between(
    planning: dict[int, float], start: date, end: date
) -> float:
    """Sum planned hours for every day in ``[start, end]`` (inclusive)."""
    total = 0.0
    day = start
    while day <= end:
        total += planning.get(day.weekday(), 0.0)
        day += timedelta(days=1)
    return total


def month_bounds(day: date) -> tuple[date, date]:
    """Return (first day, last day) of the month containing ``day``."""
    last = calendar.monthrange(day.year, day.month)[1]
    return day.replace(day=1), day.replace(day=last)


def next_month_bounds(day: date) -> tuple[date, date]:
    """Return (first day, last day) of the month following ``day``'s."""
    if day.month == 12:
        year, month = day.year + 1, 1
    else:
        year, month = day.year, day.month + 1
    first = date(year, month, 1)
    return first, first.replace(day=calendar.monthrange(year, month)[1])


def compute_estimates(
    planning: dict[int, float],
    today: date,
    cumul_hours: float,
    prix_horaire: float,
    frais_fixes: float = 0.0,
    credit_impot: bool = False,
) -> dict[str, float]:
    """Compute estimated hours and costs for the current and next month.

    Current month: the hours consumed so far plus the remaining planned slots
    until the end of the month. The hours consumed so far are
    ``max(cumul_hours, planned slots since the start of the month)``:

    - Shiva invoices at the end of the month, so ``cumul_hours`` can lag
      behind reality (0 for most of the month) — the elapsed planned slots
      cover the sessions already done but not yet invoiced;
    - when Shiva did invoice mid-month, ``cumul_hours`` also covers any extra
      sessions outside the planning, and taking the max avoids double
      counting.

    Next month: every planned slot of the month.

    When ``credit_impot`` is set, the costs are divided by 2 (50% tax credit
    for personal services). Returns both the raw costs (``*_brut``) and the
    final ones (``*_net``).
    """
    first_day, current_end = month_bounds(today)
    planned_done = planning_hours_between(planning, first_day, today)
    remaining_current = planning_hours_between(
        planning, today + timedelta(days=1), current_end
    )
    hours_current = max(float(cumul_hours), planned_done) + remaining_current

    next_start, next_end = next_month_bounds(today)
    hours_next = planning_hours_between(planning, next_start, next_end)

    cost_current_brut = round(hours_current * prix_horaire + frais_fixes, 2)
    cost_next_brut = round(hours_next * prix_horaire + frais_fixes, 2)

    return {
        "hours_current": round(hours_current, 2),
        "hours_next": round(hours_next, 2),
        "cost_current_brut": cost_current_brut,
        "cost_next_brut": cost_next_brut,
        "cost_current_net": round(cost_current_brut / 2, 2) if credit_impot else cost_current_brut,
        "cost_next_net": round(cost_next_brut / 2, 2) if credit_impot else cost_next_brut,
    }
