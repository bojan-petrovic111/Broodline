from datetime import date

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse


class Yard(models.Model):
    name = models.CharField(max_length=80, unique=True)
    location = models.CharField(max_length=160, blank=True, default="")
    notes = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Hive(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        QUEENLESS = "queenless", "Queenless"
        DEAD = "dead", "Dead"

    code = models.CharField(max_length=12, unique=True)
    yard = models.ForeignKey(Yard, on_delete=models.PROTECT, related_name="hives")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    boxes = models.PositiveSmallIntegerField(
        default=2,
        validators=[MinValueValidator(1), MaxValueValidator(6)],
    )
    queen_year = models.PositiveSmallIntegerField(null=True, blank=True)
    queen_marked = models.BooleanField(default=False)
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code"]

    def __str__(self) -> str:
        return f"{self.code} · {self.yard}"

    def get_absolute_url(self):
        return reverse("apiary:detail", kwargs={"pk": self.pk})

    def latest_inspection(self) -> "Inspection | None":
        return self.inspections.first()

    def latest_wash(self) -> "Inspection | None":
        return self.inspections.filter(mites_per_100__isnull=False).first()

    def treatment_on(self, day: date) -> "Treatment | None":
        return (
            self.treatments.filter(started_on__lte=day, ends_on__gt=day)
            .order_by("-started_on")
            .first()
        )


class Inspection(models.Model):
    class Temperament(models.TextChoices):
        CALM = "calm", "Calm"
        NERVOUS = "nervous", "Nervous"
        DEFENSIVE = "defensive", "Defensive"

    hive = models.ForeignKey(Hive, on_delete=models.CASCADE, related_name="inspections")
    inspected_on = models.DateField()
    queen_seen = models.BooleanField(default=False)
    eggs_seen = models.BooleanField(default=False)
    brood_frames = models.PositiveSmallIntegerField(
        default=0, validators=[MaxValueValidator(40)]
    )
    honey_frames = models.PositiveSmallIntegerField(
        default=0, validators=[MaxValueValidator(40)]
    )
    queen_cells = models.PositiveSmallIntegerField(
        default=0, validators=[MaxValueValidator(30)]
    )
    temperament = models.CharField(
        max_length=20,
        choices=Temperament.choices,
        default=Temperament.CALM,
    )
    mites_per_100 = models.DecimalField(
        "mites per 100 bees",
        max_digits=4,
        decimal_places=1,
        null=True,
        blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(50)],
        help_text="From an alcohol wash or sugar roll. Leave blank if no wash.",
    )
    notes = models.CharField(max_length=400, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-inspected_on", "-id"]

    def __str__(self) -> str:
        return f"{self.hive.code} on {self.inspected_on}"

    @property
    def queenright_signs(self) -> bool:
        return self.queen_seen or self.eggs_seen


class Treatment(models.Model):
    hive = models.ForeignKey(Hive, on_delete=models.CASCADE, related_name="treatments")
    product = models.CharField(max_length=80)
    started_on = models.DateField()
    ends_on = models.DateField()
    notes = models.CharField(max_length=240, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-started_on", "-id"]

    def __str__(self) -> str:
        return f"{self.product} ({self.started_on} → {self.ends_on})"

    def active_on(self, day: date) -> bool:
        return self.started_on <= day < self.ends_on
