"""Create single shared MPDC account — run once or on Render post-deploy.
Usage: python seed_mpdc_user.py  (or python manage.py shell < seed_mpdc_user.py)
Env: MPDC_USERNAME / MPDC_PASSWORD override defaults mpdc / mpdc123
"""
import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.contrib.auth import get_user_model

User = get_user_model()
username = os.getenv("MPDC_USERNAME", "mpdc")
password = os.getenv("MPDC_PASSWORD", "mpdc123")

if User.objects.filter(username=username).exists():
    u = User.objects.get(username=username)
    u.set_password(password)
    u.is_staff = True
    u.is_superuser = True
    u.is_active = True
    u.save()
    print(f"Updated user {username}")
else:
    User.objects.create_user(username=username, password=password, is_staff=True, is_superuser=True)
    print(f"Created user {username}")
print("Done — login at POST /api/auth/login/ with {username, password}")
