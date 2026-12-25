from decimal import Decimal

from django import forms

from attendance.models import AttendanceRecord
from equipment.models import Equipment, EquipmentRequest
from students.models import StudentIssue
from classes.models import MentorAvailability
from core.models import ClassNote

TEXT = forms.TextInput(attrs={"class": "form-input"})
NUM = forms.NumberInput(attrs={"class": "form-input"})
DATE = forms.DateInput(attrs={"class": "form-input", "type": "date"})
TIME = forms.TimeInput(attrs={"class": "form-input", "type": "time"})
TEXTAREA = forms.Textarea(attrs={"class": "form-input", "rows": 3})
SELECT = forms.Select(attrs={"class": "form-input"})

# گزینه‌های امتیاز ۰ تا ۱۰ به‌صورت رادیو + گزینه‌ی «نظری ندارم»
SCORE_CHOICES = [(str(i), str(i)) for i in range(11)] + [("na", "نظری ندارم")]


class MentorAvailabilityForm(forms.ModelForm):
    class Meta:
        model = MentorAvailability
        fields = ["weekday", "start_time", "end_time"]
        labels = {"weekday": "روز هفته", "start_time": "از ساعت", "end_time": "تا ساعت"}
        widgets = {"weekday": SELECT, "start_time": TIME, "end_time": TIME}

    def clean(self):
        cleaned = super().clean()
        start, end = cleaned.get("start_time"), cleaned.get("end_time")
        if start and end and start >= end:
            raise forms.ValidationError("ساعت پایان باید بعد از ساعت شروع باشد.")
        return cleaned


class MentorWeekAnswerForm(forms.Form):
    """فرم ارزیابی یک دانش‌آموز در یک باکس هفته‌ی مشخص (بدون فیلد تاریخ — تاریخ از باکس هفته تعیین می‌شود)."""
    notes = forms.CharField(label="توضیحات تکمیلی", required=False, widget=TEXTAREA)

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
    """وضعیت حضور + دقایق تاخیر/خروج زودهنگام (فقط برای همان دو وضعیت لازم است).
    عمداً هیچ فیلد ساعت ورود/خروجی ندارد — مبنای محاسبه‌ی دقایق حضور، مدت خودِ
    جلسه منهای همین دو عدد است (رجوع کنید به attendance.services)."""
    student_id = forms.IntegerField(widget=forms.HiddenInput())
    status = forms.ChoiceField(choices=AttendanceRecord.Status.choices, widget=forms.RadioSelect)
    late_minutes = forms.IntegerField(required=False, min_value=0, initial=0, widget=NUM)
    early_leave_minutes = forms.IntegerField(required=False, min_value=0, initial=0, widget=NUM)


AttendanceFormSet = forms.formset_factory(AttendanceEntryForm, extra=0)


class StudentIssueForm(forms.ModelForm):
    class Meta:
        model = StudentIssue
        fields = ["issue_type", "description", "severity", "suggestion"]
        labels = {
            "issue_type": "نوع مشکل", "description": "توضیحات",
            "severity": "شدت مشکل", "suggestion": "پیشنهاد راهکار",
        }
        widgets = {
            "issue_type": SELECT, "description": TEXTAREA,
            "severity": SELECT, "suggestion": TEXTAREA,
        }


class EquipmentRequestForm(forms.ModelForm):
    class Meta:
        model = EquipmentRequest
        fields = ["equipment", "quantity", "description"]
        labels = {"equipment": "وسیله مورد نیاز", "quantity": "تعداد", "description": "توضیحات"}
        widgets = {"equipment": SELECT, "quantity": NUM, "description": TEXTAREA}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["equipment"].queryset = Equipment.objects.all()


class EquipmentReturnForm(forms.Form):
    CONDITION_CHOICES = [("ok", "سالم"), ("broken", "خراب")]
    equipment = forms.ModelChoiceField(queryset=Equipment.objects.all(), label="وسیله", widget=SELECT)
    quantity = forms.IntegerField(label="تعداد برگشتی", min_value=1, widget=NUM)
    condition = forms.ChoiceField(label="وضعیت وسیله", choices=CONDITION_CHOICES, widget=SELECT)
    description = forms.CharField(label="توضیحات", required=False, widget=TEXTAREA)


class ClassNoteForm(forms.ModelForm):
    audience = forms.ChoiceField(
        label="گیرنده",
        choices=[(v, l) for v, l in ClassNote.Audience.choices if v != ClassNote.Audience.MENTOR],
        widget=SELECT,
    )

    class Meta:
        model = ClassNote
        fields = ["audience", "subject", "content"]
        labels = {"audience": "گیرنده", "subject": "موضوع", "content": "متن پیام"}
        widgets = {"subject": TEXT, "content": TEXTAREA}
