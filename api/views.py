from datetime import timedelta

from django.db.models import Count, Q
from django.db.models.functions import TruncMonth
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .models import Application
from .serializers import ApplicationSerializer


@api_view(["GET"])
@permission_classes([AllowAny])
def health_check(request):
    """Health endpoint for frontend / uptime monitors. Also verifies CORS."""
    return Response({"status": "ok", "service": "MPDC-SERVER", "cors": "enabled"})


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def dashboard_stats(request):
    """Live dashboard aggregates computed from Application table."""
    now = timezone.localtime(timezone.now())
    today = now.date()

    # week: Monday — Sunday (Asia/Manila)
    week_start = today - timedelta(days=today.weekday())
    week_end = week_start + timedelta(days=6)

    def count(qs):
        return qs.count()

    base = Application.objects.all()

    approved_q = Q(decision_recommended="Approved")
    not_approved_q = Q(decision_recommended="Not Approved")
    deferred_q = Q(decision_recommended="Deferred")
    pending_q = Q(decision_recommended="") | Q(decision_recommended__isnull=True)

    stats = {
        "today": base.filter(created_at__date=today).count(),
        "week": base.filter(created_at__date__gte=week_start, created_at__date__lte=week_end).count(),
        "month": base.filter(created_at__year=today.year, created_at__month=today.month).count(),
        "year": base.filter(created_at__year=today.year).count(),
        "total": base.count(),
        "by_decision": {
            "approved": base.filter(approved_q).count(),
            "not_approved": base.filter(not_approved_q).count(),
            "deferred": base.filter(deferred_q).count(),
            "pending": base.filter(pending_q).count(),
        },
    }

    # Monthly trend for current year — Jan..Dec
    monthly_qs = (
        base.filter(created_at__year=today.year)
        .annotate(month=TruncMonth("created_at"))
        .values("month")
        .annotate(count=Count("id"))
        .order_by("month")
    )
    month_map = {r["month"].month: r["count"] for r in monthly_qs if r["month"]}
    monthly = [{"month": m, "count": month_map.get(m, 0)} for m in range(1, 13)]

    # Status breakdown for chart (reuse by_decision)
    status_breakdown = [
        {"label": "Approved", "count": stats["by_decision"]["approved"]},
        {"label": "Not Approved", "count": stats["by_decision"]["not_approved"]},
        {"label": "Deferred", "count": stats["by_decision"]["deferred"]},
        {"label": "Pending", "count": stats["by_decision"]["pending"]},
    ]

    return Response({
        "generated_at": now.isoformat(),
        "period": {
            "today": str(today),
            "week_start": str(week_start),
            "week_end": str(week_end),
            "month": today.month,
            "year": today.year,
        },
        "stats": stats,
        "monthly": monthly,
        "status_breakdown": status_breakdown,
    })


class ApplicationViewSet(viewsets.ModelViewSet):
    queryset = Application.objects.all()
    serializer_class = ApplicationSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["decision_recommended", "project_life_span", "project_significance", "project_type", "site_zoning", "project_status"]
    search_fields = ["applicant_name", "corporation_name", "project_name", "application_no", "decision_no", "project_location", "location"]
    ordering_fields = ["created_at", "updated_at", "applicant_name", "project_name"]
    ordering = ["-created_at"]
