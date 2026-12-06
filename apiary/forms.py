from django import forms

from .models import Hive, Inspection
from .services import MAX_TREATMENT_DAYS


class HiveForm(forms.ModelForm):
    class Meta:
        model = Hive
        fields = ["code", "yard", "status", "boxes", "queen_year", "queen_marked", "notes"]
        widgets = {
            "code": forms.TextInput(attrs={"placeholder": "H04"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def clean_code(self):
        return self.cleaned_data["code"].strip().upper()


class InspectionForm(forms.ModelForm):
    class Meta:
        model = Inspection
        fields = [
            "inspected_on",
            "queen_seen",
            "eggs_seen",
            "brood_frames",
            "honey_frames",
            "queen_cells",
            "temperament",
            "mites_per_100",
            "notes",
        ]
        widgets = {
            "inspected_on": forms.DateInput(attrs={"type": "date"}),
            "notes": forms.TextInput(attrs={"placeholder": "Laying pattern solid, added a super"}),
        }


class TreatmentForm(forms.Form):
    product = forms.CharField(
        max_length=80,
        widget=forms.TextInput(attrs={"placeholder": "Oxalic acid vapour"}),
    )
    started_on = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    days = forms.IntegerField(min_value=1, max_value=MAX_TREATMENT_DAYS, initial=21)
    notes = forms.CharField(max_length=240, required=False)


class AgentChatForm(forms.Form):
    message = forms.CharField(
        max_length=2000,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "What should I check today? / Opened H01: queen seen, 6 frames of brood…",
            }
        ),
    )
