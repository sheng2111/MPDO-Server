from django.conf import settings
from django.conf.urls.static import static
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

# Serve uploaded media (PDF attachments) during development
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
