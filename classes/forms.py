from django import forms

from accounts.models import TeacherProfile, MentorProfile
from courses.models import Course
from students.models import Student
from core.models import DraftStatus
from .models import SchoolClass, ClassSession, WEEKDAY_CHOICES

TEXT = forms.TextInput(attrs={"class": "form-input"})
NUM = forms.NumberInput(attrs={"class": "form-input"})
DATE = forms.DateInput(attrs={"class": "form-input", "type": "date"})
TIME = forms.TimeInput(attrs={"class": "form-input", "type": "time"})


class StudentMultipleChoiceField(forms.ModelMultipleChoiceField):
    """نمایش نام + شماره تماس در برچسب هر گزینه تا هم قابل تشخیص باشد و هم قابل جستجو با شماره."""
    def label_from_instance(self, obj):
        return f"{obj.full_name} — {obj.phone}"


class SchoolClassForm(forms.ModelForm):
    weekdays = forms.MultipleChoiceField(
        choices=WEEKDAY_CHOICES, required=True, widget=forms.CheckboxSelectMultiple,
        label="روزهای برگزاری",
    )
    students = StudentMultipleChoiceField(
        queryset=Student.objects.filter(status=DraftStatus.APPROVED, is_active=True).order_by("first_name", "last_name"),
        required=False, widget=forms.CheckboxSelectMultiple, label="دانش‌آموزان",
    )

    class Meta:
        model = SchoolClass
        fields = ["name", "course", "teacher", "mentor", "capacity", "start_date", "end_date", "extra_sessions"]
        labels = {
            "name": "نام کلاس", "course": "دوره", "teacher": "استاد", "mentor": "منتور",
            "capacity": "ظرفیت", "start_date": "تاریخ شروع", "end_date": "تاریخ پایان",
            "extra_sessions": "جلسات اضافه‌ی این کلاس",
        }
        widgets = {
            "name": TEXT,
            "course": forms.Select(attrs={"class": "form-input"}),
            "teacher": forms.Select(attrs={"class": "form-input"}),
            "mentor": forms.Select(attrs={"class": "form-input"}),
            "capacity": NUM, "start_date": DATE, "end_date": DATE,
            "extra_sessions": forms.NumberInput(attrs={"class": "form-input", "min": "0"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["course"].queryset = Course.objects.filter(status="active")
        self.fields["teacher"].queryset = TeacherProfile.objects.filter(is_active=True)
        self.fields["mentor"].queryset = MentorProfile.objects.filter(is_active=True)

        # هر روز هفته یک جفت فیلد ساعت شروع/پایان مخصوص به خودش دارد — چون یک
        # کلاس واحد ممکن است روزهای مختلف هفته را در ساعت‌های متفاوتی برگزار کند
        # (مثلاً دوشنبه‌ها ۱۵ تا ۱۶:۳۰ و چهارشنبه‌ها ۱۸ تا ۱۹:۳۰). قبل از این، کل
        # کلاس فقط یک ساعت شروع/پایان مشترک برای همه‌ی weekdays داشت و چنین
        # برنامه‌هایی اصلاً قابل ثبت نبودند.
        existing_slots = {}
        if self.instance and self.instance.pk:
            existing_slots = self.instance.weekday_slots()
        for code, label in WEEKDAY_CHOICES:
            slot = existing_slots.get(code)
            self.fields[f"time_{code}_start"] = forms.TimeField(
                required=False, widget=TIME, label=f"ساعت شروع {label}",
                initial=slot[0] if slot else None,
            )
            self.fields[f"time_{code}_end"] = forms.TimeField(
                required=False, widget=TIME, label=f"ساعت پایان {label}",
                initial=slot[1] if slot else None,
            )

        if self.instance and self.instance.pk:
            self.fields["weekdays"].initial = self.instance.weekdays.split(",") if self.instance.weekdays else []
            self.fields["students"].initial = self.instance.enrollments.filter(
                status=DraftStatus.APPROVED
            ).values_list("student_id", flat=True)

    def clean(self):
        cleaned = super().clean()
        students = cleaned.get("students")
        capacity = cleaned.get("capacity")
        if students is not None and capacity is not None and students.count() > capacity:
            raise forms.ValidationError(
                f"تعداد دانش‌آموزان انتخاب‌شده ({students.count()}) بیشتر از ظرفیت کلاس ({capacity}) است."
            )

        weekday_map = dict(WEEKDAY_CHOICES)
        slots = {}
        for code in cleaned.get("weekdays") or []:
            start = cleaned.get(f"time_{code}_start")
            end = cleaned.get(f"time_{code}_end")
            label = weekday_map.get(code, code)
            if not start or not end:
                self.add_error(
                    f"time_{code}_start" if not start else f"time_{code}_end",
                    f"ساعت شروع و پایان روز «{label}» را وارد کنید.",
                )
                continue
            if end <= start:
                self.add_error(f"time_{code}_end", f"ساعت پایان روز «{label}» باید بعد از ساعت شروعش باشد.")
                continue
            slots[code] = (start, end)
        cleaned["_weekday_slots"] = slots
        return cleaned

    def save(self, commit=True):
        instance = super().save(commit=False)
        instance.weekdays = ",".join(self.cleaned_data["weekdays"])
        slots = self.cleaned_data.get("_weekday_slots") or {}
        # start_time/end_time روی خودِ کلاس به‌عنوان «بازه‌ی کلی» (اولین شروع تا
        # آخرین پایان در بین همه‌ی روزها) نگه داشته می‌شود — برای نمایش خلاصه در
        # جاهایی که هنوز به تفکیک هر روز نیازی ندارند (مثل ستون فهرست کلاس‌ها).
        if slots:
            instance.start_time = min(s for s, _ in slots.values())
            instance.end_time = max(e for _, e in slots.values())
        if commit:
            instance.save()
            self._sync_schedule_slots(instance, slots)
        return instance

    @staticmethod
    def _sync_schedule_slots(instance, slots):
        from .models import ClassScheduleSlot
        instance.schedule_slots.exclude(weekday__in=list(slots.keys())).delete()
        for code, (start, end) in slots.items():
            ClassScheduleSlot.objects.update_or_create(
                school_class=instance, weekday=code,
                defaults={"start_time": start, "end_time": end},
            )


class ClassSessionEditForm(forms.ModelForm):
    """ویرایش مستقیمِ تاریخ/ساعت یک جلسه‌ی مشخص — برای مواردی مثل قطعی برق که فقط
    همان یک جلسه باید در همان روز به ساعت دیگری منتقل شود (بدون لغو/جلسه‌ی جدید)."""
    class Meta:
        model = ClassSession
        fields = ["date", "start_time", "end_time", "topic"]
        labels = {"date": "تاریخ جلسه", "start_time": "ساعت شروع", "end_time": "ساعت پایان", "topic": "موضوع جلسه"}
        widgets = {"date": DATE, "start_time": TIME, "end_time": TIME, "topic": TEXT}

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_time"), cleaned.get("end_time")
        if start and end and end <= start:
            self.add_error("end_time", "ساعت پایان باید بعد از ساعت شروع باشد.")
        return cleaned
