from datetime import timedelta

import pytest
from django.core.management import call_command

from apiary.agent import tools
from apiary.models import Hive, Treatment

from .conftest import SUMMER


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(tools, "_today", lambda: SUMMER)


def test_log_inspection_tool_reports_status_change(make_hive, inspect):
    hive = make_hive("R01")
    inspect(hive, SUMMER - timedelta(days=7), queen_seen=False, eggs_seen=False)

    reply = tools.log_inspection.invoke(
        {"code": "r01", "queen_seen": False, "eggs_seen": False, "brood_frames": 1,
         "temperament": "Defensive", "notes": "Roaring"}
    )
    assert f"Logged inspection of R01 on {SUMMER}" in reply
    assert "status → queenless" in reply
    assert "ALERT Queenless" in reply
    hive.refresh_from_db()
    assert hive.status == Hive.Status.QUEENLESS


def test_log_inspection_tool_explains_refusals(make_hive):
    make_hive("H01")
    assert tools.log_inspection.invoke(
        {"code": "ZZ9", "queen_seen": True, "eggs_seen": True, "brood_frames": 4}
    ) == "Not logged: Hive ZZ9 was not found."
    assert "not an ISO date" in tools.log_inspection.invoke(
        {"code": "H01", "queen_seen": True, "eggs_seen": True, "brood_frames": 4,
         "inspected_on": "last tuesday"}
    )
    assert "future" in tools.log_inspection.invoke(
        {"code": "H01", "queen_seen": True, "eggs_seen": True, "brood_frames": 4,
         "inspected_on": (SUMMER + timedelta(days=2)).isoformat()}
    )


def test_start_treatment_tool(make_hive):
    make_hive("H02")
    started = tools.start_treatment.invoke({"code": "H02", "product": "Oxalic", "days": 7})
    assert started == f"Started Oxalic on H02: {SUMMER} to {SUMMER + timedelta(days=7)}."
    again = tools.start_treatment.invoke({"code": "H02", "product": "Formic", "days": 7})
    assert again.startswith("Not started: H02 already has Oxalic")
    assert Treatment.objects.count() == 1


def test_inspection_round_orders_by_urgency(make_hive, inspect):
    healthy = make_hive("A01")
    inspect(healthy, SUMMER - timedelta(days=2))
    due = make_hive("B01")
    inspect(due, SUMMER - timedelta(days=7))
    swarm = make_hive("C01")
    inspect(swarm, SUMMER - timedelta(days=9), brood_frames=8, queen_cells=3)
    make_hive("D01", status=Hive.Status.DEAD)

    reply = tools.inspection_round.invoke({})
    lines = reply.splitlines()
    assert lines[0] == f"Round for {SUMMER} — 2 hives:"
    assert lines[1] == (
        "1. C01 (Orchard) — ALERT Inspection overdue by 2 days; "
        "ALERT Swarm risk: 3 queen cells with 8 brood frames"
    )
    assert lines[2] == "2. B01 (Orchard) — WATCH Inspection due today"


def test_quiet_round_names_the_next_hive(make_hive, inspect):
    hive = make_hive("A01")
    inspect(hive, SUMMER - timedelta(days=2))
    assert tools.inspection_round.invoke({}) == (
        f"Nothing due on {SUMMER}. Next up: A01 on {SUMMER + timedelta(days=5)}."
    )


def test_brief_and_list_hives(make_hive, inspect):
    hive = make_hive("H02", queen_year=2025)
    inspect(hive, SUMMER, mites_per_100="3.6", notes="Deformed wings seen")
    tools.start_treatment.invoke({"code": "H02", "product": "Formic pads", "days": 14})
    quiet = make_hive("H03")
    inspect(quiet, SUMMER)

    brief = tools.brief_hive.invoke({"code": "h02"})
    assert "Brief — H02 (Orchard)" in brief
    assert "2025 queen, unmarked" in brief
    assert "WATCH Mites 3.6/100 — Formic pads" in brief
    assert "Deformed wings seen" in brief

    listing = tools.list_hives.invoke({"attention_only": True})
    assert "H02" in listing and "H03" not in listing
    assert tools.list_hives.invoke({"status": "sleepy"}).startswith("status must be")
    assert tools.list_hives.invoke({"yard": "rooftop"}) == "No matching hives."


def test_seed_command_builds_demo_apiary(db):
    call_command("seed_hives")
    assert Hive.objects.count() == 6
    assert Hive.objects.get(code="R01").status == Hive.Status.QUEENLESS
    assert Hive.objects.get(code="R03").status == Hive.Status.DEAD
    assert Treatment.objects.filter(hive__code="R02").exists()
    assert "Orchard" in tools.list_yards.invoke({})

    call_command("seed_hives")  # second run is a no-op
    assert Hive.objects.count() == 6
