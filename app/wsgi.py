"""Entry point untuk gunicorn: `gunicorn app.wsgi:app`."""
from . import create_app

app = create_app()
