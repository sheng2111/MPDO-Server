from django.db import models


class Application(models.Model):
    """MPDC Locational Clearance / Evaluation Report application."""

    DECISION_CHOICES = [
        ("Approved", "Approved"),
        ("Not Approved", "Not Approved"),
        ("Deferred", "Deferred"),
    ]
    LIFESPAN_CHOICES = [
        ("permanent", "Permanent"),
        ("specific", "Specific Years"),
        ("temporary", "Temporary"),
    ]
    SIGNIFICANCE_CHOICES = [
        ("local", "Local"),
        ("national", "National"),
    ]
    STATUS_CHOICES = [
        ("proposed", "Proposed"),
        ("complete", "Complete"),
        ("operational", "Operational"),
        ("percent", "% Complete"),
        ("others", "Others"),
    ]

    # Application Details
    application_no = models.CharField(max_length=50, default="CLUPZ – 26-0*-00**")
    decision_no = models.CharField(max_length=50, default="LC -26-0*-00**")
    date_of_receipt = models.DateField(null=True, blank=True)
    date_of_issue = models.DateField(null=True, blank=True)

    # Applicant & Project Info
    applicant_name = models.CharField(max_length=255, blank=True, default="")
    corporation_name = models.CharField(max_length=255, blank=True, default="")
    applicant_address = models.CharField(max_length=500, blank=True, default="")
    applicant_contact = models.CharField(max_length=100, blank=True, default="")
    corporation_address = models.CharField(max_length=500, blank=True, default="")
    corporation_contact = models.CharField(max_length=100, blank=True, default="")
    project_name = models.CharField(max_length=255, blank=True, default="")
    project_location = models.CharField(max_length=500, blank=True, default="")
    right_over_land = models.CharField(max_length=100, blank=True, default="")
    building_area = models.CharField(max_length=100, blank=True, default="")
    or_no = models.CharField(max_length=100, blank=True, default="")
    or_date_issued = models.DateField(null=True, blank=True)
    or_amount = models.CharField(max_length=100, blank=True, default="")

    # Evaluation fields
    project_type = models.CharField(max_length=100, blank=True, default="")
    lot_area = models.CharField(max_length=100, blank=True, default="")
    bldg_area = models.CharField(max_length=100, blank=True, default="")
    location = models.CharField(max_length=500, blank=True, default="")
    project_life_span = models.CharField(max_length=20, choices=LIFESPAN_CHOICES, default="permanent")
    project_significance = models.CharField(max_length=20, choices=SIGNIFICANCE_CHOICES, default="local")
    project_classification = models.CharField(max_length=100, blank=True, default="")
    right_over = models.CharField(max_length=100, blank=True, default="")
    site_zoning = models.CharField(max_length=100, blank=True, default="")
    land_uses_vicinity = models.CharField(max_length=500, blank=True, default="General Residential Zone")
    legal_bases = models.CharField(max_length=255, blank=True, default="RES. 120 S. 2002")
    findings = models.CharField(max_length=255, blank=True, default="Passed-Compatible")
    decision_recommended = models.CharField(max_length=20, choices=DECISION_CHOICES, blank=True, default="")
    date_of_inspection = models.DateField(null=True, blank=True)
    project_status = models.CharField(max_length=20, blank=True, default="")
    area_info_true = models.BooleanField(default=True)
    north_lot = models.CharField(max_length=100, blank=True, default="")
    south_lot = models.CharField(max_length=100, blank=True, default="")
    east_lot = models.CharField(max_length=100, blank=True, default="")
    west_lot = models.CharField(max_length=100, blank=True, default="")
    land_uses_within = models.CharField(max_length=255, blank=True, default="")
    crop_type = models.CharField(max_length=255, blank=True, default="")
    tenancy_status = models.CharField(max_length=20, blank=True, default="")
    urban_area_dist = models.CharField(max_length=50, blank=True, default="")
    highway_dist = models.CharField(max_length=50, blank=True, default="")
    municipal_hall_dist = models.CharField(max_length=50, blank=True, default="")
    market_dist = models.CharField(max_length=50, blank=True, default="")
    school_dist = models.CharField(max_length=50, blank=True, default="")

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.application_no} - {self.applicant_name or 'Unnamed'}"


class ApplicationAttachment(models.Model):
    """A document attached to an application: PDF, image or Office file."""

    application = models.ForeignKey(
        Application, related_name="attachments", on_delete=models.CASCADE
    )
    file = models.FileField(upload_to="attachments/%Y/%m/")
    original_name = models.CharField(max_length=255, blank=True, default="")
    content_type = models.CharField(max_length=150, blank=True, default="")
    kind = models.CharField(
        max_length=10,
        choices=[("pdf", "PDF"), ("image", "Image"), ("office", "Office")],
        default="pdf",
    )
    preview_pdf = models.FileField(
        upload_to="previews/%Y/%m/", null=True, blank=True
    )
    size = models.PositiveIntegerField(default=0)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["uploaded_at", "id"]

    def __str__(self):
        return self.original_name or self.file.name

    def delete(self, *args, **kwargs):
        # Remove the physical files (original + generated preview) with the row.
        storage = self.file.storage
        name = self.file.name
        preview_storage = self.preview_pdf.storage if self.preview_pdf else None
        preview_name = self.preview_pdf.name if self.preview_pdf else None
        super().delete(*args, **kwargs)
        for store, path in ((storage, name), (preview_storage, preview_name)):
            if path:
                try:
                    if store.exists(path):
                        store.delete(path)
                except Exception:
                    pass


class RequestLog(models.Model):
    """One row per API call — powers the API requests / Errors / Investigate tabs.

    Never stores request bodies (login posts carry passwords).
    """

    request_id = models.CharField(max_length=32, unique=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    username = models.CharField(max_length=150, blank=True, default="", db_index=True)
    method = models.CharField(max_length=10, db_index=True)
    path = models.CharField(max_length=500)
    status_code = models.PositiveIntegerField(db_index=True)
    duration_ms = models.PositiveIntegerField(default=0)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True, default="")
    error = models.TextField(blank=True, default="")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.method} {self.path} → {self.status_code}"


class AuditLog(models.Model):
    """Who did what to which record — powers the Audit logs / Security / Report tabs.

    Delete entries carry a full snapshot of the removed object in `details`,
    so a deleted application can always be reconstructed.
    """

    ACTIONS = [
        ("login", "Login"),
        ("login_failed", "Failed login"),
        ("create", "Create"),
        ("update", "Update"),
        ("delete", "Delete"),
        ("attach", "Attach files"),
        ("detach", "Delete attachment"),
        ("forbidden", "Forbidden (403)"),
    ]

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    request_id = models.CharField(max_length=32, blank=True, default="", db_index=True)
    actor = models.CharField(max_length=150, db_index=True)
    action = models.CharField(max_length=20, choices=ACTIONS, db_index=True)
    object_type = models.CharField(max_length=50, blank=True, default="")
    object_id = models.CharField(max_length=50, blank=True, default="")
    object_repr = models.CharField(max_length=200, blank=True, default="")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True, default="")
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.actor} {self.action} {self.object_type}#{self.object_id}"
