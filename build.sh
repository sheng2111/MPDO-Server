#!/usr/bin/env bash
# Render build script — referenced as Build Command: ./build.sh
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate
python manage.py migrate --database=audit
