from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404

from accounts.decorators import admin_required
from .middleware import log_action
from .models import DraftStatus


@admin_required
def draft_inbox(request):
    from students.models import Student, StudentTimelineEvent
    from classes.models import SchoolClass

    pending_students = Student.objects.filter(status=DraftStatus.DRAFT).order_by("-created_at")
    pending_classes = SchoolClass.objects.select_related("course").filter(status=DraftStatus.DRAFT).order_by("-created_at")

    return render(request, "core/draft_inbox.html", {
        "pending_students": pending_students,
        "pending_classes": pending_classes,
    })


@admin_required
def draft_review_student(request, pk, decision):
    from students.models import Student, StudentTimelineEvent

    student = get_object_or_404(Student, pk=pk)
    if decision == "approve":
        student.approve(request.user)
        StudentTimelineEvent.objects.create(student=student, title="ثبت دانش‌آموز تایید شد")
        log_action(request, action="update", section="Draft Management", obj=student, description="تایید دانش‌آموز")
        messages.success(request, "دانش‌آموز تایید و وارد سیستم اصلی شد.")
    elif decision == "reject":
        reason = request.POST.get("reason", "")
        student.reject(request.user, reason)
        log_action(request, action="update", section="Draft Management", obj=student, description="رد دانش‌آموز")
        messages.warning(request, "درخواست ثبت دانش‌آموز رد شد.")
    return redirect("core:draft_inbox")


@admin_required
def draft_review_class(request, pk, decision):
    from classes.models import SchoolClass
    from classes.services import generate_class_sessions
    from .models import Notification

    school_class = get_object_or_404(SchoolClass, pk=pk)
    if decision == "approve":
        school_class.approve(request.user)
        for enrollment in school_class.enrollments.filter(status=DraftStatus.DRAFT):
            enrollment.approve(request.user)
        if school_class.mentor:
            Notification.objects.create(
                recipient=school_class.mentor.user,
                title="کلاس جدید به شما اختصاص داده شد",
                message=f"کلاس «{school_class.name}» به شما اختصاص داده شد.",
                level="info",
            )
        if school_class.teacher:
            Notification.objects.create(
                recipient=school_class.teacher.user,
                title="کلاس جدید به شما اختصاص داده شد",
                message=f"کلاس «{school_class.name}» به شما اختصاص داده شد.",
                level="info",
            )
        # ---- ساخت خودکار کل تقویم جلسات این کلاس ----
        # طبق روزهای هفتگی و ساعت کلاس، تا رسیدن به تعداد جلسات دوره؛ نه استاد و نه
        # منتور دیگر لازم نیست جلسه‌ای دستی بسازند — فقط جزئیات هر جلسه (موضوع،
        # تکلیف و ...) را که خودِ سیستم از قبل ساخته، تکمیل می‌کنند.
        sessions_created = generate_class_sessions(school_class, target_count=school_class.total_sessions_target())
        log_action(request, action="update", section="Draft Management", obj=school_class, description="تایید کلاس")
        if sessions_created:
            messages.success(
                request,
                f"کلاس تایید و وارد سیستم اصلی شد. {sessions_created} جلسه به‌صورت خودکار طبق برنامه‌ی هفتگی کلاس ساخته شد.",
            )
        else:
            messages.success(request, "کلاس تایید و وارد سیستم اصلی شد.")
    elif decision == "reject":
        reason = request.POST.get("reason", "")
        school_class.reject(request.user, reason)
        for enrollment in school_class.enrollments.filter(status=DraftStatus.DRAFT):
            enrollment.reject(request.user, reason)
        log_action(request, action="update", section="Draft Management", obj=school_class, description="رد کلاس")
        messages.warning(request, "درخواست ایجاد کلاس رد شد.")
    return redirect("core:draft_inbox")


@admin_required
def draft_approve_all(request, kind):
    from students.models import Student, StudentTimelineEvent
    from classes.models import SchoolClass
    from .models import Notification

    if request.method != "POST":
        return redirect("core:draft_inbox")

    if kind == "students":
        pending = Student.objects.filter(status=DraftStatus.DRAFT)
        count = 0
        for student in pending:
            student.approve(request.user)
            StudentTimelineEvent.objects.create(student=student, title="ثبت دانش‌آموز تایید شد")
            count += 1
        if count:
            log_action(request, action="update", section="Draft Management",
                       description=f"تایید گروهی {count} دانش‌آموز")
            messages.success(request, f"{count} دانش‌آموز تایید و وارد سیستم اصلی شدند.")
        else:
            messages.info(request, "هیچ دانش‌آموزی در انتظار تایید نبود.")

    elif kind == "classes":
        pending = SchoolClass.objects.filter(status=DraftStatus.DRAFT)
        count = 0
        for school_class in pending:
            school_class.approve(request.user)
            for enrollment in school_class.enrollments.filter(status=DraftStatus.DRAFT):
                enrollment.approve(request.user)
            if school_class.mentor:
                Notification.objects.create(
                    recipient=school_class.mentor.user,
                    title="کلاس جدید به شما اختصاص داده شد",
                    message=f"کلاس «{school_class.name}» به شما اختصاص داده شد.",
                    level="info",
                )
            if school_class.teacher:
                Notification.objects.create(
                    recipient=school_class.teacher.user,
                    title="کلاس جدید به شما اختصاص داده شد",
                    message=f"کلاس «{school_class.name}» به شما اختصاص داده شد.",
                    level="info",
                )
            count += 1
        if count:
            log_action(request, action="update", section="Draft Management",
                       description=f"تایید گروهی {count} کلاس")
            messages.success(request, f"{count} کلاس تایید و وارد سیستم اصلی شدند.")
        else:
            messages.info(request, "هیچ کلاسی در انتظار تایید نبود.")

    else:
        messages.error(request, "نوع نامعتبر است.")

    return redirect("core:draft_inbox")
