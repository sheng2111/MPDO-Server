from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .views import (
    ApplicationAttachmentsView,
    ApplicationViewSet,
    AttachmentDetailView,
    dashboard_stats,
    health_check,
)
from .pdf import application_pdf

router = DefaultRouter()
router.register(r"applications", ApplicationViewSet, basename="application")

urlpatterns = [
    path("health/", health_check, name="health-check"),
    path("dashboard/stats/", dashboard_stats, name="dashboard-stats"),
    # Auth — single shared MPDC account
    path("auth/login/", TokenObtainPairView.as_view(), name="token_obtain_pair"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("applications/<int:pk>/pdf/", application_pdf, name="application-pdf"),
    # Attachments
    path(
        "applications/<int:pk>/attachments/",
        ApplicationAttachmentsView.as_view(),
        name="application-attachments",
    ),
    path("attachments/<int:pk>/", AttachmentDetailView.as_view(), name="attachment-detail"),
    path("", include(router.urls)),
]
