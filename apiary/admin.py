from django.contrib import admin

from .models import Hive, Inspection, Treatment, Yard


class InspectionInline(admin.TabularInline):
    model = Inspection
    extra = 0


class TreatmentInline(admin.TabularInline):
    model = Treatment
    extra = 0


@admin.register(Yard)
class YardAdmin(admin.ModelAdmin):
    list_display = ("name", "location")
    search_fields = ("name", "location")


@admin.register(Hive)
class HiveAdmin(admin.ModelAdmin):
    list_display = ("code", "yard", "status", "boxes", "queen_year", "queen_marked")
    list_filter = ("status", "yard")
    search_fields = ("code", "notes")
    inlines = [InspectionInline, TreatmentInline]


@admin.register(Inspection)
class InspectionAdmin(admin.ModelAdmin):
    list_display = (
        "hive",
        "inspected_on",
        "queen_seen",
        "eggs_seen",
        "brood_frames",
        "queen_cells",
        "mites_per_100",
    )
    list_filter = ("temperament", "hive__yard")
    search_fields = ("hive__code", "notes")


@admin.register(Treatment)
class TreatmentAdmin(admin.ModelAdmin):
    list_display = ("hive", "product", "started_on", "ends_on")
    search_fields = ("hive__code", "product")
