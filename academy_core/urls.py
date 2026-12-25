from django.contrib import admin
from django.urls import path, re_path, include
from django.conf import settings
from django.views.static import serve

from core.views import service_worker

urlpatterns = [
    path('admin/', admin.site.urls),
    path('sw.js', service_worker, name='service_worker'),
    path('', include('dashboard.urls')),
    path('accounts/', include('accounts.urls')),
    path('students/', include('students.urls')),
    path('courses/', include('courses.urls')),
    path('classes/', include('classes.urls')),
    path('scheduling/', include('classes.urls_scheduling')),
    path('drafts/', include('core.urls_drafts')),
    path('evaluation-forms/', include('evaluations.urls')),
    path('logs/', include('core.urls_audit')),
    path('search/', include('core.urls_search')),
    path('settings/', include('core.urls_settings')),
    path('announcements/', include('core.urls_announcements')),
    path('karnameh/', include('evaluations.urls_public')),
    path('notifications/', include('core.urls_notifications')),
    path('backup/', include('core.urls_backup')),
    path('mentor/', include('mentor_panel.urls')),
    path('teacher/', include('teacher_panel.urls')),
    path('equipment/', include('equipment.urls')),
]

# نکته: چون این هاست cPanel امکان نگاشت جدا برای /media/ نداره، فایل‌های آپلودی
# (عکس دانش‌آموز، رزومه، لوگو و...) رو خود جنگو سرو می‌کنه، حتی وقتی DEBUG=False.
# از django.views.static.serve مستقیم استفاده می‌کنیم چون تابع کمکی static()
# در جنگو وقتی DEBUG=False باشه، بی‌صدا هیچ الگویی اضافه نمی‌کنه.
urlpatterns += [
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
]
