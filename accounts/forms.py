from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.contrib.auth.validators import UnicodeUsernameValidator
from .models import User, TeacherProfile, MentorProfile


def _clean_unique_username(username, current_user=None):
    """
    یکتا بودن نام کاربری را در کل جدول کاربران (استاد، منتور، مدیر و ...) چک می‌کند.

    چون فیلد «نام کاربری» در فرم‌های TeacherForm/MentorForm یک CharField دستی است
    (نه فیلدی که مستقیماً از روی مدل User ساخته شده باشد — چون این دو فرم برای
    ویرایش هم‌زمان TeacherProfile/MentorProfile و کاربر مرتبط با آن‌هاست)، اعتبارسنجی
    یکتایی که Django معمولاً خودش برای فیلدهای مدل انجام می‌دهد این‌جا اتفاق نمی‌افتد.
    بدون این چک، ارسال یک نام کاربری تکراری تا سطح دیتابیس پیش می‌رفت و به‌جای یک
    خطای روشن زیر همان فیلد فرم، با یک IntegrityError کل صفحه از کار می‌افتاد.
    """
    username = (username or "").strip()
    if not username:
        return username
    UnicodeUsernameValidator()(username)
    qs = User.objects.filter(username=username)
    if current_user is not None:
        qs = qs.exclude(pk=current_user.pk)
    if qs.exists():
        raise forms.ValidationError("این نام کاربری قبلاً برای کاربر دیگری استفاده شده است؛ لطفاً نام کاربری دیگری انتخاب کنید.")
    return username


class StyledAuthenticationForm(AuthenticationForm):
    username = forms.CharField(widget=forms.TextInput(attrs={
        "class": "form-input", "placeholder": "نام کاربری", "autofocus": True,
    }))
    password = forms.CharField(widget=forms.PasswordInput(attrs={
        "class": "form-input", "placeholder": "رمز عبور",
    }))

    error_messages = {
        "invalid_login": "نام کاربری یا رمز عبور اشتباه است.",
        "inactive": "این حساب کاربری غیرفعال شده است.",
    }


class StyledPasswordChangeForm(PasswordChangeForm):
    old_password = forms.CharField(label="رمز عبور فعلی", widget=forms.PasswordInput(attrs={"class": "form-input"}))
    new_password1 = forms.CharField(label="رمز عبور جدید", widget=forms.PasswordInput(attrs={"class": "form-input"}))
    new_password2 = forms.CharField(label="تکرار رمز عبور جدید", widget=forms.PasswordInput(attrs={"class": "form-input"}))


class TeacherForm(forms.ModelForm):
    first_name = forms.CharField(label="نام", widget=forms.TextInput(attrs={"class": "form-input"}))
    last_name = forms.CharField(label="نام خانوادگی", widget=forms.TextInput(attrs={"class": "form-input"}))
    phone = forms.CharField(label="شماره تماس", widget=forms.TextInput(attrs={"class": "form-input"}))
    username = forms.CharField(label="نام کاربری", widget=forms.TextInput(attrs={"class": "form-input"}))
    password = forms.CharField(label="رمز عبور", required=False,
                                widget=forms.PasswordInput(attrs={"class": "form-input",
                                                                   "placeholder": "برای عدم تغییر خالی بگذارید"}))

    class Meta:
        model = TeacherProfile
        fields = ["specialty", "experience", "resume", "photo", "is_active"]
        labels = {
            "specialty": "تخصص", "experience": "سابقه کاری", "resume": "رزومه",
            "photo": "تصویر", "is_active": "فعال",
        }
        widgets = {
            "specialty": forms.TextInput(attrs={"class": "form-input"}),
            "experience": forms.Textarea(attrs={"class": "form-input", "rows": 3}),
            "resume": forms.ClearableFileInput(attrs={"class": "form-input-file"}),
            "photo": forms.ClearableFileInput(attrs={"class": "form-input-file"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check"}),
        }

    def __init__(self, *args, instance=None, **kwargs):
        super().__init__(*args, instance=instance, **kwargs)
        if instance is not None and instance.pk:
            self.fields["first_name"].initial = instance.user.first_name
            self.fields["last_name"].initial = instance.user.last_name
            self.fields["phone"].initial = instance.user.phone
            self.fields["username"].initial = instance.user.username
            self.fields["password"].help_text = "برای عدم تغییر رمز خالی بگذارید"

    def clean_username(self):
        current_user = self.instance.user if (self.instance and self.instance.pk) else None
        return _clean_unique_username(self.cleaned_data.get("username"), current_user)


class MentorForm(forms.ModelForm):
    first_name = forms.CharField(label="نام", widget=forms.TextInput(attrs={"class": "form-input"}))
    last_name = forms.CharField(label="نام خانوادگی", widget=forms.TextInput(attrs={"class": "form-input"}))
    phone = forms.CharField(label="شماره تماس", widget=forms.TextInput(attrs={"class": "form-input"}))
    username = forms.CharField(label="نام کاربری", widget=forms.TextInput(attrs={"class": "form-input"}))
    password = forms.CharField(label="رمز عبور", required=False,
                                widget=forms.PasswordInput(attrs={"class": "form-input",
                                                                   "placeholder": "برای عدم تغییر خالی بگذارید"}))

    class Meta:
        model = MentorProfile
        fields = ["specialty", "experience", "photo", "is_active"]
        labels = {"specialty": "تخصص", "experience": "سابقه", "photo": "تصویر", "is_active": "فعال"}
        widgets = {
            "specialty": forms.TextInput(attrs={"class": "form-input"}),
            "experience": forms.Textarea(attrs={"class": "form-input", "rows": 3}),
            "photo": forms.ClearableFileInput(attrs={"class": "form-input-file"}),
            "is_active": forms.CheckboxInput(attrs={"class": "form-check"}),
        }

    def __init__(self, *args, instance=None, **kwargs):
        super().__init__(*args, instance=instance, **kwargs)
        if instance is not None and instance.pk:
            self.fields["first_name"].initial = instance.user.first_name
            self.fields["last_name"].initial = instance.user.last_name
            self.fields["phone"].initial = instance.user.phone
            self.fields["username"].initial = instance.user.username
            self.fields["password"].help_text = "برای عدم تغییر رمز خالی بگذارید"

    def clean_username(self):
        current_user = self.instance.user if (self.instance and self.instance.pk) else None
        return _clean_unique_username(self.cleaned_data.get("username"), current_user)
