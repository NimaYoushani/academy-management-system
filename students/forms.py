from django import forms
from .models import Student


TEXT = forms.TextInput(attrs={"class": "form-input"})
DATE = forms.DateInput(attrs={"class": "form-input", "type": "date"})
TEXTAREA = forms.Textarea(attrs={"class": "form-input", "rows": 3})


class StudentForm(forms.ModelForm):
    class Meta:
        model = Student
        fields = [
            "first_name", "last_name", "phone", "parent_phone", "father_name", "father_phone",
            "mother_phone", "birth_date", "gender",
            "address", "photo", "current_level", "programming_background", "learning_goal",
            "description",
        ]
        labels = {
            "first_name": "نام", "last_name": "نام خانوادگی", "phone": "شماره تماس",
            "parent_phone": "شماره تماس والدین", "father_name": "نام پدر",
            "father_phone": "شماره تماس پدر", "mother_phone": "شماره تماس مادر",
            "birth_date": "تاریخ تولد", "gender": "جنسیت",
            "address": "آدرس", "photo": "تصویر", "current_level": "سطح فعلی",
            "programming_background": "سابقه برنامه‌نویسی", "learning_goal": "هدف یادگیری",
            "description": "توضیحات",
        }
        widgets = {
            "first_name": TEXT, "last_name": TEXT, "phone": TEXT, "parent_phone": TEXT,
            "father_name": TEXT, "father_phone": TEXT, "mother_phone": TEXT,
            "birth_date": DATE,
            "gender": forms.Select(attrs={"class": "form-input"}),
            "address": TEXT,
            "photo": forms.ClearableFileInput(attrs={"class": "form-input-file"}),
            "current_level": forms.Select(attrs={"class": "form-input"}),
            "programming_background": TEXTAREA, "learning_goal": TEXTAREA, "description": TEXTAREA,
        }
