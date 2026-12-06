from django.urls import path

from . import views

app_name = "apiary"

urlpatterns = [
    path("", views.HiveBoardView.as_view(), name="board"),
    path("new/", views.HiveCreateView.as_view(), name="create"),
    path("agent/", views.AgentChatView.as_view(), name="agent"),
    path("agent/clear/", views.ClearAgentChatView.as_view(), name="agent_clear"),
    path("<int:pk>/", views.HiveDetailView.as_view(), name="detail"),
    path("<int:pk>/inspections/", views.LogInspectionView.as_view(), name="log_inspection"),
    path("<int:pk>/treatments/", views.StartTreatmentView.as_view(), name="start_treatment"),
]
