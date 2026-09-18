"""
Settings package.

- base.py         : shared settings, driven by environment variables
- development.py  : local development overrides (default for manage.py)
- production.py   : hardened settings for deployment

Select with DJANGO_SETTINGS_MODULE, e.g. ``config.settings.production``.
"""
