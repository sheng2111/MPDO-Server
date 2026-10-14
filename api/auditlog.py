"""Helpers for the audit trail. Import-safe (no model imports at module level)."""


def client_ip(request):
    """Real client IP, proxy-aware. Truncated to fit the field."""
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if xff:
        return xff.split(",")[0].strip()[:45]
    return request.META.get("REMOTE_ADDR")


def user_agent(request):
    return (request.META.get("HTTP_USER_AGENT", "") or "")[:300]


def log_action(request, action, obj=None, object_type="", object_repr="", details=None):
    """Write one AuditLog row. Never raises — observability must not break the app."""
    try:
        from .models import AuditLog

        user = getattr(request, "user", None)
        actor = (getattr(user, "username", "") or "")[:150]
        AuditLog.objects.create(
            request_id=(getattr(request, "request_id", "") or "")[:32],
            actor=actor or "anonymous",
            action=action,
            object_type=(object_type or "")[:50],
            object_id=str(getattr(obj, "pk", "") or "")[:50],
            object_repr=(object_repr or (str(obj)[:200] if obj is not None else ""))[:200],
            ip_address=client_ip(request),
            user_agent=user_agent(request),
            details=details or {},
        )
    except Exception:
        pass


def prune_audit_logs():
    """Delete rows older than retention. Returns (request_rows, audit_rows).

    Request logs are high-volume telemetry (default 30 days). Audit entries are
    the legal trail incl. delete snapshots (default 365 days). Never raises.
    """
    try:
        from datetime import timedelta

        from django.conf import settings
        from django.utils import timezone

        from .models import AuditLog, RequestLog

        now = timezone.now()
        req_days = getattr(settings, "AUDIT_REQUEST_RETENTION_DAYS", 30)
        log_days = getattr(settings, "AUDIT_LOG_RETENTION_DAYS", 365)
        r, _ = RequestLog.objects.filter(
            created_at__lt=now - timedelta(days=req_days)
        ).delete()
        a, _ = AuditLog.objects.filter(
            created_at__lt=now - timedelta(days=log_days)
        ).delete()
        return r, a
    except Exception:
        return 0, 0
