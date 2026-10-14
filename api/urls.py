from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    ApplicationAttachmentsView,
    ApplicationViewSet,
    AttachmentDetailView,
    audit_overview,
    audit_report,
    AuditLogViewSet,
    dashboard_stats,
    health_check,
    MPDCLoginView,
    RequestLogViewSet,
)
from .pdf import application_pdf

router = DefaultRouter()
router.register(r"applications", ApplicationViewSet, basename="application")
router.register(r"audit/requests", RequestLogViewSet, basename="audit-requests")
router.register(r"audit/logs", AuditLogViewSet, basename="audit-logs")

urlpatterns = [
    path("health/", health_check, name="health-check"),
    path("dashboard/stats/", dashboard_stats, name="dashboard-stats"),
    # Auth — single shared MPDC account
    path("auth/login/", MPDCLoginView.as_view(), name="token_obtain_pair"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("applications/<int:pk>/pdf/", application_pdf, name="application-pdf"),
    path("audit/overview/", audit_overview, name="audit-overview"),
    path("audit/report/", audit_report, name="audit-report"),
    # Attachments
    path(
        "applications/<int:pk>/attachments/",
        ApplicationAttachmentsView.as_view(),
        name="application-attachments",
    ),
    path("attachments/<int:pk>/", AttachmentDetailView.as_view(), name="attachment-detail"),
    path("", include(router.urls)),
]
