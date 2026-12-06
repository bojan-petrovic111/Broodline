"""Hive health rules shared by the board, the hive pages, and the agent tools.

Everything takes ``today`` as an argument so the rules are easy to test.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from .models import Hive

SEASON_MONTHS = range(4, 10)  # April–September
SEASON_INTERVAL_DAYS = 7
OFF_SEASON_INTERVAL_DAYS = 21

MITE_WATCH = Decimal("2.0")
MITE_TREAT = Decimal("3.0")
WASH_MAX_AGE_DAYS = 45  # older washes are too stale to judge mite load

SWARM_BROOD_FRAMES = 6

ALERT = "alert"
WATCH = "watch"


@dataclass(frozen=True)
class Flag:
    code: str
    level: str
    message: str

    @property
    def is_alert(self) -> bool:
        return self.level == ALERT


def inspection_interval(day: date) -> int:
    """Days between inspections: weekly in season, every three weeks otherwise."""
    return SEASON_INTERVAL_DAYS if day.month in SEASON_MONTHS else OFF_SEASON_INTERVAL_DAYS


def next_due(hive: Hive, today: date) -> date | None:
    """When the hive should next be opened. Dead hives are never due."""
    if hive.status == Hive.Status.DEAD:
        return None
    last = hive.latest_inspection()
    if last is None:
        return today
    return last.inspected_on + timedelta(days=inspection_interval(last.inspected_on))


def assess(hive: Hive, today: date) -> list[Flag]:
    """Return the hive's open issues, alerts first."""
    if hive.status == Hive.Status.DEAD:
        return []

    flags: list[Flag] = []
    last = hive.latest_inspection()

    due = next_due(hive, today)
    if last is None:
        flags.append(Flag("due", WATCH, "Never inspected"))
    elif due < today:
        late = (today - due).days
        flags.append(
            Flag("overdue", ALERT, f"Inspection overdue by {late} day{'s' if late != 1 else ''}")
        )
    elif due == today:
        flags.append(Flag("due", WATCH, "Inspection due today"))

    if hive.status == Hive.Status.QUEENLESS:
        flags.append(Flag("queen", ALERT, "Queenless — requeen or combine"))
    elif last is not None and not last.queenright_signs:
        flags.append(Flag("queen", WATCH, f"No queen or eggs seen on {last.inspected_on}"))

    if last is not None and last.queen_cells:
        cells = last.queen_cells
        noun = "queen cell" if cells == 1 else "queen cells"
        if last.brood_frames >= SWARM_BROOD_FRAMES:
            flags.append(
                Flag(
                    "swarm",
                    ALERT,
                    f"Swarm risk: {cells} {noun} with {last.brood_frames} brood frames",
                )
            )
        else:
            flags.append(Flag("swarm", WATCH, f"{cells} {noun} — possible supersedure"))

    wash = hive.latest_wash()
    if wash is not None and (today - wash.inspected_on).days <= WASH_MAX_AGE_DAYS:
        mites = wash.mites_per_100
        treatment = hive.treatment_on(today)
        if mites >= MITE_TREAT and treatment is None:
            flags.append(Flag("mites", ALERT, f"Mites {mites}/100 — treat"))
        elif mites >= MITE_TREAT:
            flags.append(
                Flag("mites", WATCH, f"Mites {mites}/100 — {treatment.product} until {treatment.ends_on}")
            )
        elif mites >= MITE_WATCH:
            flags.append(Flag("mites", WATCH, f"Mites {mites}/100 — wash again soon"))

    if last is not None and last.temperament == last.Temperament.DEFENSIVE:
        flags.append(Flag("temper", WATCH, "Defensive at last inspection"))

    return sorted(flags, key=lambda f: 0 if f.is_alert else 1)


@dataclass(frozen=True)
class HiveStatus:
    hive: Hive
    flags: list[Flag]
    due: date | None

    @property
    def alerts(self) -> list[Flag]:
        return [f for f in self.flags if f.is_alert]

    @property
    def needs_attention(self) -> bool:
        return bool(self.flags)


def board(hives, today: date) -> list[HiveStatus]:
    """Assess hives and sort the ones needing work first."""
    rows = [HiveStatus(h, assess(h, today), next_due(h, today)) for h in hives]
    return sorted(
        rows,
        key=lambda r: (
            r.hive.status == Hive.Status.DEAD,
            -len(r.alerts),
            -len(r.flags),
            r.due or date.max,
            r.hive.code,
        ),
    )
