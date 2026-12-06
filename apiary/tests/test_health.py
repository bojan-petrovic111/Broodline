from datetime import date, timedelta

from apiary import health
from apiary.models import Hive
from apiary.services import start_treatment

from .conftest import SUMMER, WINTER


def codes(flags):
    return [(f.code, f.level) for f in flags]


def test_interval_depends_on_season():
    assert health.inspection_interval(date(2026, 4, 1)) == 7
    assert health.inspection_interval(date(2026, 9, 30)) == 7
    assert health.inspection_interval(date(2026, 10, 1)) == 21
    assert health.inspection_interval(WINTER) == 21


def test_new_hive_is_due_today(make_hive):
    hive = make_hive()
    assert health.next_due(hive, SUMMER) == SUMMER
    assert codes(health.assess(hive, SUMMER)) == [("due", "watch")]


def test_due_then_overdue(make_hive, inspect):
    hive = make_hive()
    inspect(hive, date(2026, 7, 1))
    assert health.next_due(hive, SUMMER) == date(2026, 7, 8)

    assert health.assess(hive, date(2026, 7, 7)) == []
    assert codes(health.assess(hive, date(2026, 7, 8))) == [("due", "watch")]
    late = health.assess(hive, date(2026, 7, 10))
    assert codes(late) == [("overdue", "alert")]
    assert late[0].message == "Inspection overdue by 2 days"


def test_interval_uses_the_month_of_the_last_inspection(make_hive, inspect):
    hive = make_hive()
    inspect(hive, date(2026, 9, 28))  # still in season
    assert health.next_due(hive, WINTER) == date(2026, 10, 5)
    inspect(hive, date(2026, 11, 20))
    assert health.next_due(hive, WINTER) == date(2026, 12, 11)


def test_mite_levels_and_treatment(make_hive, inspect):
    hive = make_hive()
    inspect(hive, SUMMER, mites_per_100="3.4")
    assert codes(health.assess(hive, SUMMER)) == [("mites", "alert")]

    start_treatment(hive, today=SUMMER, product="Formic pads", days=14)
    flags = health.assess(hive, SUMMER)
    assert codes(flags) == [("mites", "watch")]
    assert "Formic pads until 2026-07-29" in flags[0].message

    other = make_hive("H02")
    inspect(other, SUMMER, mites_per_100="2.5")
    assert codes(health.assess(other, SUMMER)) == [("mites", "watch")]

    clean = make_hive("H03")
    inspect(clean, SUMMER, mites_per_100="1.9")
    assert health.assess(clean, SUMMER) == []


def test_stale_wash_is_ignored(make_hive, inspect):
    hive = make_hive()
    old = WINTER - timedelta(days=60)
    inspect(hive, old, mites_per_100="4.0")
    inspect(hive, WINTER - timedelta(days=3))  # no wash this time
    assert health.assess(hive, WINTER) == []


def test_queen_cells_mean_swarm_or_supersedure(make_hive, inspect):
    strong = make_hive("H01")
    inspect(strong, SUMMER, brood_frames=7, queen_cells=2)
    flags = health.assess(strong, SUMMER)
    assert codes(flags) == [("swarm", "alert")]
    assert flags[0].message == "Swarm risk: 2 queen cells with 7 brood frames"

    weak = make_hive("H02")
    inspect(weak, SUMMER, brood_frames=3, queen_cells=1)
    assert codes(health.assess(weak, SUMMER)) == [("swarm", "watch")]


def test_alerts_sort_before_watches(make_hive, inspect):
    hive = make_hive()
    inspect(hive, SUMMER, queen_seen=False, eggs_seen=False, temperament="defensive",
            brood_frames=8, queen_cells=4)
    assert codes(health.assess(hive, SUMMER)) == [
        ("swarm", "alert"),
        ("queen", "watch"),
        ("temper", "watch"),
    ]


def test_board_puts_urgent_hives_first_and_dead_last(make_hive, inspect):
    dead = make_hive("A00", status=Hive.Status.DEAD)
    healthy = make_hive("B01")
    inspect(healthy, SUMMER)
    swarmy = make_hive("C01")
    inspect(swarmy, SUMMER, brood_frames=8, queen_cells=3, mites_per_100="3.5")
    late = make_hive("D01")
    inspect(late, SUMMER - timedelta(days=10))

    order = [row.hive.code for row in health.board(Hive.objects.all(), SUMMER)]
    assert order == ["C01", "D01", "B01", "A00"]
    assert health.assess(dead, SUMMER) == []
    assert health.next_due(dead, SUMMER) is None
