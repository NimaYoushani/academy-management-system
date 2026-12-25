from django import forms
from .models import Equipment, EquipmentCategory

TEXT = forms.TextInput(attrs={"class": "form-input"})
NUM = forms.NumberInput(attrs={"class": "form-input"})
TEXTAREA = forms.Textarea(attrs={"class": "form-input", "rows": 3})
SELECT = forms.Select(attrs={"class": "form-input"})


class EquipmentCategoryForm(forms.ModelForm):
    class Meta:
        model = EquipmentCategory
        fields = ["name"]
        labels = {"name": "نام دسته‌بندی"}
        widgets = {"name": TEXT}


class EquipmentForm(forms.ModelForm):
    class Meta:
        model = Equipment
        fields = ["name", "category", "total_count", "available_count", "status", "description"]
        labels = {
            "name": "نام تجهیز", "category": "دسته‌بندی", "total_count": "تعداد کل",
            "available_count": "تعداد موجود", "status": "وضعیت", "description": "توضیحات",
        }
        widgets = {
            "name": TEXT, "category": SELECT, "total_count": NUM, "available_count": NUM,
            "status": SELECT, "description": TEXTAREA,
        }

    def clean(self):
        cleaned = super().clean()
        total = cleaned.get("total_count")
        available = cleaned.get("available_count")
        if total is not None and available is not None and available > total:
            raise forms.ValidationError("تعداد موجود نمی‌تواند بیشتر از تعداد کل باشد.")
        return cleaned


class EquipmentActionForm(forms.Form):
    """فرم مشترک برای خروج مستقیم، بازگشت، اعلام خرابی و تعمیر."""
    school_class = forms.ModelChoiceField(
        queryset=None, required=False, label="کلاس (اختیاری)", widget=SELECT,
    )
    quantity = forms.IntegerField(min_value=1, initial=1, label="تعداد", widget=NUM)
    note = forms.CharField(required=False, label="یادداشت", widget=TEXTAREA)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from classes.models import SchoolClass
        from core.models import DraftStatus
        self.fields["school_class"].queryset = SchoolClass.objects.filter(status=DraftStatus.APPROVED)
