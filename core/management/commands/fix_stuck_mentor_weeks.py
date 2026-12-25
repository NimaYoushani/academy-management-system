"""
دستور یک‌بارمصرف برای رفع رکوردهای «هفته‌ی گزارش منتور» که به‌خاطر یک باگ
(admin_unlocked که بعد از تکمیل مجدد پاک نمی‌شد) در گزارش عملکرد منتورها
به‌اشتباه «ثبت‌نشده» نشان داده می‌شدند — با اینکه منتور برای همه‌ی
دانش‌آموزان آن هفته واقعاً گزارش ثبت کرده بود.

اجرا (یک‌بار، بعد از دیپلوی این نسخه):
    python manage.py fix_stuck_mentor_weeks
    python manage.py fix_stuck_mentor_weeks --dry-run   # فقط نمایش، بدون ذخیره
"""
from django.core.management.base import BaseCommand
from django.utils import timezone


class Command(BaseCommand):
    help = "هفته‌های گزارش منتور که همه‌ی دانش‌آموزانشان گزارش دارند ولی هنوز completed علامت نخورده‌اند را رفع می‌کند."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="فقط نمایش موارد، بدون تغییر در دیتابیس")

    def handle(self, *args, **options):
        from classes.models import SchoolClass
        from core.models import DraftStatus
        from evaluations.models import MentorReportWeek, MentorReport
        from evaluations.services import mentor_report_week_rows, mentor_report_week_bounds

        dry_run = options["dry_run"]
        fixed = 0

        classes = SchoolClass.objects.filter(status=DraftStatus.APPROVED, mentor__isnull=False)
        for sc in classes:
            if not sc.start_date:
                continue
            for row in mentor_report_week_rows(sc):
                if row["status"] not in ("missed", "unlocked"):
                    continue
                if row["students_total"] == 0 or row["reported_count"] != row["students_total"]:
                    continue

                week_state = MentorReportWeek.objects.filter(school_class=sc, week_index=row["index"]).first()
                if week_state and week_state.is_completed:
                    continue  # از قبل درست است (مورد آن ۷۴ موردی که با فیکس status حل شد)

                start, _ = mentor_report_week_bounds(sc, row["index"])
                last_report_at = (
                    MentorReport.objects.filter(school_class=sc, week_start=start)
                    .order_by("-created_at").values_list("created_at", flat=True).first()
                )

                self.stdout.write(
                    f"{'[dry-run] ' if dry_run else ''}تکمیل: {sc.name} — هفته {row['index']} "
                    f"({row['reported_count']}/{row['students_total']} دانش‌آموز)"
                )
                fixed += 1
                if dry_run:
                    continue

                week_state = week_state or MentorReportWeek(school_class=sc, week_index=row["index"])
                week_state.is_completed = True
                week_state.completed_at = last_report_at or timezone.now()
                week_state.admin_unlocked = False
                week_state.unlocked_by = None
                week_state.unlocked_at = None
                week_state.save()

        self.stdout.write(self.style.SUCCESS(
            f"{'(dry-run) ' if dry_run else ''}{fixed} هفته رفع شد." if fixed else "هیچ هفته‌ی گیرافتاده‌ای پیدا نشد."
        ))
