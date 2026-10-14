from django.contrib import admin
from .models import Application, ApplicationAttachment


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("id", "applicant_name", "project_name", "project_type", "decision_recommended", "created_at")
    list_filter = ("decision_recommended", "project_life_span", "project_significance")
    search_fields = ("applicant_name", "corporation_name", "project_name", "application_no")


@admin.register(ApplicationAttachment)
class ApplicationAttachmentAdmin(admin.ModelAdmin):
    list_display = ("id", "original_name", "kind", "content_type", "application", "size", "uploaded_at")
    list_filter = ("kind", "uploaded_at")
    search_fields = ("original_name", "application__application_no", "application__applicant_name")
