from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Notification


@receiver(post_save, sender=Notification)
def push_on_notification_created(sender, instance, created, **kwargs):
    """با هر اعلان داخل‌برنامه‌ای جدید، تلاش می‌کند اعلان فوری مرورگر هم بفرستد.
    اگر کاربر اشتراک push نداشته باشد یا ارسال شکست بخورد، بی‌صدا رد می‌شود —
    اعلان داخل‌برنامه‌ای که قبلاً ثبت شده تحت هیچ شرایطی نباید تحت تأثیر قرار بگیرد.
    """
    if not created:
        return
    try:
        from .push import send_push_to_user
        send_push_to_user(instance.recipient, instance.title, instance.message, instance.link)
    except Exception:
        pass
