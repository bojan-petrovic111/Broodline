from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from apiary.models import Hive, Yard
from apiary.services import log_inspection, start_treatment


class Command(BaseCommand):
    help = "Seed demo yards, hives, inspections, and treatments (dates relative to today)"

    def handle(self, *args, **options):
        if Hive.objects.exists():
            self.stdout.write("Hives already exist; skipping seed.")
            return

        today = timezone.localdate()

        def ago(days: int):
            return today - timedelta(days=days)

        def inspect(hive, days_ago, **fields):
            log_inspection(hive, today=today, inspected_on=ago(days_ago), **fields)

        orchard = Yard.objects.create(
            name="Orchard",
            location="Behind the pear trees",
            notes="South-facing, sheltered from the north wind.",
        )
        rooftop = Yard.objects.create(
            name="Rooftop",
            location="Library roof, east stair",
            notes="Carry frames up two flights; no smoker on windy days.",
        )

        h01 = Hive.objects.create(
            code="H01", yard=orchard, boxes=3, queen_year=2026, queen_marked=True,
            notes="Gentle line; good honey producer.",
        )
        inspect(h01, 33, queen_seen=True, eggs_seen=True, brood_frames=6, honey_frames=5,
                mites_per_100="1.3")
        inspect(h01, 12, queen_seen=True, eggs_seen=True, brood_frames=5, honey_frames=6,
                mites_per_100="1.0", notes="Solid laying pattern.")

        h02 = Hive.objects.create(code="H02", yard=orchard, boxes=2, queen_year=2025)
        inspect(h02, 47, queen_seen=False, eggs_seen=True, brood_frames=5, honey_frames=4)
        inspect(h02, 26, queen_seen=False, eggs_seen=True, brood_frames=4, honey_frames=5,
                temperament="nervous", mites_per_100="3.6",
                notes="A few bees with deformed wings.")

        h03 = Hive.objects.create(
            code="H03", yard=orchard, boxes=2, queen_year=2025, queen_marked=True,
            notes="Strong colony; check space often.",
        )
        inspect(h03, 6, queen_seen=True, eggs_seen=True, brood_frames=7, honey_frames=3,
                queen_cells=3, mites_per_100="0.8",
                notes="Capped cells along the bottom bars of frame 4.")

        r01 = Hive.objects.create(code="R01", yard=rooftop, boxes=2, queen_year=2024)
        inspect(r01, 17, queen_seen=False, eggs_seen=False, brood_frames=2, honey_frames=6,
                temperament="nervous", notes="Only capped brood left.")
        inspect(r01, 10, queen_seen=False, eggs_seen=False, brood_frames=0, honey_frames=6,
                temperament="defensive", notes="Roaring when opened.")

        r02 = Hive.objects.create(code="R02", yard=rooftop, boxes=2, queen_year=2026)
        inspect(r02, 4, queen_seen=True, eggs_seen=True, brood_frames=4, honey_frames=5,
                mites_per_100="3.2")
        start_treatment(r02, today=today, product="Oxalic acid vapour", days=21,
                        started_on=ago(4))

        Hive.objects.create(
            code="R03", yard=rooftop, status=Hive.Status.DEAD, boxes=1, queen_year=2025,
            notes="Lost in the October cold snap; frames frozen pending cleanup.",
        )

        self.stdout.write(
            self.style.SUCCESS("Seeded 2 yards and 6 hives with inspections and a treatment.")
        )
