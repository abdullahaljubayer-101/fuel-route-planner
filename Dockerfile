# The API (Django) on Python 3.15, served by gunicorn on port 8000.
# The React app is deployed separately (Vercel); for local work run `make frontend-dev`.
FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_DEBUG=false \
    DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,0.0.0.0

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY config config
COPY routeplanner routeplanner
COPY data/stops.csv data/us_places.csv data/us_boundary.json data/
COPY manage.py .

# Static files (Leaflet for the map page, the API docs' own files) are collected at build time.
RUN DJANGO_SECRET_KEY=build-only python manage.py collectstatic --noinput

RUN useradd --create-home app && mkdir -p .cache && chown app .cache
USER app

EXPOSE 8000
# --preload loads the stop data once, before the workers start.
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--preload", "--timeout", "60"]
