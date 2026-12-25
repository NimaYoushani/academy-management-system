from django.contrib import messages
from django.db.models import Q, ProtectedError
from django.shortcuts import render, redirect, get_object_or_404

from accounts.decorators import admin_required
from core.middleware import log_action, snapshot_fields, diff_fields
from .forms import CourseForm
from .models import Course

COURSE_TRACKED_FIELDS = [
    "title", "category", "level", "sessions_count", "duration_weeks", "status",
    "exam_weight", "teacher_weight", "mentor_weight", "attendance_weight",
]


@admin_required
def course_list(request):
    q = request.GET.get("q", "").strip()
    status = request.GET.get("status", "")
    courses = Course.objects.all()
    if q:
        courses = courses.filter(Q(title__icontains=q) | Q(category__icontains=q))
    if status:
        courses = courses.filter(status=status)
    return render(request, "courses/list.html", {"courses": courses, "q": q, "status": status})


@admin_required
def course_form_view(request, pk=None):
    instance = get_object_or_404(Course, pk=pk) if pk else None
    if request.method == "POST":
        before = snapshot_fields(instance, COURSE_TRACKED_FIELDS) if instance else None
        form = CourseForm(request.POST, instance=instance)
        if form.is_valid():
            course = form.save()
            if before is not None:
                diff_fields(request, obj=course, before=before, field_names=COURSE_TRACKED_FIELDS,
                            section="Course Management")
            else:
                log_action(request, action="create", section="Course Management", obj=course)
            messages.success(request, "دوره با موفقیت ذخیره شد.")
            return redirect("courses:list")
    else:
        form = CourseForm(instance=instance)
    return render(request, "courses/form.html", {"form": form, "instance": instance})


@admin_required
def course_toggle_status(request, pk):
    course = get_object_or_404(Course, pk=pk)
    course.status = Course.Status.INACTIVE if course.status == Course.Status.ACTIVE else Course.Status.ACTIVE
    course.save(update_fields=["status"])
    log_action(request, action="status_change", section="Course Management", obj=course)
    messages.success(request, "وضعیت دوره به‌روزرسانی شد.")
    return redirect("courses:list")


@admin_required
def course_delete(request, pk):
    """حذف دوره — اگر کلاسی (حتی لغوشده/پایان‌یافته) به این دوره وصل باشد، جنگو به‌خاطر PROTECT جلوی حذف را می‌گیرد."""
    course = get_object_or_404(Course, pk=pk)
    if request.method == "POST":
        title = course.title
        class_count = course.classes.count()
        if class_count:
            messages.error(
                request,
                f"این دوره {class_count} کلاس دارد و قابل حذف نیست. ابتدا کلاس‌های آن را حذف کنید یا به دوره‌ی دیگری منتقل کنید.",
            )
            return redirect("courses:list")
        try:
            log_action(request, action="delete", section="Course Management", description=f"حذف دوره «{title}»")
            course.delete()
        except ProtectedError:
            messages.error(request, f"دوره «{title}» به کلاس‌هایی وصل است و قابل حذف نیست.")
            return redirect("courses:list")
        messages.success(request, f"دوره «{title}» حذف شد.")
        return redirect("courses:list")
    return redirect("courses:list")
