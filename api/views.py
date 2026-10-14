from datetime import timedelta

import django_filters
from django.db.models import Count, Q
from django.db.models.functions import TruncMonth
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAdminUser, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from .attachments import (
    convert_office_to_pdf,
    guess_content_type,
    validate_attachment,
)
from .auditlog import log_action
from .models import Application, ApplicationAttachment, AuditLog, RequestLog
from .pagination import ApplicationPagination
from .serializers import (
    ApplicationAttachmentSerializer,
    ApplicationSerializer,
    AuditLogSerializer,
    RequestLogSerializer,
)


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

    # Findings breakdown (item 15): legacy records may use hyphen instead of en dash
    passed_allowable_q = Q(findings__startswith="Passed") & Q(findings__icontains="Allowable")
    passed_compatible_q = Q(findings__startswith="Passed") & ~Q(findings__icontains="Allowable")
    failed_findings_q = Q(findings__startswith="Failed")
    findings_pending_q = Q(findings="") | Q(findings__isnull=True)

    # Previous periods for trend deltas (same weekday/month/year logic)
    yesterday = today - timedelta(days=1)
    last_week_start = week_start - timedelta(days=7)
    last_week_end = week_start - timedelta(days=1)
    last_month_end = today.replace(day=1) - timedelta(days=1)
    last_month_start = last_month_end.replace(day=1)

    stats = {
        "today": base.filter(created_at__date=today).count(),
        "week": base.filter(created_at__date__gte=week_start, created_at__date__lte=week_end).count(),
        "month": base.filter(created_at__year=today.year, created_at__month=today.month).count(),
        "year": base.filter(created_at__year=today.year).count(),
        "total": base.count(),
        "previous": {
            "yesterday": base.filter(created_at__date=yesterday).count(),
            "last_week": base.filter(created_at__date__gte=last_week_start, created_at__date__lte=last_week_end).count(),
            "last_month": base.filter(created_at__year=last_month_start.year, created_at__month=last_month_start.month).count(),
            "last_year": base.filter(created_at__year=today.year - 1).count(),
        },
        "by_decision": {
            "approved": base.filter(approved_q).count(),
            "not_approved": base.filter(not_approved_q).count(),
            "deferred": base.filter(deferred_q).count(),
            "pending": base.filter(pending_q).count(),
        },
        "by_findings": {
            "passed_compatible": base.filter(passed_compatible_q).count(),
            "passed_allowable": base.filter(passed_allowable_q).count(),
            "failed": base.filter(failed_findings_q).count(),
            "pending": base.filter(findings_pending_q).count(),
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

    findings_breakdown = [
        {"label": "Passed – Compatible", "count": stats["by_findings"]["passed_compatible"]},
        {"label": "Passed – Allowable", "count": stats["by_findings"]["passed_allowable"]},
        {"label": "Failed – Incompatible", "count": stats["by_findings"]["failed"]},
        {"label": "Not Evaluated", "count": stats["by_findings"]["pending"]},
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
        "findings_breakdown": findings_breakdown,
    })


class ApplicationFilter(django_filters.FilterSet):
    """Exact-match filters plus calendar-date range (Asia/Manila) for quick links."""

    from_date = django_filters.DateFilter(field_name="created_at", lookup_expr="date__gte")
    to_date = django_filters.DateFilter(field_name="created_at", lookup_expr="date__lte")

    class Meta:
        model = Application
        fields = [
            "decision_recommended",
            "project_life_span",
            "project_significance",
            "project_type",
            "site_zoning",
            "project_status",
        ]


class ApplicationViewSet(viewsets.ModelViewSet):
    queryset = Application.objects.all()
    serializer_class = ApplicationSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = ApplicationPagination
    filterset_class = ApplicationFilter
    search_fields = ["applicant_name", "corporation_name", "project_name", "application_no", "decision_no", "project_location", "location"]
    ordering_fields = ["created_at", "updated_at", "applicant_name", "project_name"]
    ordering = ["-created_at"]

    def perform_create(self, serializer):
        obj = serializer.save()
        log_action(
            self.request, "create", obj, "application",
            details={"application_no": obj.application_no, "applicant": obj.applicant_name},
        )

    def perform_update(self, serializer):
        data = getattr(self.request, "data", {})
        keys = list(data.keys()) if hasattr(data, "keys") else []
        obj = serializer.save()
        log_action(
            self.request, "update", obj, "application",
            details={"application_no": obj.application_no, "changed_fields": keys},
        )

    def perform_destroy(self, instance):
        # Snapshot first: a deleted application can always be reconstructed.
        snapshot = ApplicationSerializer(instance).data
        log_action(
            self.request, "delete", instance, "application",
            details={
                "application_no": instance.application_no,
                "applicant": instance.applicant_name,
                "snapshot": snapshot,
            },
        )
        instance.delete()


class MPDCLoginView(TokenObtainPairView):
    """JWT login that records successes and failed attempts (Security tab)."""

    def post(self, request, *args, **kwargs):
        try:
            data = request.data
            username = data.get("username", "") if hasattr(data, "get") else ""
        except Exception:
            username = ""
        try:
            return super().post(request, *args, **kwargs)
        except Exception:
            # Bad credentials (401 from SimpleJWT) — never log the password.
            log_action(request, "login_failed", None, "user", str(username)[:150], {})
            raise

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        if getattr(response, "status_code", 0) == 200:
            try:
                data = request.data
                username = data.get("username", "") if hasattr(data, "get") else ""
            except Exception:
                username = ""
            log_action(request, "login", None, "user", str(username)[:150], {})
        return response


# ── Attachments (PDF, images and Office files) ─────────────────────
def _get_application(pk):
    try:
        return Application.objects.get(pk=pk)
    except Application.DoesNotExist:
        return None


class ApplicationAttachmentsView(APIView):
    """GET  /api/applications/<id>/attachments/  — list
    POST /api/applications/<id>/attachments/  — upload one or many files
    """

    parser_classes = [MultiPartParser, FormParser]

    def get(self, request, pk):
        application = _get_application(pk)
        if application is None:
            return Response({"detail": "Application not found."}, status=status.HTTP_404_NOT_FOUND)
        queryset = application.attachments.all()
        serializer = ApplicationAttachmentSerializer(queryset, many=True, context={"request": request})
        return Response(serializer.data)

    def post(self, request, pk):
        application = _get_application(pk)
        if application is None:
            return Response({"detail": "Application not found."}, status=status.HTTP_404_NOT_FOUND)

        files = request.FILES.getlist("files")
        if not files:
            return Response(
                {
                    "detail": "No files were provided. Send one or more PDF, image or Office files in the 'files' field.",
                    "errors": [],
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Validate every file (extension + real content) before saving anything.
        prepared = []
        errors = []
        for uploaded in files:
            kind, error = validate_attachment(uploaded)
            if error:
                errors.append(error)
            else:
                prepared.append((uploaded, kind))

        if errors:
            return Response(
                {"detail": "Some files were rejected.", "errors": errors},
                status=status.HTTP_400_BAD_REQUEST,
            )

        created = []
        warnings = []
        for uploaded, kind in prepared:
            attachment = ApplicationAttachment(
                application=application,
                original_name=uploaded.name,
                content_type=guess_content_type(
                    uploaded.name, getattr(uploaded, "content_type", "")
                ),
                kind=kind,
                size=uploaded.size or 0,
            )
            attachment.file = uploaded
            attachment.save()
            created.append(attachment)

            # Office files need a PDF preview so they can be printed like the rest.
            # A failed conversion never fails the upload — it only returns a warning.
            if kind == "office":
                warning = convert_office_to_pdf(attachment)
                if warning:
                    warnings.append(warning)

        serializer = ApplicationAttachmentSerializer(
            created, many=True, context={"request": request}
        )
        log_action(
            request, "attach", application, "application",
            details={
                "application_no": application.application_no,
                "files": [a.original_name for a in created],
            },
        )
        return Response(
            {"attachments": serializer.data, "warnings": warnings},
            status=status.HTTP_201_CREATED,
        )


class AttachmentDetailView(APIView):
    """DELETE /api/attachments/<id>/ — delete one attachment (and its file on disk)"""

    def delete(self, request, pk):
        try:
            attachment = ApplicationAttachment.objects.get(pk=pk)
        except ApplicationAttachment.DoesNotExist:
            return Response({"detail": "Attachment not found."}, status=status.HTTP_404_NOT_FOUND)
        log_action(
            request, "detach", attachment.application, "application",
            details={
                "application_no": attachment.application.application_no,
                "file": attachment.original_name,
            },
        )
        attachment.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


# ── Observability (staff only) ─────────────────────────────────────────
class RequestLogFilter(django_filters.FilterSet):
    errors_only = django_filters.BooleanFilter(method="filter_errors")
    path = django_filters.CharFilter(lookup_expr="icontains")
    from_date = django_filters.DateFilter(field_name="created_at", lookup_expr="date__gte")
    to_date = django_filters.DateFilter(field_name="created_at", lookup_expr="date__lte")

    class Meta:
        model = RequestLog
        fields = ["method", "status_code", "username"]

    def filter_errors(self, queryset, name, value):
        if value:
            return queryset.filter(status_code__gte=400)
        return queryset


class AuditLogFilter(django_filters.FilterSet):
    actor = django_filters.CharFilter(lookup_expr="icontains")
    object_repr = django_filters.CharFilter(lookup_expr="icontains")
    from_date = django_filters.DateFilter(field_name="created_at", lookup_expr="date__gte")
    to_date = django_filters.DateFilter(field_name="created_at", lookup_expr="date__lte")

    class Meta:
        model = AuditLog
        fields = ["action", "actor", "object_type", "request_id"]


class RequestLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Every API call. Powers API requests / Errors / Investigate tabs."""

    queryset = RequestLog.objects.all()
    serializer_class = RequestLogSerializer
    permission_classes = [IsAdminUser]
    pagination_class = ApplicationPagination
    filterset_class = RequestLogFilter
    search_fields = ["path", "username", "error"]
    ordering = ["-created_at"]


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Who did what. Powers Audit logs / Security tabs."""

    queryset = AuditLog.objects.all()
    serializer_class = AuditLogSerializer
    permission_classes = [IsAdminUser]
    pagination_class = ApplicationPagination
    filterset_class = AuditLogFilter
    search_fields = ["actor", "object_repr", "object_id"]
    ordering = ["-created_at"]


def _audit_range(request, default_days=7):
    """Resolve ?days= / ?from_date&to_date into (start_date, end_date)."""
    today = timezone.localtime(timezone.now()).date()
    try:
        days = max(1, min(90, int(request.query_params.get("days", default_days))))
    except (TypeError, ValueError):
        days = default_days
    start = today - timedelta(days=days - 1)
    end = today
    parse = timezone.datetime.strptime
    try:
        f = request.query_params.get("from_date")
        t = request.query_params.get("to_date")
        if f:
            start = parse(f, "%Y-%m-%d").date()
        if t:
            end = parse(t, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        pass
    return start, end


@api_view(["GET"])
@permission_classes([IsAdminUser])
def audit_overview(request):
    """At-a-glance system health for the Overview tab."""
    start, end = _audit_range(request)
    reqs = RequestLog.objects.filter(created_at__date__gte=start, created_at__date__lte=end)
    logs = AuditLog.objects.filter(created_at__date__gte=start, created_at__date__lte=end)
    total = reqs.count()
    errors = reqs.filter(status_code__gte=400).count()
    from django.db.models import Avg

    avg_ms = reqs.aggregate(v=Avg("duration_ms"))["v"] or 0
    actions = list(logs.values("action").annotate(count=Count("id")).order_by("-count"))
    top_paths = list(
        reqs.values("path")
        .annotate(count=Count("id"), errors=Count("id", filter=Q(status_code__gte=400)))
        .order_by("-count")[:8]
    )
    recent_errors = RequestLogSerializer(reqs.filter(status_code__gte=400)[:5], many=True).data
    return Response({
        "range": {"from": str(start), "to": str(end)},
        "requests": total,
        "errors": errors,
        "error_rate": round(errors / total * 100, 1) if total else 0,
        "avg_duration_ms": round(avg_ms, 1),
        "failed_logins": logs.filter(action="login_failed").count(),
        "deletes": logs.filter(action="delete").count(),
        "actions": actions,
        "top_paths": top_paths,
        "recent_errors": recent_errors,
    })


@api_view(["GET"])
@permission_classes([IsAdminUser])
def audit_report(request):
    """Period summary for the Report tab (also downloadable as JSON)."""
    start, end = _audit_range(request, default_days=30)
    reqs = RequestLog.objects.filter(created_at__date__gte=start, created_at__date__lte=end)
    logs = AuditLog.objects.filter(created_at__date__gte=start, created_at__date__lte=end)
    return Response({
        "range": {"from": str(start), "to": str(end)},
        "requests": reqs.count(),
        "errors": reqs.filter(status_code__gte=400).count(),
        "by_method": list(reqs.values("method").annotate(count=Count("id")).order_by("-count")),
        "by_status": list(reqs.values("status_code").annotate(count=Count("id")).order_by("status_code")),
        "by_action": list(logs.values("action").annotate(count=Count("id")).order_by("-count")),
        "by_actor": list(logs.values("actor").annotate(count=Count("id")).order_by("-count")),
        "failed_logins": AuditLogSerializer(logs.filter(action="login_failed"), many=True).data,
        "deletes": AuditLogSerializer(logs.filter(action="delete"), many=True).data,
    })
