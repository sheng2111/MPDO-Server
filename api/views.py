from datetime import timedelta

from django.db.models import Count, Q
from django.db.models.functions import TruncMonth
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .attachments import (
    convert_office_to_pdf,
    guess_content_type,
    validate_attachment,
)
from .models import Application, ApplicationAttachment
from .serializers import ApplicationAttachmentSerializer, ApplicationSerializer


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


class ApplicationViewSet(viewsets.ModelViewSet):
    queryset = Application.objects.all()
    serializer_class = ApplicationSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["decision_recommended", "project_life_span", "project_significance", "project_type", "site_zoning", "project_status"]
    search_fields = ["applicant_name", "corporation_name", "project_name", "application_no", "decision_no", "project_location", "location"]
    ordering_fields = ["created_at", "updated_at", "applicant_name", "project_name"]
    ordering = ["-created_at"]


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
        attachment.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
