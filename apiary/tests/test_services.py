from datetime import date, timedelta

import pytest

from apiary import health
from apiary.models import Hive
from apiary.services import RuleError, log_inspection, start_treatment

from .conftest import SUMMER


def test_two_inspections_without_queen_signs_mark_queenless(make_hive, inspect):
    hive = make_hive()
    _, changes = inspect(hive, date(2026, 7, 1), queen_seen=False, eggs_seen=False)
    assert changes == []
    hive.refresh_from_db()
    assert hive.status == Hive.Status.ACTIVE
    assert ("queen", "watch") in [(f.code, f.level) for f in health.assess(hive, date(2026, 7, 2))]

    _, changes = inspect(hive, date(2026, 7, 8), queen_seen=False, eggs_seen=False, brood_frames=1)
    hive.refresh_from_db()
    assert hive.status == Hive.Status.QUEENLESS
    assert "queenless" in changes[0]

    _, changes = inspect(hive, SUMMER, queen_seen=False, eggs_seen=True)
    hive.refresh_from_db()
    assert hive.status == Hive.Status.ACTIVE
    assert "queenright again" in changes[0]


def test_eggs_alone_count_as_queenright(make_hive, inspect):
    hive = make_hive()
    inspect(hive, date(2026, 7, 1), queen_seen=False, eggs_seen=True)
    inspect(hive, date(2026, 7, 8), queen_seen=False, eggs_seen=True)
    hive.refresh_from_db()
    assert hive.status == Hive.Status.ACTIVE


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"inspected_on": SUMMER + timedelta(days=1)}, "future"),
        ({"brood_frames": 41}, "brood_frames must be between 0 and 40"),
        ({"queen_cells": -1}, "queen_cells must be between 0 and 30"),
        ({"temperament": "grumpy"}, "temperament must be"),
        ({"mites_per_100": "lots"}, "must be a number"),
        ({"mites_per_100": 51}, "between 0 and 50"),
    ],
)
def test_inspection_input_is_checked(make_hive, fields, message):
    hive = make_hive()
    base = {"queen_seen": True, "eggs_seen": True, "brood_frames": 5}
    with pytest.raises(RuleError, match=message):
        log_inspection(hive, today=SUMMER, **{**base, **fields})
    assert hive.inspections.count() == 0


def test_dead_hives_take_no_inspections_or_treatments(make_hive):
    hive = make_hive(status=Hive.Status.DEAD)
    with pytest.raises(RuleError, match="marked dead"):
        log_inspection(hive, today=SUMMER, queen_seen=True, eggs_seen=True, brood_frames=4)
    with pytest.raises(RuleError, match="nothing to treat"):
        start_treatment(hive, today=SUMMER, product="Oxalic", days=7)


def test_treatments_cannot_overlap(make_hive):
    hive = make_hive()
    first = start_treatment(hive, today=SUMMER, product=" Formic pads ", days=14,
                            started_on=SUMMER - timedelta(days=2))
    assert first.product == "Formic pads"
    assert first.ends_on == date(2026, 7, 27)
    assert first.active_on(SUMMER)
    assert not first.active_on(first.ends_on)

    with pytest.raises(RuleError, match="already has Formic pads from 2026-07-13 to 2026-07-27"):
        start_treatment(hive, today=SUMMER, product="Oxalic", days=7)

    later = date(2026, 7, 27)
    second = start_treatment(hive, today=later, product="Oxalic", days=7)
    assert second.started_on == later


def test_treatment_rules(make_hive):
    hive = make_hive()
    with pytest.raises(RuleError, match="not in advance"):
        start_treatment(hive, today=SUMMER, product="Oxalic", days=7,
                        started_on=SUMMER + timedelta(days=1))
    with pytest.raises(RuleError, match="days must be between 1 and 90"):
        start_treatment(hive, today=SUMMER, product="Oxalic", days=0)
    with pytest.raises(RuleError, match="product is required"):
        start_treatment(hive, today=SUMMER, product="  ", days=7)
