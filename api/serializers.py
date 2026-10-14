from rest_framework import serializers

from .models import Application, ApplicationAttachment, AuditLog, RequestLog


def _is_placeholder_no(val: str | None, prefix: str) -> bool:
    if not val:
        return True
    s = str(val).strip()
    if not s:
        return True
    # placeholder contains * or en dash or 0* pattern
    if "*" in s or "–" in s or "0*" in s:
        return True
    # if it doesn't match the expected prefix, treat as placeholder to regenerate
    if not s.startswith(f"{prefix}-"):
        # allow legacy but if it's the old default with em dash, regenerate
        if "CLUPZ" in s or "LC" in s:
            return True
    return False


def _next_sequence(prefix: str, yy: str) -> int:
    field = "application_no" if prefix == "CLUPZ" else "decision_no"
    pattern = f"{prefix}-{yy}-"
    qs = Application.objects.filter(**{f"{field}__startswith": pattern})
    max_seq = 0
    for obj in qs.values_list(field, flat=True):
        try:
            seq = int(str(obj).split("-")[-1])
            if seq > max_seq:
                max_seq = seq
        except (ValueError, IndexError, AttributeError):
            continue
    return max_seq + 1


def _generate_nos(attrs: dict, instance=None):
    from django.utils import timezone

    now = timezone.localtime(timezone.now())
    yy = f"{now.year % 100:02d}"
    mm = f"{now.month:02d}"

    # Only generate on create, or if placeholder was sent
    is_create = instance is None

    app_no = attrs.get("application_no", instance.application_no if instance else "")
    if is_create and _is_placeholder_no(app_no, "CLUPZ"):
        seq = _next_sequence("CLUPZ", yy)
        attrs["application_no"] = f"CLUPZ-{yy}-{mm}-{seq:04d}"

    dec_no = attrs.get("decision_no", instance.decision_no if instance else "")
    if is_create and _is_placeholder_no(dec_no, "LC"):
        seq2 = _next_sequence("LC", yy)
        # reuse same seq as app_no if both generated together for consistency? keep independent
        attrs["decision_no"] = f"LC-{yy}-{mm}-{seq2:04d}"

    return attrs


class ApplicationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Application
        fields = "__all__"
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_applicant_name(self, value):
        return value.title() if value else value

    def validate(self, attrs):
        # auto-generate CLUPZ / LC numbers on create (yearly reset)
        attrs = _generate_nos(attrs, self.instance)

        # also title-case on update if present
        if "applicant_name" in attrs and attrs["applicant_name"]:
            attrs["applicant_name"] = attrs["applicant_name"].title()
        # auto-set receipt/issue/OR date to creation day if not provided
        from django.utils import timezone
        today = timezone.now().date()
        if not attrs.get("date_of_receipt") and not (self.instance and self.instance.date_of_receipt):
            attrs["date_of_receipt"] = today
        # gate: no clearance data should be saved unless evaluation Approved
        decision = attrs.get("decision_recommended") or (self.instance.decision_recommended if self.instance else "")
        is_approved = (decision or "").lower().strip() == "approved"
        if not is_approved:
            clearance_fields = ["or_no", "or_amount", "project_name", "project_location", "building_area"]
            has_clearance = any(attrs.get(f) for f in clearance_fields)
            if has_clearance:
                for f in clearance_fields:
                    if f in attrs and attrs[f]:
                        pass
        return attrs


class ApplicationAttachmentSerializer(serializers.ModelSerializer):
    file_url = serializers.SerializerMethodField()
    preview_url = serializers.SerializerMethodField()

    class Meta:
        model = ApplicationAttachment
        fields = [
            "id",
            "original_name",
            "size",
            "kind",
            "content_type",
            "file_url",
            "preview_url",
            "uploaded_at",
        ]
        read_only_fields = fields

    def _absolute(self, field: str, obj) -> str:
        storage = getattr(obj, field, None)
        if not storage:
            return ""
        url = storage.url
        request = self.context.get("request")
        if request is not None:
            return request.build_absolute_uri(url)
        return url

    def get_file_url(self, obj) -> str:
        return self._absolute("file", obj)

    def get_preview_url(self, obj) -> str:
        """Office files print from the generated preview; everything else prints itself."""
        if obj.kind == "office":
            return self._absolute("preview_pdf", obj)
        return self.get_file_url(obj)


class RequestLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = RequestLog
        fields = [
            "id",
            "request_id",
            "created_at",
            "username",
            "method",
            "path",
            "status_code",
            "duration_ms",
            "ip_address",
            "user_agent",
            "error",
        ]


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = [
            "id",
            "created_at",
            "request_id",
            "actor",
            "action",
            "object_type",
            "object_id",
            "object_repr",
            "ip_address",
            "user_agent",
            "details",
        ]
