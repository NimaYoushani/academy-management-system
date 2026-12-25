from django import forms
from .models import SchoolSettings, Announcement

TEXT = forms.TextInput(attrs={"class": "form-input"})
EMAIL = forms.EmailInput(attrs={"class": "form-input"})
NUM = forms.NumberInput(attrs={"class": "form-input"})
TEXTAREA = forms.Textarea(attrs={"class": "form-input", "rows": 3})
SELECT = forms.Select(attrs={"class": "form-input"})
FILE = forms.ClearableFileInput(attrs={"class": "form-input-file"})
CHECKBOX = forms.CheckboxInput(attrs={"class": "form-checkbox"})


class SchoolSettingsForm(forms.ModelForm):
    class Meta:
        model = SchoolSettings
        fields = [
            "name", "logo", "manager_name", "phone", "address", "email", "description", "internal_rules",
            "passing_grade", "exam_weight", "teacher_weight", "mentor_weight", "attendance_weight",
            "mild_decline_weeks", "severe_decline_weeks", "mild_growth_weeks", "strong_growth_weeks",
            "decline_growth_threshold",
            "attendance_managed_by",
            "attendance_window_minutes", "default_session_minutes",
            "min_class_capacity", "max_class_capacity", "default_sessions_count",
            "max_login_attempts",
            "sms_enabled", "sms_api_key", "sms_sender",
            "sms_tpl_report_card", "sms_tpl_attendance_absent", "sms_tpl_attendance_late",
        ]
        labels = {
            "name": "نام آموزشگاه", "logo": "لوگو", "manager_name": "نام مدیر آموزشگاه",
            "phone": "تلفن", "address": "آدرس", "email": "ایمیل",
            "description": "توضیحات", "internal_rules": "قوانین داخلی",
            "passing_grade": "نمره قبولی (از ۱۰۰)", "exam_weight": "وزن امتحان (%)",
            "teacher_weight": "وزن ارزیابی استاد (%)", "mentor_weight": "وزن ارزیابی منتور (%)",
            "attendance_weight": "وزن حضور و غیاب (%)",
            "mild_decline_weeks": "تعداد هفته برای افت ملایم", "severe_decline_weeks": "تعداد هفته برای افت شدید",
            "mild_growth_weeks": "تعداد هفته برای رشد ملایم", "strong_growth_weeks": "تعداد هفته برای رشد چشمگیر",
            "decline_growth_threshold": "آستانه نمره (افت/رشد)",
            "attendance_managed_by": "مسئول ثبت حضور و غیاب",
            "attendance_window_minutes": "بازه‌ی مجاز ثبت حضور و غیاب (دقیقه)",
            "default_session_minutes": "مدت پیش‌فرض هر جلسه (دقیقه)",
            "min_class_capacity": "حداقل ظرفیت کلاس", "max_class_capacity": "حداکثر ظرفیت کلاس",
            "default_sessions_count": "تعداد جلسات پیش‌فرض دوره",
            "max_login_attempts": "حداکثر تلاش ورود ناموفق",
            "sms_enabled": "ارسال پیامک فعال باشد", "sms_api_key": "کلید API کاوه‌نگار",
            "sms_sender": "شماره خط ارسال‌کننده",
            "sms_tpl_report_card": "متن پیامک کارنامه",
            "sms_tpl_attendance_absent": "متن پیامک غیبت",
            "sms_tpl_attendance_late": "متن پیامک تاخیر",
        }
        widgets = {
            "name": TEXT, "logo": FILE, "manager_name": TEXT, "phone": TEXT, "address": TEXT, "email": EMAIL,
            "description": TEXTAREA, "internal_rules": TEXTAREA,
            "passing_grade": NUM, "exam_weight": NUM, "teacher_weight": NUM, "mentor_weight": NUM,
            "attendance_weight": NUM,
            "mild_decline_weeks": NUM, "severe_decline_weeks": NUM, "mild_growth_weeks": NUM,
            "strong_growth_weeks": NUM, "decline_growth_threshold": NUM,
            "attendance_managed_by": SELECT,
            "attendance_window_minutes": NUM, "default_session_minutes": NUM,
            "min_class_capacity": NUM, "max_class_capacity": NUM, "default_sessions_count": NUM,
            "max_login_attempts": NUM,
            "sms_enabled": CHECKBOX, "sms_api_key": TEXT, "sms_sender": TEXT,
            "sms_tpl_report_card": forms.Textarea(attrs={"class": "form-input", "rows": 3}),
            "sms_tpl_attendance_absent": forms.Textarea(attrs={"class": "form-input", "rows": 2}),
            "sms_tpl_attendance_late": forms.Textarea(attrs={"class": "form-input", "rows": 2}),
        }

    def clean(self):
        cleaned = super().clean()
        weights = ["exam_weight", "teacher_weight", "mentor_weight", "attendance_weight"]
        if all(cleaned.get(w) is not None for w in weights):
            total = sum(cleaned[w] for w in weights)
            if total != 100:
                raise forms.ValidationError(f"مجموع وزن‌های ارزیابی باید ۱۰۰ باشد (الان {total} است).")
        return cleaned


class AnnouncementForm(forms.Form):
    """فرم ساخت و ارسال اطلاعیه گروهی؛ چون Announcement.classes به‌صورت دستی
    (بعد از بررسی send_to_all) ست می‌شود، این یک forms.Form ساده است نه ModelForm."""
    title = forms.CharField(label="عنوان", max_length=255, widget=TEXT)
    body = forms.CharField(label="متن اطلاعیه", widget=forms.Textarea(attrs={"class": "form-input", "rows": 5}))
    send_to_all = forms.BooleanField(label="ارسال به همه دانش‌آموزان", required=False, widget=CHECKBOX)
    classes = forms.ModelMultipleChoiceField(
        label="کلاس‌ها", required=False, queryset=None,
        widget=forms.SelectMultiple(attrs={"class": "form-input", "size": 8}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from classes.models import SchoolClass
        from core.models import DraftStatus
        self.fields["classes"].queryset = SchoolClass.objects.filter(
            status=DraftStatus.APPROVED
        ).select_related("course").order_by("-start_date")

    def clean(self):
        cleaned = super().clean()
        if not cleaned.get("send_to_all") and not cleaned.get("classes"):
            raise forms.ValidationError("حداقل یک کلاس انتخاب کنید یا گزینه «ارسال به همه» را بزنید.")
        return cleaned
