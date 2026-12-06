from datetime import date

import pytest

from apiary.models import Hive, Yard
from apiary.services import log_inspection

SUMMER = date(2026, 7, 15)  # in season: inspect weekly
WINTER = date(2026, 12, 6)  # off season: every three weeks


@pytest.fixture
def yard(db):
    return Yard.objects.create(name="Orchard", location="Behind the pear trees")


@pytest.fixture
def make_hive(yard):
    def make(code: str = "H01", **fields) -> Hive:
        fields.setdefault("yard", yard)
        return Hive.objects.create(code=code, **fields)

    return make


@pytest.fixture
def inspect():
    """Log an inspection on ``day`` with healthy defaults."""

    def run(hive: Hive, day: date, **fields):
        fields.setdefault("queen_seen", True)
        fields.setdefault("eggs_seen", True)
        fields.setdefault("brood_frames", 5)
        return log_inspection(hive, today=day, inspected_on=day, **fields)

    return run
