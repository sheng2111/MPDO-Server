"""Manual retention cleanup. The middleware also prunes opportunistically."""
from django.core.management.base import BaseCommand

from api.auditlog import prune_audit_logs


class Command(BaseCommand):
    help = "Delete RequestLog/AuditLog rows older than retention settings."

    def handle(self, *args, **options):
        req_rows, audit_rows = prune_audit_logs()
        self.stdout.write(f"Pruned {req_rows} request log(s), {audit_rows} audit log(s).")
