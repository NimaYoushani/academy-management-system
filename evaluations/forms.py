from django import forms
from .models import EvaluationForm, EvaluationQuestion, Exam

TEXT = forms.TextInput(attrs={"class": "form-input"})
TEXTAREA = forms.Textarea(attrs={"class": "form-input", "rows": 2})
SELECT = forms.Select(attrs={"class": "form-input"})
DATE = forms.DateInput(attrs={"class": "form-input", "type": "date"})
NUM = forms.NumberInput(attrs={"class": "form-input"})
SCORE = forms.NumberInput(attrs={"class": "form-input", "step": "0.25"})
CHECK = forms.CheckboxInput(attrs={"class": "form-check"})


class ExamForm(forms.ModelForm):
    class Meta:
        model = Exam
        fields = ["title", "exam_type", "exam_date", "max_score"]
        labels = {"title": "عنوان امتحان", "exam_type": "نوع امتحان", "exam_date": "تاریخ امتحان", "max_score": "حداکثر نمره"}
        widgets = {"title": TEXT, "exam_type": SELECT, "exam_date": DATE, "max_score": NUM}


class GradeEntryForm(forms.Form):
    student_id = forms.IntegerField(widget=forms.HiddenInput())
    score = forms.DecimalField(required=False, min_value=0, decimal_places=2, widget=SCORE, label="نمره")
    description = forms.CharField(required=False, widget=TEXTAREA, label="توضیحات")

    def __init__(self, *args, max_score=100, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["score"].max_value = max_score
        self.fields["score"].widget.attrs["max"] = str(max_score)


GradeFormSet = forms.formset_factory(GradeEntryForm, extra=0)


class EvaluationFormForm(forms.ModelForm):
    class Meta:
        model = EvaluationForm
        fields = ["title", "form_for", "is_active"]
        labels = {"title": "عنوان فرم", "form_for": "مربوط به", "is_active": "فعال"}
        widgets = {"title": TEXT, "form_for": SELECT, "is_active": CHECK}


class EvaluationQuestionForm(forms.ModelForm):
    class Meta:
        model = EvaluationQuestion
        fields = ["text", "question_type", "skill_label", "choices"]
        labels = {
            "text": "متن سوال", "question_type": "نوع سوال", "skill_label": "برچسب کوتاه مهارت",
            "choices": "گزینه‌ها (با , جدا شود)",
        }
        widgets = {"text": TEXTAREA, "question_type": SELECT, "skill_label": TEXT, "choices": TEXT}
        help_texts = {
            "choices": "فقط برای نوع «انتخابی» استفاده می‌شود، مثال: عالی,خوب,متوسط,ضعیف",
            "skill_label": "فقط برای نوع «امتیازی» — یک نام کوتاه برای این مهارت (مثلاً «حل مسئله») که در نمودار روند پیشرفت هفتگی دانش‌آموز نمایش داده می‌شود. خالی بماند تا خودکار از متن سوال ساخته شود.",
        }
