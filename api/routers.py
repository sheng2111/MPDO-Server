"""Database router: telemetry lives in the separate `audit` database.

RequestLog / AuditLog have no foreign keys (usernames/IPs are denormalized
strings), so they can move freely without breaking relations.
"""

AUDIT_MODELS = {"requestlog", "auditlog"}


def _is_audit_model(model):
    meta = getattr(model, "_meta", None)
    return (
        meta is not None
        and meta.app_label == "api"
        and meta.model_name in AUDIT_MODELS
    )


class AuditRouter:
    def db_for_read(self, model, **hints):
        if _is_audit_model(model):
            return "audit"
        return None

    def db_for_write(self, model, **hints):
        if _is_audit_model(model):
            return "audit"
        return None

    def allow_relation(self, obj1, obj2, **hints):
        # No cross-database relations exist; only relate within the same DB.
        if _is_audit_model(obj1) or _is_audit_model(obj2):
            return _is_audit_model(obj1) and _is_audit_model(obj2)
        return None

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        is_audit = app_label == "api" and (model_name in AUDIT_MODELS)
        if db == "audit":
            return is_audit
        if is_audit:
            # Fresh main databases never get log tables.
            return False
        return None
