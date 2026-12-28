"""Production WSGI application with collected static files via WhiteNoise."""

import os

from django.conf import settings
from django.core.wsgi import get_wsgi_application
from whitenoise import WhiteNoise

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "aranea.settings")

# settings.STATIC_URL is relative ("static/"); WhiteNoise expects a URL path.
static_prefix = "/" + settings.STATIC_URL.lstrip("/")
application = WhiteNoise(
    get_wsgi_application(),
    root=settings.STATIC_ROOT,
    prefix=static_prefix,
)
