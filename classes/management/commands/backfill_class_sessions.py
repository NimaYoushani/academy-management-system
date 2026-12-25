from django.core.management.base import BaseCommand

from core.models import DraftStatus
from classes.models import SchoolClass
from classes.services import generate_class_sessions


class Command(BaseCommand):
    help = (
        "برای کلاس‌های تاییدشده‌ای که پیش از فعال‌شدن ساخت خودکار جلسات ایجاد شده‌اند، "
        "جلسات جاافتاده را طبق برنامه‌ی هفتگی هر کلاس اضافه می‌کند. اجرای دوباره‌ی این "
        "دستور بی‌خطر است (فقط جلسات جدیدِ لازم را اضافه می‌کند، چیزی را دوباره نمی‌سازد)."
    )

    def handle(self, *args, **options):
        classes = SchoolClass.objects.filter(status=DraftStatus.APPROVED)
        total_created = 0
        touched_classes = 0
        for school_class in classes:
            created = generate_class_sessions(school_class)
            if created:
                touched_classes += 1
                total_created += created
                self.stdout.write(f"  {school_class.name}: {created} جلسه اضافه شد")
        self.stdout.write(self.style.SUCCESS(
            f"تمام شد — {total_created} جلسه در {touched_classes} کلاس (از {classes.count()} کلاس تاییدشده) اضافه شد."
        ))
