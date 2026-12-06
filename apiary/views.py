from django.conf import settings
from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, DetailView, TemplateView

from . import health
from .forms import AgentChatForm, HiveForm, InspectionForm, TreatmentForm
from .models import Hive, Yard
from .services import RuleError, log_inspection, start_treatment


class HiveBoardView(TemplateView):
    template_name = "apiary/hive_board.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        params = self.request.GET
        today = timezone.localdate()

        qs = Hive.objects.select_related("yard")
        yard = params.get("yard", "").strip()
        status = params.get("status", "").strip()
        q = params.get("q", "").strip()
        attention = params.get("attention") == "1"
        if yard.isdigit():
            qs = qs.filter(yard_id=int(yard))
        if status in Hive.Status.values:
            qs = qs.filter(status=status)
        if q:
            qs = qs.filter(Q(code__icontains=q) | Q(notes__icontains=q) | Q(yard__name__icontains=q))

        rows = health.board(qs, today)
        if attention:
            rows = [r for r in rows if r.needs_attention]

        context.update(
            rows=rows,
            today=today,
            yards=Yard.objects.all(),
            status_choices=Hive.Status.choices,
            current_yard=yard,
            current_status=status,
            attention=attention,
            q=q,
            alert_count=sum(1 for r in rows if r.alerts),
            due_count=sum(1 for r in rows if r.due and r.due <= today),
        )
        return context


class HiveDetailView(DetailView):
    model = Hive
    template_name = "apiary/hive_detail.html"
    context_object_name = "hive"

    def get_queryset(self):
        return Hive.objects.select_related("yard")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        today = timezone.localdate()
        hive = self.object
        context.update(
            today=today,
            flags=health.assess(hive, today),
            due=health.next_due(hive, today),
            treatment=hive.treatment_on(today),
            inspections=hive.inspections.all()[:20],
            treatments=hive.treatments.all()[:10],
            inspection_form=InspectionForm(initial={"inspected_on": today}),
            treatment_form=TreatmentForm(initial={"started_on": today}),
        )
        return context


class HiveCreateView(CreateView):
    model = Hive
    form_class = HiveForm
    template_name = "apiary/hive_form.html"

    def form_valid(self, form):
        messages.success(self.request, f"Added hive {form.instance.code}.")
        return super().form_valid(form)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["page_title"] = "New hive"
        context["submit_label"] = "Save hive"
        return context


class LogInspectionView(View):
    def post(self, request, pk):
        hive = get_object_or_404(Hive, pk=pk)
        form = InspectionForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Could not log inspection. Check the form.")
            return redirect(hive.get_absolute_url())
        try:
            inspection, changes = log_inspection(hive, today=timezone.localdate(), **form.cleaned_data)
        except RuleError as exc:
            messages.error(request, str(exc))
            return redirect(hive.get_absolute_url())
        messages.success(request, f"Logged inspection for {inspection.inspected_on}.")
        for change in changes:
            messages.warning(request, change)
        return redirect(hive.get_absolute_url())


class StartTreatmentView(View):
    def post(self, request, pk):
        hive = get_object_or_404(Hive, pk=pk)
        form = TreatmentForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Could not start treatment. Check the form.")
            return redirect(hive.get_absolute_url())
        try:
            treatment = start_treatment(hive, today=timezone.localdate(), **form.cleaned_data)
        except RuleError as exc:
            messages.error(request, str(exc))
            return redirect(hive.get_absolute_url())
        messages.success(request, f"Started {treatment.product} until {treatment.ends_on}.")
        return redirect(hive.get_absolute_url())


class AgentChatView(View):
    template_name = "apiary/agent_chat.html"

    def get(self, request):
        return self._render(request, AgentChatForm())

    def post(self, request):
        form = AgentChatForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Enter a question for Broodline.")
            return self._render(request, form)

        history = list(request.session.get("agent_history", []))
        message = form.cleaned_data["message"].strip()
        history.append({"role": "user", "content": message})

        try:
            from apiary.agent.service import ask

            if not request.session.session_key:
                request.session.save()
            thread_id = request.session.session_key or "broodline-web"
            reply = ask(message, thread_id=f"web-{thread_id}")
            history.append({"role": "assistant", "content": reply})
        except Exception as exc:  # noqa: BLE001 - show agent errors in the chat
            history.append({"role": "assistant", "content": f"I could not answer: {exc}"})

        request.session["agent_history"] = history[-20:]
        return redirect("apiary:agent")

    def _render(self, request, form):
        return render(
            request,
            self.template_name,
            {
                "form": form,
                "history": request.session.get("agent_history", []),
                "agent_ready": self._agent_ready(),
            },
        )

    @staticmethod
    def _agent_ready() -> bool:
        key = (settings.OPENAI_API_KEY or "").strip()
        return bool(key) and not key.startswith("sk-your-key")


class ClearAgentChatView(View):
    def post(self, request):
        request.session["agent_history"] = []
        messages.info(request, "Cleared chat thread.")
        return redirect("apiary:agent")
