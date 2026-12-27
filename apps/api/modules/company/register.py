"""Routers of the company centre, included by main.py."""
from . import audit_log, dashboard, notifications, owner, settings

routers = (notifications.router, notifications.creator_router, notifications.cron_router, audit_log.router, settings.router, dashboard.router,
           owner.router)
