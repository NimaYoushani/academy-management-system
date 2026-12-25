from django.db import migrations


def backfill_slots(apps, schema_editor):
    """
    برای کلاس‌های قبل از این قابلیت که فقط یک ساعت شروع/پایان مشترک برای همه‌ی
    weekdays داشتند، یک ردیف ClassScheduleSlot برای هرکدام از روزهایشان با همان
    ساعت مشترک می‌سازد — تا هیچ کلاس موجودی بعد از این تغییر، بدون ساعت جلسه نماند.
    """
    SchoolClass = apps.get_model("classes", "SchoolClass")
    ClassScheduleSlot = apps.get_model("classes", "ClassScheduleSlot")

    for school_class in SchoolClass.objects.exclude(weekdays="").exclude(start_time__isnull=True).exclude(end_time__isnull=True):
        codes = [c for c in school_class.weekdays.split(",") if c]
        for code in codes:
            ClassScheduleSlot.objects.get_or_create(
                school_class=school_class, weekday=code,
                defaults={"start_time": school_class.start_time, "end_time": school_class.end_time},
            )


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ("classes", "0005_classscheduleslot"),
    ]

    operations = [
        migrations.RunPython(backfill_slots, noop_reverse),
    ]
