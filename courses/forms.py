from django import forms
from .models import Course

TEXT = forms.TextInput(attrs={"class": "form-input"})
NUM = forms.NumberInput(attrs={"class": "form-input"})
TEXTAREA = forms.Textarea(attrs={"class": "form-input", "rows": 3})


class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = [
            "title", "description", "category", "level", "sessions_count", "duration_weeks",
            "status", "exam_weight", "teacher_weight", "mentor_weight", "attendance_weight",
            "teacher_eval_form", "mentor_eval_form",
        ]
        labels = {
            "title": "عنوان دوره", "description": "توضیحات", "category": "دسته‌بندی",
            "level": "سطح", "sessions_count": "تعداد جلسات", "duration_weeks": "مدت دوره (هفته)",
            "status": "وضعیت", "exam_weight": "وزن امتحان (%)", "teacher_weight": "وزن گزارش استاد (%)",
            "mentor_weight": "وزن گزارش منتور (%)", "attendance_weight": "وزن حضور (%)",
            "teacher_eval_form": "فرم ارزیابی استاد", "mentor_eval_form": "فرم ارزیابی منتور",
        }
        widgets = {
            "title": TEXT, "description": TEXTAREA, "category": TEXT, "level": TEXT,
            "sessions_count": NUM, "duration_weeks": NUM,
            "status": forms.Select(attrs={"class": "form-input"}),
            "exam_weight": NUM, "teacher_weight": NUM, "mentor_weight": NUM, "attendance_weight": NUM,
            "teacher_eval_form": forms.Select(attrs={"class": "form-input"}),
            "mentor_eval_form": forms.Select(attrs={"class": "form-input"}),
        }

    def clean(self):
        cleaned = super().clean()
        weights = [cleaned.get(f) for f in ["exam_weight", "teacher_weight", "mentor_weight", "attendance_weight"]]
        if all(w is not None for w in weights) and sum(weights) != 100:
            raise forms.ValidationError("مجموع وزن‌های ارزیابی باید دقیقاً ۱۰۰٪ باشد.")
        return cleaned
