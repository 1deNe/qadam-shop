"""Offline guard/view checks only. Database-layer and shop concurrency tests need PostgreSQL."""
from .settings import *  # noqa: F403
DATABASES = {'default': {'ENGINE':'django.db.backends.sqlite3','NAME':':memory:'}}
