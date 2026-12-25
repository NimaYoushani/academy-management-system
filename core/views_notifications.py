from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required
from .middleware import log_action
from .models import Notification, PushSubscription

User = get_user_model()


@login_required
def notification_list(request):
    qs = request.user.notifications.all()
    status = request.GET.get("status", "")
    level = request.GET.get("level", "")
    if status == "unread":
        qs = qs.filter(is_read=False)
    elif status == "read":
        qs = qs.filter(is_read=True)
    if level:
        qs = qs.filter(level=level)

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    if request.user.is_admin():
        base_template = "base.html"
    elif request.user.is_mentor():
        base_template = "mentor_panel/base_mentor.html"
    else:
        base_template = "teacher_panel/base_teacher.html"

    return render(request, "core/notification_list.html", {
        "page_obj": page_obj, "status": status, "level": level,
        "level_choices": Notification.LEVEL_CHOICES,
        "unread_count": request.user.notifications.filter(is_read=False).count(),
        "base_template": base_template,
    })


@login_required
def notification_open(request, pk):
    """یک اعلان را خوانده‌شده علامت می‌زند و در صورت وجود لینک، به آن هدایت می‌کند."""
    notif = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if not notif.is_read:
        notif.is_read = True
        notif.save(update_fields=["is_read"])
    if notif.link:
        return redirect(notif.link)
    return redirect("notifications:list")


@login_required
def notification_mark_all_read(request):
    if request.method == "POST":
        request.user.notifications.filter(is_read=False).update(is_read=True)
        messages.success(request, "همه‌ی اعلان‌ها خوانده‌شده علامت خوردند.")
    return redirect("notifications:list")


@login_required
def notification_delete(request, pk):
    notif = get_object_or_404(Notification, pk=pk, recipient=request.user)
    if request.method == "POST":
        notif.delete()
        messages.success(request, "اعلان حذف شد.")
    return redirect("notifications:list")


@admin_required
def notification_compose(request):
    if request.method == "POST":
        target = request.POST.get("target", "")
        title = request.POST.get("title", "").strip()
        message = request.POST.get("message", "").strip()
        level = request.POST.get("level", "info")

        if not title:
            messages.error(request, "عنوان اعلان الزامی است.")
            return redirect("notifications:compose")

        if target == "all":
            recipients = User.objects.filter(is_active=True)
        elif target in ("admin", "teacher", "mentor"):
            recipients = User.objects.filter(role=target, is_active=True)
        elif target.isdigit():
            recipients = User.objects.filter(pk=target, is_active=True)
        else:
            messages.error(request, "گیرنده‌ی معتبری انتخاب نشده است.")
            return redirect("notifications:compose")

        count = 0
        for user in recipients:
            Notification.objects.create(recipient=user, title=title, message=message, level=level)
            count += 1

        log_action(request, action="create", section="Notification Center",
                   description=f"ارسال اعلان «{title}» به {count} کاربر")
        messages.success(request, f"اعلان به {count} کاربر ارسال شد.")
        return redirect("notifications:list")

    return render(request, "core/notification_compose.html", {
        "users": User.objects.filter(is_active=True).order_by("role", "username"),
        "level_choices": Notification.LEVEL_CHOICES,
    })


@login_required
def push_vapid_key(request):
    """کلید عمومی VAPID برای استفاده در navigator.pushManager.subscribe در جاوااسکریپت."""
    from django.conf import settings
    return JsonResponse({"publicKey": settings.VAPID_PUBLIC_KEY})


@login_required
@require_POST
def push_subscribe(request):
    """اطلاعات اشتراک push مرورگر را ذخیره می‌کند (فراخوانی‌شده از JS بعد از subscribe)."""
    import json
    try:
        data = json.loads(request.body)
        endpoint = data["endpoint"]
        keys = data["keys"]
        p256dh = keys["p256dh"]
        auth = keys["auth"]
    except (KeyError, ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "invalid payload"}, status=400)

    PushSubscription.objects.update_or_create(
        endpoint=endpoint,
        defaults={
            "user": request.user, "p256dh": p256dh, "auth": auth,
            "user_agent": request.META.get("HTTP_USER_AGENT", "")[:255],
        },
    )
    return JsonResponse({"ok": True})


@login_required
@require_POST
def push_unsubscribe(request):
    """یک اشتراک push را حذف می‌کند (وقتی کاربر اعلان‌ها را در این مرورگر غیرفعال می‌کند)."""
    import json
    try:
        data = json.loads(request.body)
        endpoint = data["endpoint"]
    except (KeyError, ValueError, TypeError):
        return JsonResponse({"ok": False, "error": "invalid payload"}, status=400)

    PushSubscription.objects.filter(endpoint=endpoint, user=request.user).delete()
    return JsonResponse({"ok": True})
