from django.db.models import Q
from django.shortcuts import render

from accounts.decorators import admin_required
from accounts.models import TeacherProfile, MentorProfile
from classes.models import SchoolClass
from core.models import DraftStatus
from courses.models import Course
from students.models import Student

RESULTS_PER_CATEGORY = 8


@admin_required
def global_search(request):
    q = request.GET.get("q", "").strip()

    results = {"students": [], "classes": [], "courses": [], "teachers": [], "mentors": []}
    counts = {"students": 0, "classes": 0, "courses": 0, "teachers": 0, "mentors": 0}

    if q:
        students_qs = Student.objects.filter(status=DraftStatus.APPROVED).filter(
            Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(phone__icontains=q) | Q(parent_phone__icontains=q)
        )
        counts["students"] = students_qs.count()
        results["students"] = students_qs.order_by("first_name")[:RESULTS_PER_CATEGORY]

        classes_qs = SchoolClass.objects.select_related("course", "teacher__user", "mentor__user").filter(
            status=DraftStatus.APPROVED
        ).filter(Q(name__icontains=q) | Q(course__title__icontains=q))
        counts["classes"] = classes_qs.count()
        results["classes"] = classes_qs.order_by("name")[:RESULTS_PER_CATEGORY]

        courses_qs = Course.objects.filter(Q(title__icontains=q) | Q(category__icontains=q))
        counts["courses"] = courses_qs.count()
        results["courses"] = courses_qs.order_by("title")[:RESULTS_PER_CATEGORY]

        teachers_qs = TeacherProfile.objects.select_related("user").filter(
            Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q) |
            Q(user__phone__icontains=q) | Q(specialty__icontains=q)
        )
        counts["teachers"] = teachers_qs.count()
        results["teachers"] = teachers_qs.order_by("user__first_name")[:RESULTS_PER_CATEGORY]

        mentors_qs = MentorProfile.objects.select_related("user").filter(
            Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q) |
            Q(user__phone__icontains=q) | Q(specialty__icontains=q)
        )
        counts["mentors"] = mentors_qs.count()
        results["mentors"] = mentors_qs.order_by("user__first_name")[:RESULTS_PER_CATEGORY]

    total = sum(counts.values())

    return render(request, "core/search_results.html", {
        "q": q, "results": results, "counts": counts, "total": total,
        "per_category": RESULTS_PER_CATEGORY,
    })
