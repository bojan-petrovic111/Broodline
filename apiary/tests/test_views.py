from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apiary.models import Hive, Inspection, Treatment


@pytest.fixture
def today():
    return timezone.localdate()


def inspection_post(day, **fields):
    data = {
        "inspected_on": day.isoformat(),
        "queen_seen": "on",
        "eggs_seen": "on",
        "brood_frames": 5,
        "honey_frames": 4,
        "queen_cells": 0,
        "temperament": "calm",
        "mites_per_100": "",
        "notes": "",
    }
    data.update(fields)
    return {k: v for k, v in data.items() if v is not None}


def test_board_lists_hives_with_flags(client, make_hive, inspect, today):
    healthy = make_hive("H01")
    inspect(healthy, today)
    swarmy = make_hive("H02")
    inspect(swarmy, today, brood_frames=8, queen_cells=2)

    response = client.get(reverse("apiary:board"))
    assert response.status_code == 200
    body = response.content.decode()
    assert "Broodline" in body
    assert "Swarm risk: 2 queen cells with 8 brood frames" in body
    assert body.index("H02") < body.index("H01")  # urgent hive first

    focused = client.get(reverse("apiary:board"), {"attention": "1"})
    assert "H02" in focused.content.decode()
    assert "H01" not in focused.content.decode()


def test_create_hive_uppercases_code(client, yard):
    response = client.post(
        reverse("apiary:create"),
        {"code": " h07 ", "yard": yard.pk, "status": "active", "boxes": 2, "notes": ""},
    )
    assert response.status_code == 302
    assert Hive.objects.filter(code="H07").exists()


def test_log_inspection_and_queenless_warning(client, make_hive, today):
    hive = make_hive()
    url = reverse("apiary:log_inspection", kwargs={"pk": hive.pk})
    no_queen = {"queen_seen": None, "eggs_seen": None}

    client.post(url, inspection_post(today - timedelta(days=7), **no_queen))
    response = client.post(url, inspection_post(today, **no_queen), follow=True)

    assert Inspection.objects.filter(hive=hive).count() == 2
    hive.refresh_from_db()
    assert hive.status == Hive.Status.QUEENLESS
    assert "status → queenless" in response.content.decode()


def test_future_inspection_is_refused(client, make_hive, today):
    hive = make_hive()
    url = reverse("apiary:log_inspection", kwargs={"pk": hive.pk})
    response = client.post(url, inspection_post(today + timedelta(days=1)), follow=True)
    assert "cannot be in the future" in response.content.decode()
    assert not Inspection.objects.exists()


def test_start_treatment_and_overlap(client, make_hive, today):
    hive = make_hive()
    url = reverse("apiary:start_treatment", kwargs={"pk": hive.pk})
    data = {"product": "Oxalic acid vapour", "started_on": today.isoformat(), "days": 21}

    client.post(url, data)
    assert Treatment.objects.filter(hive=hive).count() == 1

    response = client.post(url, {**data, "product": "Formic pads"}, follow=True)
    assert "already has Oxalic acid vapour" in response.content.decode()
    assert Treatment.objects.filter(hive=hive).count() == 1


def test_detail_shows_flags_and_running_treatment(client, make_hive, inspect, today):
    hive = make_hive()
    inspect(hive, today, mites_per_100="3.5")
    page = client.get(reverse("apiary:detail", kwargs={"pk": hive.pk})).content.decode()
    assert "Mites 3.5/100 — treat" in page

    client.post(
        reverse("apiary:start_treatment", kwargs={"pk": hive.pk}),
        {"product": "Formic pads", "started_on": today.isoformat(), "days": 14},
    )
    page = client.get(reverse("apiary:detail", kwargs={"pk": hive.pk})).content.decode()
    assert "Under treatment: Formic pads" in page
    assert "Mites 3.5/100 — treat" not in page


def test_agent_page_loads_without_key(client, db, settings):
    settings.OPENAI_API_KEY = ""
    response = client.get(reverse("apiary:agent"))
    assert response.status_code == 200
    assert "OPENAI_API_KEY" in response.content.decode()
