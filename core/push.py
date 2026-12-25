"""
ارسال اعلان فوری مرورگر (Web Push) با استفاده از کلیدهای VAPID.

نکته‌ی مهم: این ماژول هرگز نباید باعث شکستن جریان اصلی برنامه شود — اگر ارسال
push به هر دلیلی (اشتراک منقضی‌شده، قطعی شبکه و...) شکست بخورد، فقط لاگ
می‌شود و اعلان داخل‌برنامه‌ای (که همیشه در دیتابیس ثبت شده) دست‌نخورده می‌ماند.
"""
import json
import logging
import os

from django.conf import settings
from pywebpush import webpush, WebPushException

logger = logging.getLogger(__name__)


def send_push_to_user(user, title, message="", link=""):
    """برای تمام مرورگرهای مشترکِ این کاربر یک اعلان push می‌فرستد."""
    if not os.path.exists(settings.VAPID_PRIVATE_KEY_PATH):
        return  # push is not configured

    subscriptions = list(user.push_subscriptions.all())
    if not subscriptions:
        return

    payload = json.dumps({"title": title, "body": message, "link": link or "/"})

    for sub in subscriptions:
        try:
            webpush(
                subscription_info={
                    "endpoint": sub.endpoint,
                    "keys": {"p256dh": sub.p256dh, "auth": sub.auth},
                },
                data=payload,
                vapid_private_key=settings.VAPID_PRIVATE_KEY_PATH,
                vapid_claims={"sub": f"mailto:{settings.VAPID_CLAIMS_EMAIL}"},
            )
        except WebPushException as exc:
            status = getattr(exc.response, "status_code", None)
            if status in (404, 410):
                # اشتراک باطل/منقضی شده — از دیتابیس حذفش کن تا دیگر تلاش نشود
                sub.delete()
            else:
                logger.warning("Web push failed for user %s: %s", user, exc)
        except Exception:
            logger.exception("Unexpected error sending web push to user %s", user)
