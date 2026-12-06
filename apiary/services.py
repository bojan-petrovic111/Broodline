"""Write operations shared by the views and the agent tools."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from django.db import transaction

from .models import Hive, Inspection, Treatment

MAX_TREATMENT_DAYS = 90


class RuleError(ValueError):
    """A request that breaks an apiary rule. The message is safe to show."""


def find_hive(code: str) -> Hive:
    clean = code.strip().upper()
    try:
        return Hive.objects.select_related("yard").get(code=clean)
    except Hive.DoesNotExist:
        raise RuleError(f"Hive {clean or '(blank)'} was not found.") from None


def _bounded(name: str, value: int, low: int, high: int) -> int:
    if value < low or value > high:
        raise RuleError(f"{name} must be between {low} and {high}.")
    return value


@transaction.atomic
def log_inspection(
    hive: Hive,
    *,
    today: date,
    queen_seen: bool,
    eggs_seen: bool,
    brood_frames: int,
    honey_frames: int = 0,
    queen_cells: int = 0,
    temperament: str = Inspection.Temperament.CALM,
    mites_per_100: Decimal | float | str | None = None,
    inspected_on: date | None = None,
    notes: str = "",
) -> tuple[Inspection, list[str]]:
    """Record an inspection and update queen status.

    Returns the inspection and a list of status changes it caused.
    """
    if hive.status == Hive.Status.DEAD:
        raise RuleError(f"{hive.code} is marked dead; reactivate it before logging inspections.")

    day = inspected_on or today
    if day > today:
        raise RuleError("Inspection date cannot be in the future.")

    temper = (temperament or Inspection.Temperament.CALM).strip().lower()
    if temper not in Inspection.Temperament.values:
        raise RuleError("temperament must be calm, nervous, or defensive.")

    mites = None
    if mites_per_100 is not None and mites_per_100 != "":
        try:
            mites = Decimal(str(mites_per_100)).quantize(Decimal("0.1"))
        except InvalidOperation:
            raise RuleError("mites_per_100 must be a number.") from None
        if mites < 0 or mites > 50:
            raise RuleError("mites_per_100 must be between 0 and 50.")

    inspection = Inspection.objects.create(
        hive=hive,
        inspected_on=day,
        queen_seen=bool(queen_seen),
        eggs_seen=bool(eggs_seen),
        brood_frames=_bounded("brood_frames", int(brood_frames), 0, 40),
        honey_frames=_bounded("honey_frames", int(honey_frames), 0, 40),
        queen_cells=_bounded("queen_cells", int(queen_cells), 0, 30),
        temperament=temper,
        mites_per_100=mites,
        notes=(notes or "").strip(),
    )
    return inspection, _update_queen_status(hive)


def _update_queen_status(hive: Hive) -> list[str]:
    """Two inspections in a row with no queen and no eggs mark the hive queenless."""
    recent = list(hive.inspections.all()[:2])
    if not recent:
        return []

    if recent[0].queenright_signs and hive.status == Hive.Status.QUEENLESS:
        hive.status = Hive.Status.ACTIVE
        hive.save(update_fields=["status", "updated_at"])
        return [f"{hive.code} is queenright again (status → active)."]

    if (
        len(recent) == 2
        and not any(i.queenright_signs for i in recent)
        and hive.status == Hive.Status.ACTIVE
    ):
        hive.status = Hive.Status.QUEENLESS
        hive.save(update_fields=["status", "updated_at"])
        return [
            f"{hive.code} had no queen or eggs on two inspections in a row (status → queenless)."
        ]
    return []


@transaction.atomic
def start_treatment(
    hive: Hive,
    *,
    today: date,
    product: str,
    days: int,
    started_on: date | None = None,
    notes: str = "",
) -> Treatment:
    """Start a mite treatment. Treatments on the same hive may not overlap."""
    if hive.status == Hive.Status.DEAD:
        raise RuleError(f"{hive.code} is marked dead; there is nothing to treat.")
    clean_product = (product or "").strip()
    if not clean_product:
        raise RuleError("product is required.")
    _bounded("days", int(days), 1, MAX_TREATMENT_DAYS)

    start = started_on or today
    if start > today:
        raise RuleError("Treatments are logged when they start, not in advance.")
    end = start + timedelta(days=int(days))

    clash = (
        hive.treatments.filter(started_on__lt=end, ends_on__gt=start)
        .order_by("started_on")
        .first()
    )
    if clash is not None:
        raise RuleError(
            f"{hive.code} already has {clash.product} from {clash.started_on} to {clash.ends_on}."
        )

    return Treatment.objects.create(
        hive=hive,
        product=clean_product,
        started_on=start,
        ends_on=end,
        notes=(notes or "").strip(),
    )
