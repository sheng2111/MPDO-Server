"""Observability middleware: one RequestLog row per API call + 403 audit entries.

- Skips /api/health/ (uptime-monitor noise) and non-API paths.
- Never stores request bodies (login posts carry passwords).
- Never breaks the app: every DB write is guarded.
- Resolves the JWT user manually: DRF authenticates inside the view, which
  runs after middleware, so request.user would otherwise always be anonymous.
- Self-cleaning: ~2% of calls also prune rows older than retention, so no
  scheduler is needed on runserver or Render free tier.
"""

import random
import time
import uuid

from django.utils.deprecation import MiddlewareMixin

from .auditlog import client_ip, log_action, prune_audit_logs, user_agent

SKIP_PREFIXES = ("/api/health/", "/static/", "/media/")


def _actor(request):
    try:
        from rest_framework_simplejwt.authentication import JWTAuthentication

        auth = JWTAuthentication().authenticate(request)
        if auth:
            user, _token = auth
            return (getattr(user, "username", "") or "")[:150]
    except Exception:
        pass
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        return (getattr(user, "username", "") or "")[:150]
    return ""


class AuditMiddleware(MiddlewareMixin):
    def process_request(self, request):
        request.request_id = uuid.uuid4().hex
        request._audit_start = time.monotonic()

    def process_exception(self, request, exception):
        # Unhandled 500s: keep the exception message for the Errors tab.
        request._audit_error = f"{type(exception).__name__}: {exception}"[:2000]

    def process_response(self, request, response):
        try:
            path = request.path or ""
            if not path.startswith("/api/") or path.startswith(SKIP_PREFIXES):
                return response
            from .models import RequestLog

            start = getattr(request, "_audit_start", None)
            duration = int((time.monotonic() - start) * 1000) if start else 0
            username = _actor(request)
            status_code = getattr(response, "status_code", 0) or 0
            RequestLog.objects.create(
                request_id=getattr(request, "request_id", uuid.uuid4().hex),
                username=username,
                method=(request.method or "")[:10],
                path=path[:500],
                status_code=status_code,
                duration_ms=max(0, duration),
                ip_address=client_ip(request),
                user_agent=user_agent(request),
                error=(getattr(request, "_audit_error", "") or "")[:2000],
            )
            if status_code == 403:
                log_action(
                    request,
                    "forbidden",
                    None,
                    "api",
                    f"{request.method} {path}",
                    {"status": 403},
                )
            # Opportunistic retention cleanup — no cron needed.
            if random.random() < 0.02:
                prune_audit_logs()
        except Exception:
            pass
        return response
