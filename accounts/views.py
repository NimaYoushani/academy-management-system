from django.contrib import messages
from django.contrib.auth import login as auth_login, logout as auth_logout, get_user_model, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.db import transaction, IntegrityError
from django.db.models import Q
from django.shortcuts import render, redirect, get_object_or_404

from core.middleware import log_action
from core.models import SchoolSettings
from .decorators import admin_required
from .forms import StyledAuthenticationForm, StyledPasswordChangeForm, TeacherForm, MentorForm
from .models import TeacherProfile, MentorProfile

User = get_user_model()


PERMISSION_MATRIX = [
    {
        "module": "دانش‌آموزان", "admin": "مشاهده / ایجاد / ویرایش / غیرفعال‌سازی / خروجی",
        "teacher": "مشاهده (فقط دانش‌آموزان کلاس‌های خودش)", "mentor": "مشاهده (فقط دانش‌آموزان کلاس‌های خودش)",
    },
    {
        "module": "دوره‌ها", "admin": "مشاهده / ایجاد / ویرایش / تغییر وضعیت",
        "teacher": "—", "mentor": "—",
    },
    {
        "module": "کلاس‌ها", "admin": "مشاهده / ایجاد / ویرایش / تایید (Draft)",
        "teacher": "مشاهده (فقط کلاس‌های خودش)", "mentor": "مشاهده (فقط کلاس‌های خودش)",
    },
    {
        "module": "امتحانات و نمرات", "admin": "تعریف امتحان / ثبت و ویرایش نمره / کارنامه",
        "teacher": "ثبت و ویرایش نمره (فقط کلاس‌های خودش)", "mentor": "—",
    },
    {
        "module": "گزارش هفتگی ارزیابی", "admin": "مشاهده (گزارش‌های مدیریتی)",
        "teacher": "ثبت و ویرایش (فقط دانش‌آموزان کلاس‌های خودش)",
        "mentor": "ثبت و ویرایش (فقط دانش‌آموزان کلاس‌های خودش)",
    },
    {
        "module": "حضور و غیاب", "admin": "مشاهده (جنگو ادمین)",
        "teacher": "ثبت (فقط اگر تنظیمات، استاد-محور باشد)",
        "mentor": "ثبت (فقط اگر تنظیمات، منتور-محور باشد)",
    },
    {
        "module": "جلسات و تکالیف و فایل‌های آموزشی", "admin": "مشاهده", "teacher": "ثبت و ویرایش (فقط کلاس‌های خودش)", "mentor": "—",
    },
    {
        "module": "تجهیزات", "admin": "مشاهده / ایجاد / ویرایش / تحویل / تعمیر / تاریخچه کامل",
        "teacher": "—", "mentor": "درخواست تجهیزات (فقط مشاهده وضعیت درخواست خودش)",
    },
    {
        "module": "فرم‌های ارزیابی", "admin": "مشاهده / ایجاد / ویرایش / حذف", "teacher": "—", "mentor": "—",
    },
    {
        "module": "اعلان‌ها", "admin": "مشاهده / ارسال به همه یا هر نقش / حذف",
        "teacher": "مشاهده و حذف (فقط اعلان‌های خودش)", "mentor": "مشاهده و حذف (فقط اعلان‌های خودش)",
    },
    {
        "module": "لاگ فعالیت‌ها، تاریخچه تغییرات، خطاهای سیستم",
        "admin": "مشاهده / خروجی Excel", "teacher": "—", "mentor": "—",
    },
    {
        "module": "تنظیمات آموزشگاه، کاربران، پشتیبان‌گیری", "admin": "مدیریت کامل", "teacher": "—", "mentor": "—",
    },
]


@admin_required
def permission_matrix(request):
    return render(request, "accounts/permission_matrix.html", {"matrix": PERMISSION_MATRIX})


def login_view(request):
    if request.user.is_authenticated:
        if request.user.is_admin():
            return redirect("dashboard:index")
        elif request.user.is_mentor():
            return redirect("mentor_panel:index")
        elif request.user.is_teacher():
            return redirect("teacher_panel:index")
        return redirect("dashboard:coming_soon")

    form = StyledAuthenticationForm(request, data=request.POST or None)
    if request.method == "POST":
        username = request.POST.get("username", "")
        try:
            candidate = User.objects.get(username=username)
        except User.DoesNotExist:
            candidate = None

        if candidate and candidate.is_locked:
            messages.error(request, "این حساب به دلیل تلاش‌های ناموفق مکرر قفل شده است. با مدیر سیستم تماس بگیرید.")
            log_action(request, user=candidate, action="login", section="Auth",
                       description="ورود مسدود شده (حساب قفل)", status="failed")
        elif form.is_valid():
            user = form.get_user()
            user.failed_login_attempts = 0
            user.save(update_fields=["failed_login_attempts"])
            auth_login(request, user)
            log_action(request, user=user, action="login", section="Auth", status="success")
            if user.is_admin():
                return redirect("dashboard:index")
            elif user.is_mentor():
                return redirect("mentor_panel:index")
            elif user.is_teacher():
                return redirect("teacher_panel:index")
            else:
                return redirect("dashboard:coming_soon")
        else:
            if candidate:
                candidate.failed_login_attempts += 1
                if candidate.failed_login_attempts >= SchoolSettings.load().max_login_attempts:
                    candidate.is_locked = True
                candidate.save(update_fields=["failed_login_attempts", "is_locked"])
            log_action(request, user=candidate, action="login", section="Auth",
                       description="نام کاربری یا رمز عبور اشتباه", status="failed")

    return render(request, "accounts/login.html", {"form": form})


@login_required
def logout_view(request):
    log_action(request, action="logout", section="Auth")
    auth_logout(request)
    return redirect("accounts:login")


# ---------------------------------------------------------------------------
# مدیریت اساتید
# ---------------------------------------------------------------------------

@admin_required
def teacher_list(request):
    q = request.GET.get("q", "").strip()
    teachers = TeacherProfile.objects.select_related("user").all()
    if q:
        teachers = teachers.filter(
            Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q) |
            Q(user__phone__icontains=q) | Q(specialty__icontains=q)
        )
    return render(request, "accounts/teacher_list.html", {"teachers": teachers, "q": q})


@admin_required
def teacher_form_view(request, pk=None):
    instance = get_object_or_404(TeacherProfile, pk=pk) if pk else None
    if request.method == "POST":
        form = TeacherForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            try:
                with transaction.atomic():
                    if instance is None:
                        user = User.objects.create_user(
                            username=form.cleaned_data["username"],
                            password=form.cleaned_data["password"] or User.objects.make_random_password(),
                            first_name=form.cleaned_data["first_name"],
                            last_name=form.cleaned_data["last_name"],
                            phone=form.cleaned_data["phone"],
                            role=User.Role.TEACHER,
                        )
                        profile = form.save(commit=False)
                        profile.user = user
                        profile.save()
                        log_action(request, action="create", section="Teacher Management", obj=profile)
                        messages.success(request, "استاد جدید با موفقیت ثبت شد.")
                    else:
                        profile = form.save()
                        user = profile.user
                        user.first_name = form.cleaned_data["first_name"]
                        user.last_name = form.cleaned_data["last_name"]
                        user.phone = form.cleaned_data["phone"]
                        user.username = form.cleaned_data["username"]
                        if form.cleaned_data["password"]:
                            user.set_password(form.cleaned_data["password"])
                        user.save()
                        log_action(request, action="update", section="Teacher Management", obj=profile)
                        messages.success(request, "اطلاعات استاد به‌روزرسانی شد.")
                return redirect("accounts:teacher_list")
            except IntegrityError:
                # ضربه‌گیر آخر در برابر ثبت هم‌زمان دو نام کاربری یکسان از دو تب/کاربر
                # مختلف در یک لحظه — چون اعتبارسنجی فرم (clean_username) بین دو
                # درخواستِ هم‌زمان نمی‌تواند این حالت را تشخیص دهد، اینجا به‌جای صفحه‌ی
                # خطای ۵۰۰، همان خطای آشنای فرم را نشان می‌دهیم.
                form.add_error("username", "این نام کاربری هم‌زمان توسط شخص دیگری ثبت شد؛ لطفاً نام دیگری انتخاب کنید.")
    else:
        form = TeacherForm(instance=instance)
    return render(request, "accounts/teacher_form.html", {"form": form, "instance": instance})


@admin_required
def teacher_toggle_active(request, pk):
    profile = get_object_or_404(TeacherProfile, pk=pk)
    profile.is_active = not profile.is_active
    profile.save(update_fields=["is_active"])
    profile.user.is_active = profile.is_active
    profile.user.save(update_fields=["is_active"])
    log_action(request, action="status_change", section="Teacher Management", obj=profile,
               description=f"وضعیت به {'فعال' if profile.is_active else 'غیرفعال'} تغییر کرد")
    messages.success(request, "وضعیت استاد به‌روزرسانی شد.")
    return redirect("accounts:teacher_list")


# ---------------------------------------------------------------------------
# مدیریت منتورها
# ---------------------------------------------------------------------------

@admin_required
def mentor_list(request):
    q = request.GET.get("q", "").strip()
    mentors = MentorProfile.objects.select_related("user").all()
    if q:
        mentors = mentors.filter(
            Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q) |
            Q(user__phone__icontains=q) | Q(specialty__icontains=q)
        )
    return render(request, "accounts/mentor_list.html", {"mentors": mentors, "q": q})


@admin_required
def mentor_form_view(request, pk=None):
    instance = get_object_or_404(MentorProfile, pk=pk) if pk else None
    if request.method == "POST":
        form = MentorForm(request.POST, request.FILES, instance=instance)
        if form.is_valid():
            try:
                with transaction.atomic():
                    if instance is None:
                        user = User.objects.create_user(
                            username=form.cleaned_data["username"],
                            password=form.cleaned_data["password"] or User.objects.make_random_password(),
                            first_name=form.cleaned_data["first_name"],
                            last_name=form.cleaned_data["last_name"],
                            phone=form.cleaned_data["phone"],
                            role=User.Role.MENTOR,
                        )
                        profile = form.save(commit=False)
                        profile.user = user
                        profile.save()
                        log_action(request, action="create", section="Mentor Management", obj=profile)
                        messages.success(request, "منتور جدید با موفقیت ثبت شد.")
                    else:
                        profile = form.save()
                        user = profile.user
                        user.first_name = form.cleaned_data["first_name"]
                        user.last_name = form.cleaned_data["last_name"]
                        user.phone = form.cleaned_data["phone"]
                        user.username = form.cleaned_data["username"]
                        if form.cleaned_data["password"]:
                            user.set_password(form.cleaned_data["password"])
                        user.save()
                        log_action(request, action="update", section="Mentor Management", obj=profile)
                        messages.success(request, "اطلاعات منتور به‌روزرسانی شد.")
                return redirect("accounts:mentor_list")
            except IntegrityError:
                form.add_error("username", "این نام کاربری هم‌زمان توسط شخص دیگری ثبت شد؛ لطفاً نام دیگری انتخاب کنید.")
    else:
        form = MentorForm(instance=instance)
    return render(request, "accounts/mentor_form.html", {"form": form, "instance": instance})


@admin_required
def mentor_toggle_active(request, pk):
    profile = get_object_or_404(MentorProfile, pk=pk)
    profile.is_active = not profile.is_active
    profile.save(update_fields=["is_active"])
    profile.user.is_active = profile.is_active
    profile.user.save(update_fields=["is_active"])
    log_action(request, action="status_change", section="Mentor Management", obj=profile,
               description=f"وضعیت به {'فعال' if profile.is_active else 'غیرفعال'} تغییر کرد")
    messages.success(request, "وضعیت منتور به‌روزرسانی شد.")
    return redirect("accounts:mentor_list")


# ---------------------------------------------------------------------------
# رمز عبور و امنیت
# ---------------------------------------------------------------------------

@login_required
def password_change_view(request):
    if request.method == "POST":
        form = StyledPasswordChangeForm(user=request.user, data=request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            log_action(request, action="update", section="Auth", description="تغییر رمز عبور توسط کاربر")
            messages.success(request, "رمز عبور با موفقیت تغییر کرد.")
            return redirect("accounts:password_change")
    else:
        form = StyledPasswordChangeForm(user=request.user)
    return render(request, "accounts/password_change.html", {"form": form})


# ---------------------------------------------------------------------------
# مدیریت کاربران و نقش‌ها
# ---------------------------------------------------------------------------

@admin_required
def user_list(request):
    role = request.GET.get("role", "")
    users = User.objects.select_related("teacher_profile", "mentor_profile").order_by("role", "username")
    if role:
        users = users.filter(role=role)
    return render(request, "accounts/user_list.html", {
        "users": users, "role": role, "role_choices": User.Role.choices,
    })


@admin_required
def user_unlock(request, pk):
    user = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        user.is_locked = False
        user.failed_login_attempts = 0
        user.save(update_fields=["is_locked", "failed_login_attempts"])
        log_action(request, action="status_change", section="User Management", obj=user,
                   description="باز کردن قفل حساب کاربری")
        messages.success(request, f"قفل حساب «{user.username}» باز شد.")
    return redirect("accounts:user_list")
