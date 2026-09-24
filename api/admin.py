from django.contrib import admin
from .models import Application


@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("id", "applicant_name", "project_name", "project_type", "decision_recommended", "created_at")
    list_filter = ("decision_recommended", "project_life_span", "project_significance")
    search_fields = ("applicant_name", "corporation_name", "project_name", "application_no")
