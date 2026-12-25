"""
نمای عمومی کارنامه — بدون نیاز به ورود، از طریق لینک اختصاصی هر دانش‌آموز
(ReportCard.public_token). این لینک برای خانواده‌ها پیامک می‌شود تا کارنامه
را در موبایل مشاهده کنند؛ به همین دلیل قالب آن کاملاً مستقل و ریسپانسیو است
(templates/evaluations/report_card_public.html) و از base.html (پنل ادمین)
ارث‌بری نمی‌کند.
"""
from django.http import HttpResponse
from django.shortcuts import render, get_object_or_404

from core.models import SchoolSettings
from .models import ReportCard, TeacherComment
from .services import (
    calculate_final_grade, attendance_summary_for, mentor_scale_breakdown, exam_grades_for_report_card,
)


def _load_context(token):
    report_card = get_object_or_404(ReportCard, public_token=token)
    student = report_card.student
    school_class = report_card.school_class
    result = calculate_final_grade(student, school_class)
    comment = TeacherComment.objects.filter(student=student, school_class=school_class).select_related("teacher__user").first()
    return {
        "report_card": report_card, "student": student, "school_class": school_class, "result": result,
        "attendance": attendance_summary_for(student, school_class),
        "mentor_scale": mentor_scale_breakdown(student, school_class),
        "exam_data": exam_grades_for_report_card(student, school_class),
        "comment": comment,
        "settings_obj": SchoolSettings.load(),
    }


def report_card_public(request, token):
    context = _load_context(token)
    return render(request, "evaluations/report_card_public.html", context)


def report_card_public_pdf(request, token):
    from .pdf import build_report_card_pdf

    context = _load_context(token)
    pdf_bytes = build_report_card_pdf(context["student"], context["school_class"], context["report_card"], context["result"])
    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'inline; filename="karnameh-{context["student"].pk}.pdf"'
    return response
