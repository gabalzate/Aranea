"""Gunicorn configuration for the ARANEA Django application."""

import os

bind = "0.0.0.0:8000"
workers = int(os.getenv("GUNICORN_WORKERS", "3"))
worker_class = "sync"

# Research can make web requests slower than ordinary CRUD. Start with two
# minutes and tune from observed durations; long management commands run
# outside Gunicorn and are not bounded by this timeout.
timeout = int(os.getenv("GUNICORN_TIMEOUT", "120"))
graceful_timeout = 30
keepalive = 5

max_requests = 1000
max_requests_jitter = 100

accesslog = "-"
errorlog = "-"
loglevel = os.getenv("GUNICORN_LOG_LEVEL", "info")
capture_output = True

# Only Caddy can reach the web service on the private Compose network; do not
# publish port 8000 publicly while trusting forwarded headers from this range.
forwarded_allow_ips = os.getenv("GUNICORN_FORWARDED_ALLOW_IPS", "*")
secure_scheme_headers = {"X-FORWARDED-PROTO": "https"}
