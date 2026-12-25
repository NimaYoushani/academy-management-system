from functools import wraps
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def admin_required(view_func):
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_admin():
            raise PermissionDenied("این بخش مخصوص مدیر سیستم است.")
        return view_func(request, *args, **kwargs)
    return wrapper


def mentor_required(view_func):
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_mentor():
            raise PermissionDenied("این بخش مخصوص منتور است.")
        if not hasattr(request.user, "mentor_profile"):
            raise PermissionDenied("پروفایل منتور برای این کاربر یافت نشد.")
        return view_func(request, *args, **kwargs)
    return wrapper


def teacher_required(view_func):
    @wraps(view_func)
    @login_required
    def wrapper(request, *args, **kwargs):
        if not request.user.is_teacher():
            raise PermissionDenied("این بخش مخصوص استاد است.")
        if not hasattr(request.user, "teacher_profile"):
            raise PermissionDenied("پروفایل استاد برای این کاربر یافت نشد.")
        return view_func(request, *args, **kwargs)
    return wrapper
