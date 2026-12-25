from decimal import Decimal

from django import forms
from django.utils import timezone

from attendance.models import AttendanceRecord
from classes.models import ClassSession, ClassFile, TeacherAvailability, WEEKDAY_CHOICES
from core.models import ClassNote

TEXT = forms.TextInput(attrs={"class": "form-input"})
NUM = forms.NumberInput(attrs={"class": "form-input"})
DATE = forms.DateInput(attrs={"class": "form-input", "type": "date"})
TIME = forms.TimeInput(attrs={"class": "form-input", "type": "time"})
TEXTAREA = forms.Textarea(attrs={"class": "form-input", "rows": 3})
SELECT = forms.Select(attrs={"class": "form-input"})
FILE = forms.ClearableFileInput(attrs={"class": "form-input-file"})
CHECK = forms.CheckboxInput(attrs={"class": "form-check"})

# گزینه‌های امتیاز ۰ تا ۱۰ به‌صورت رادیو + گزینه‌ی «نظری ندارم»
SCORE_CHOICES = [(str(i), str(i)) for i in range(11)] + [("na", "نظری ندارم")]


class TeacherCommentForm(forms.Form):
    """نظر آزاد استاد برای درج در کارنامه‌ی دانش‌آموز (evaluations.TeacherComment)."""
    text = forms.CharField(
        label="نظر استاد",
        widget=forms.Textarea(attrs={"class": "form-input", "rows": 5, "placeholder": "نظر خود را درباره عملکرد این دانش‌آموز در این دوره بنویسید…"}),
    )


class TeacherWeeklyReportForm(forms.Form):
    """ثبت ارزیابی آموزشی هفتگی دانش‌آموز توسط استاد، بر اساس فرم ارزیابی دوره."""
    week_start = forms.DateField(label="هفته (تاریخ شروع)", widget=DATE, initial=timezone.now().date)
    notes = forms.CharField(label="توضیح متنی / نکات مهم", required=False, widget=TEXTAREA)
    suggestions = forms.CharField(label="پیشنهادات آموزشی", required=False, widget=TEXTAREA)

    def __init__(self, *args, questions=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.questions = list(questions or [])
        for q in self.questions:
            self.fields[f"q_{q.id}"] = forms.ChoiceField(
                label=q.text, choices=SCORE_CHOICES, initial="na",
                required=False, widget=forms.RadioSelect,
            )

    def question_fields(self):
        return [(q, self[f"q_{q.id}"]) for q in self.questions]

    def get_score(self, question):
        """امتیاز عددی سوال را برمی‌گرداند؛ اگر «نظری ندارم» انتخاب شده باشد None است."""
        value = self.cleaned_data.get(f"q_{question.id}")
        if not value or value == "na":
            return None
        return Decimal(value)


class AttendanceEntryForm(forms.Form):
    student_id = forms.IntegerField(widget=forms.HiddenInput())
    status = forms.ChoiceField(choices=AttendanceRecord.Status.choices, widget=SELECT)
    check_in = forms.TimeField(required=False, widget=TIME)
    check_out = forms.TimeField(required=False, widget=TIME)
    late_minutes = forms.IntegerField(required=False, min_value=0, initial=0, widget=NUM)
    early_leave_minutes = forms.IntegerField(required=False, min_value=0, initial=0, widget=NUM)


AttendanceFormSet = forms.formset_factory(AttendanceEntryForm, extra=0)


class ClassSessionForm(forms.ModelForm):
    """ثبت اطلاعات جلسه: موضوع تدریس‌شده، توضیحات، تکلیف/تمرین جلسه و فایل آموزشی."""

    class Meta:
        model = ClassSession
        fields = [
            "start_time", "end_time", "topic", "description",
            "homework", "material_file", "is_held",
        ]
        labels = {
            "start_time": "ساعت شروع",
            "end_time": "ساعت پایان",
            "topic": "موضوع تدریس شده",
            "description": "توضیحات جلسه",
            "homework": "تکلیف / تمرین جلسه",
            "material_file": "فایل آموزشی",
            "is_held": "این جلسه برگزار شده است",
        }
        widgets = {
            "start_time": TIME, "end_time": TIME,
            "topic": TEXT, "description": TEXTAREA, "homework": TEXTAREA,
            "material_file": FILE, "is_held": CHECK,
        }


class TeacherClassNoteForm(forms.ModelForm):
    audience = forms.ChoiceField(
        label="گیرنده",
        choices=[(v, l) for v, l in ClassNote.Audience.choices if v != ClassNote.Audience.TEACHER],
        widget=SELECT,
    )

    class Meta:
        model = ClassNote
        fields = ["audience", "subject", "content"]
        labels = {"subject": "موضوع", "content": "متن پیام"}
        widgets = {"subject": TEXT, "content": TEXTAREA}


class ClassFileForm(forms.ModelForm):
    class Meta:
        model = ClassFile
        fields = ["file_type", "title", "file", "link"]
        labels = {"file_type": "نوع فایل", "title": "عنوان", "file": "فایل", "link": "لینک (برای نوع لینک آموزشی)"}
        widgets = {"file_type": SELECT, "title": TEXT, "file": FILE, "link": TEXT}

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("file_type") == ClassFile.FileType.LINK:
            if not cleaned.get("link"):
                raise forms.ValidationError("برای نوع «لینک آموزشی»، وارد کردن لینک الزامی است.")
        elif not cleaned.get("file"):
            raise forms.ValidationError("برای این نوع فایل، بارگذاری یک فایل الزامی است.")
        return cleaned


class TeacherAvailabilityForm(forms.ModelForm):
    class Meta:
        model = TeacherAvailability
        fields = ["weekday", "start_time", "end_time"]
        labels = {"weekday": "روز هفته", "start_time": "از ساعت", "end_time": "تا ساعت"}
        widgets = {"weekday": SELECT, "start_time": TIME, "end_time": TIME}

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_time"), cleaned.get("end_time")
        if start and end and start >= end:
            raise forms.ValidationError("ساعت پایان باید بعد از ساعت شروع باشد.")
        return cleaned
