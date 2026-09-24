from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


def root_health(request):
    return JsonResponse({"status": "ok", "message": "MPDC-SERVER running"})


urlpatterns = [
    path("", root_health, name="root-health"),
    path("admin/", admin.site.urls),
    path("api/", include("api.urls")),
]
