"""LangChain tools backed by Broodline Django models.

Tools use the same health rules and services as the web pages, so the agent
cannot log an inspection or start a treatment that the forms would refuse.
"""

from __future__ import annotations

from datetime import date

from django.utils import timezone
from langchain.tools import tool

from apiary import health
from apiary.models import Hive, Yard
from apiary.services import RuleError, find_hive
from apiary.services import log_inspection as log_inspection_service
from apiary.services import start_treatment as start_treatment_service


def _today() -> date:
    return timezone.localdate()


def _parse_day(value: str) -> date | None:
    text = (value or "").strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise RuleError(f"'{text}' is not an ISO date (YYYY-MM-DD).") from None


def _flag_text(flags: list[health.Flag]) -> str:
    if not flags:
        return "no issues"
    return "; ".join(f"{f.level.upper()} {f.message}" for f in flags)


def _inspection_line(i) -> str:
    mites = f" · mites {i.mites_per_100}/100" if i.mites_per_100 is not None else ""
    cells = f" · {i.queen_cells} queen cells" if i.queen_cells else ""
    return (
        f"- {i.inspected_on}: queen {'seen' if i.queen_seen else 'not seen'}, "
        f"eggs {'yes' if i.eggs_seen else 'no'} · brood {i.brood_frames} · honey {i.honey_frames}"
        f"{cells}{mites} · {i.temperament}"
        f"{' · ' + i.notes if i.notes else ''}"
    )


@tool
def list_yards() -> str:
    """List apiary yards with how many live hives each holds."""
    yards = list(Yard.objects.all())
    if not yards:
        return "No yards yet."
    lines = []
    for yard in yards:
        live = yard.hives.exclude(status=Hive.Status.DEAD).count()
        place = f" · {yard.location}" if yard.location else ""
        lines.append(f"- {yard.name}{place} — {live} live hives")
    return "Yards:\n" + "\n".join(lines)


@tool
def list_hives(yard: str = "", status: str = "", attention_only: bool = False) -> str:
    """List hives with their flags, most urgent first.

    Args:
        yard: Optional yard name (case-insensitive).
        status: Optional status filter: active, queenless, or dead.
        attention_only: Only return hives that have at least one flag.
    """
    qs = Hive.objects.select_related("yard")
    if yard.strip():
        qs = qs.filter(yard__name__iexact=yard.strip())
    key = status.strip().lower()
    if key:
        if key not in Hive.Status.values:
            return "status must be active, queenless, or dead."
        qs = qs.filter(status=key)

    rows = health.board(qs, _today())
    if attention_only:
        rows = [r for r in rows if r.needs_attention]
    if not rows:
        return "No matching hives."
    lines = [
        f"- {r.hive.code} ({r.hive.yard.name}, {r.hive.status})"
        f"{' · next due ' + str(r.due) if r.due else ''} — {_flag_text(r.flags)}"
        for r in rows
    ]
    return "Hives:\n" + "\n".join(lines)


@tool
def brief_hive(code: str) -> str:
    """Brief one hive: status, queen, flags, next inspection, treatment, and recent history.

    Args:
        code: Hive code, e.g. H02.
    """
    try:
        hive = find_hive(code)
    except RuleError as exc:
        return str(exc)

    today = _today()
    flags = health.assess(hive, today)
    due = health.next_due(hive, today)
    treatment = hive.treatment_on(today)
    queen = "unknown age"
    if hive.queen_year:
        queen = f"{hive.queen_year} queen, {'marked' if hive.queen_marked else 'unmarked'}"

    lines = [
        f"Brief — {hive.code} ({hive.yard.name})",
        f"Status {hive.status} · {hive.boxes} boxes · {queen}",
        f"Flags: {_flag_text(flags)}",
    ]
    if due:
        lines.append(f"Next inspection due {due}")
    if treatment:
        lines.append(f"Treatment: {treatment.product} until {treatment.ends_on}")
    recent = list(hive.inspections.all()[:3])
    if recent:
        lines.append("Recent inspections:")
        lines.extend("  " + _inspection_line(i) for i in recent)
    else:
        lines.append("No inspections logged.")
    if hive.notes:
        lines.append(f"Hive notes: {hive.notes}")
    return "\n".join(lines)


@tool
def hive_history(code: str, limit: int = 6) -> str:
    """List a hive's inspections, newest first.

    Args:
        code: Hive code.
        limit: How many inspections to return (1-20).
    """
    try:
        hive = find_hive(code)
    except RuleError as exc:
        return str(exc)
    inspections = list(hive.inspections.all()[: max(1, min(limit, 20))])
    if not inspections:
        return f"No inspections for {hive.code}."
    return f"Inspections for {hive.code}:\n" + "\n".join(_inspection_line(i) for i in inspections)


@tool
def log_inspection(
    code: str,
    queen_seen: bool,
    eggs_seen: bool,
    brood_frames: int,
    honey_frames: int = 0,
    queen_cells: int = 0,
    temperament: str = "calm",
    mites_per_100: float | None = None,
    inspected_on: str = "",
    notes: str = "",
) -> str:
    """Log a hive inspection. Queen status updates automatically.

    Args:
        code: Hive code.
        queen_seen: Whether the queen herself was spotted.
        eggs_seen: Whether eggs were seen (proof of a laying queen in the last 3 days).
        brood_frames: Frames with brood (eggs, larvae, or capped).
        honey_frames: Frames of stored honey.
        queen_cells: Number of queen cells found.
        temperament: calm, nervous, or defensive.
        mites_per_100: Mites per 100 bees from a wash or sugar roll; omit if no wash.
        inspected_on: ISO date YYYY-MM-DD; defaults to today.
        notes: Short free-text notes.
    """
    try:
        hive = find_hive(code)
        today = _today()
        inspection, changes = log_inspection_service(
            hive,
            today=today,
            inspected_on=_parse_day(inspected_on),
            queen_seen=queen_seen,
            eggs_seen=eggs_seen,
            brood_frames=brood_frames,
            honey_frames=honey_frames,
            queen_cells=queen_cells,
            temperament=temperament,
            mites_per_100=mites_per_100,
            notes=notes,
        )
    except RuleError as exc:
        return f"Not logged: {exc}"

    hive.refresh_from_db()
    lines = [f"Logged inspection of {hive.code} on {inspection.inspected_on}."]
    lines.extend(changes)
    lines.append(f"Flags now: {_flag_text(health.assess(hive, today))}")
    return "\n".join(lines)


@tool
def start_treatment(code: str, product: str, days: int, started_on: str = "", notes: str = "") -> str:
    """Record a mite treatment that has started. Overlapping treatments are refused.

    Args:
        code: Hive code.
        product: Treatment product, e.g. "Oxalic acid vapour".
        days: Treatment length in days (1-90).
        started_on: ISO date YYYY-MM-DD; defaults to today. Cannot be in the future.
        notes: Optional notes.
    """
    try:
        hive = find_hive(code)
        treatment = start_treatment_service(
            hive,
            today=_today(),
            product=product,
            days=days,
            started_on=_parse_day(started_on),
            notes=notes,
        )
    except RuleError as exc:
        return f"Not started: {exc}"
    return f"Started {treatment.product} on {hive.code}: {treatment.started_on} to {treatment.ends_on}."


@tool
def inspection_round(yard: str = "") -> str:
    """Plan today's round: hives that are due, overdue, or have alerts, most urgent first.

    Args:
        yard: Optional yard name to limit the round.
    """
    today = _today()
    qs = Hive.objects.select_related("yard").exclude(status=Hive.Status.DEAD)
    if yard.strip():
        qs = qs.filter(yard__name__iexact=yard.strip())
    rows = [r for r in health.board(qs, today) if r.alerts or (r.due and r.due <= today)]
    if not rows:
        return f"Nothing due on {today}. Next up: " + _next_up(qs, today)

    lines = [f"Round for {today} — {len(rows)} hive{'s' if len(rows) != 1 else ''}:"]
    for n, row in enumerate(rows, start=1):
        lines.append(f"{n}. {row.hive.code} ({row.hive.yard.name}) — {_flag_text(row.flags)}")
    return "\n".join(lines)


def _next_up(qs, today: date) -> str:
    dues = sorted(
        (d, h.code) for h in qs if (d := health.next_due(h, today)) is not None
    )
    if not dues:
        return "no live hives."
    day, code = dues[0]
    return f"{code} on {day}."


ALL_TOOLS = [
    list_yards,
    list_hives,
    brief_hive,
    hive_history,
    log_inspection,
    start_treatment,
    inspection_round,
]
