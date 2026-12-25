from .models import SchoolSettings, DraftStatus


def school_settings(request):
    return {"school_settings": SchoolSettings.load()}


def notifications(request):
    if request.user.is_authenticated:
        qs = request.user.notifications.all()[:8]
        unread = request.user.notifications.filter(is_read=False).count()
        return {"nav_notifications": qs, "nav_unread_count": unread}
    return {"nav_notifications": [], "nav_unread_count": 0}


def draft_counts(request):
    if request.user.is_authenticated and request.user.is_admin():
        from students.models import Student
        from classes.models import SchoolClass
        count = (
            Student.objects.filter(status=DraftStatus.DRAFT).count()
            + SchoolClass.objects.filter(status=DraftStatus.DRAFT).count()
        )
        return {"draft_pending_count": count}
    return {"draft_pending_count": 0}
