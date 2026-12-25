import csv
import datetime
import json

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404

from accounts.decorators import admin_required
from core.middleware import log_action, snapshot_fields, diff_fields
from core.models import DraftStatus
from core.jalali import jalali_str
from classes.models import SchoolClass, Enrollment
from courses.models import Course
from .forms import StudentForm
from .models import Student, StudentTimelineEvent

STUDENT_TRACKED_FIELDS = [
    "first_name", "last_name", "phone", "parent_phone", "father_name", "father_phone",
    "mother_phone", "birth_date", "gender",
    "address", "current_level", "programming_background", "learning_goal", "is_active",
]


@admin_required
def student_list(request):
    q = request.GET.get("q", "").strip()
    level = request.GET.get("level", "")
    status = request.GET.get("status", "active")
    sort = request.GET.get("sort", "-created_at")

    students = Student.objects.filter(status=DraftStatus.APPROVED)
    if status == "active":
        students = students.filter(is_active=True)
    elif status == "inactive":
        students = students.filter(is_active=False)

    if q:
        students = students.filter(
            Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(phone__icontains=q)
        )
    if level:
        students = students.filter(current_level=level)

    allowed_sorts = {"-created_at", "created_at", "first_name", "-first_name"}
    if sort in allowed_sorts:
        students = students.order_by(sort)

    paginator = Paginator(students, 15)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(request, "students/list.html", {
        "page_obj": page_obj, "q": q, "level": level, "status": status, "sort": sort,
        "levels": Student.Level.choices,
    })


@admin_required
def student_create(request):
    if request.method == "POST":
        form = StudentForm(request.POST, request.FILES)
        if form.is_valid():
            student = form.save(commit=False)
            student.submitted_by = request.user
            student.save()
            StudentTimelineEvent.objects.create(student=student, title="ثبت اولیه دانش‌آموز (پیش‌نویس)")
            log_action(request, action="create", section="Student Management", obj=student,
                       description="ثبت دانش‌آموز جدید (در انتظار تایید)")
            messages.success(request, "دانش‌آموز ثبت شد و در انتظار تایید مدیر قرار گرفت.")
            return redirect("students:list")
    else:
        form = StudentForm()
    return render(request, "students/form.html", {"form": form, "instance": None})


@admin_required
def student_edit(request, pk):
    student = get_object_or_404(Student, pk=pk)
    if request.method == "POST":
        before = snapshot_fields(student, STUDENT_TRACKED_FIELDS)
        form = StudentForm(request.POST, request.FILES, instance=student)
        if form.is_valid():
            form.save()
            diff_fields(request, obj=student, before=before, field_names=STUDENT_TRACKED_FIELDS,
                        section="Student Management")
            messages.success(request, "اطلاعات دانش‌آموز به‌روزرسانی شد.")
            return redirect("students:detail", pk=student.pk)
    else:
        form = StudentForm(instance=student)
    return render(request, "students/form.html", {"form": form, "instance": student})


@admin_required
def student_detail(request, pk):
    from core.models import SchoolSettings
    from evaluations.services import student_alert_status, ALERT_LABELS, score_series, build_sparkline, student_skill_breakdown
    from evaluations.models import MentorReport, TeacherReport, MentorReportAnswer, TeacherReportAnswer
    from attendance.services import student_attendance_summaries

    student = get_object_or_404(Student, pk=pk)
    settings_obj = SchoolSettings.load()
    alert_status = student_alert_status(student, settings_obj)

    return render(request, "students/detail.html", {
        "student": student,
        "timeline": student.timeline.all()[:20],
        "current_class": student.current_class(),
        "grades": student.grades.select_related("exam").all()[:10] if hasattr(student, "grades") else [],
        "teacher_reports": student.teacher_reports.all()[:10] if hasattr(student, "teacher_reports") else [],
        "mentor_reports": student.mentor_reports.all()[:10] if hasattr(student, "mentor_reports") else [],
        "issues": student.issues.all()[:10],
        "alert_status": alert_status,
        "alert_label": ALERT_LABELS[alert_status],
        "mentor_chart": build_sparkline([(jalali_str(d, "%m/%d"), v) for d, v in score_series(student, MentorReport)]),
        "teacher_chart": build_sparkline([(jalali_str(d, "%m/%d"), v) for d, v in score_series(student, TeacherReport)]),
        "mentor_skills": student_skill_breakdown(student, MentorReportAnswer),
        "teacher_skills": student_skill_breakdown(student, TeacherReportAnswer),
        "attendance_summaries": student_attendance_summaries(student),
    })


@admin_required
def student_toggle_active(request, pk):
    student = get_object_or_404(Student, pk=pk)
    student.is_active = not student.is_active
    student.save(update_fields=["is_active"])
    StudentTimelineEvent.objects.create(
        student=student,
        title="غیرفعال شد" if not student.is_active else "دوباره فعال شد",
    )
    log_action(request, action="status_change", section="Student Management", obj=student,
               description=f"وضعیت به {'فعال' if student.is_active else 'غیرفعال'} تغییر کرد")
    messages.success(request, "وضعیت دانش‌آموز به‌روزرسانی شد.")
    return redirect("students:list")


@admin_required
def student_delete(request, pk):
    student = get_object_or_404(Student, pk=pk)
    if request.method == "POST":
        name = student.full_name
        log_action(request, action="delete", section="Student Management",
                   description=f"حذف دانش‌آموز «{name}» و تمام سوابق وابسته")
        student.delete()
        messages.success(request, f"دانش‌آموز «{name}» به همراه تمام سوابقش حذف شد.")
        return redirect("students:list")
    return redirect("students:detail", pk=pk)


@admin_required
def student_export_csv(request):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="students.csv"'
    response.write("\ufeff")  # BOM so Excel opens UTF-8 Persian text correctly
    writer = csv.writer(response)
    writer.writerow(["نام", "نام خانوادگی", "شماره تماس", "شماره والدین", "نام پدر", "شماره پدر", "شماره مادر", "سطح", "وضعیت", "تاریخ ثبت (شمسی)"])
    for s in Student.objects.filter(status=DraftStatus.APPROVED):
        writer.writerow([
            s.first_name, s.last_name, s.phone, s.parent_phone, s.father_name, s.father_phone, s.mother_phone,
            s.get_current_level_display(), "فعال" if s.is_active else "غیرفعال",
            jalali_str(s.created_at),
        ])
    log_action(request, action="export", section="Student Management", description="خروجی Excel/CSV دانش‌آموزان")
    return response


# ---------------------------------------------------------------------------
# Import / Export اکسل
# ---------------------------------------------------------------------------

IMPORT_HEADERS = ["نام", "نام خانوادگی", "شماره تماس", "شماره تماس والدین", "نام پدر", "شماره تماس پدر", "شماره تماس مادر", "تاریخ تولد (YYYY-MM-DD)", "جنسیت", "سطح فعلی", "آدرس"]
GENDER_MAP = {"پسر": "male", "دختر": "female", "male": "male", "female": "female"}
LEVEL_MAP = {"مقدماتی": "beginner", "متوسط": "intermediate", "پیشرفته": "advanced",
             "beginner": "beginner", "intermediate": "intermediate", "advanced": "advanced"}


@admin_required
def student_export_excel(request):
    import openpyxl
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "دانش‌آموزان"
    headers = ["نام", "نام خانوادگی", "شماره تماس", "شماره والدین", "نام پدر", "شماره پدر", "شماره مادر", "تاریخ تولد (شمسی)", "جنسیت", "سطح", "وضعیت", "تاریخ ثبت (شمسی)"]
    ws.append(headers)
    for s in Student.objects.filter(status=DraftStatus.APPROVED):
        ws.append([
            s.first_name, s.last_name, s.phone, s.parent_phone, s.father_name, s.father_phone, s.mother_phone,
            jalali_str(s.birth_date) if s.birth_date else "",
            s.get_gender_display(), s.get_current_level_display(),
            "فعال" if s.is_active else "غیرفعال", jalali_str(s.created_at),
        ])
    for i in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(i)].width = 18

    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = 'attachment; filename="students.xlsx"'
    wb.save(response)
    log_action(request, action="export", section="Student Management", description="خروجی Excel دانش‌آموزان")
    return response


@admin_required
def student_import_template(request):
    import openpyxl
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "قالب ورود دانش‌آموزان"
    ws.append(IMPORT_HEADERS)
    ws.append(["علی", "رضایی", "09120000000", "09121112233", "حسین رضایی", "09121234567", "09127654321", "2010-05-12", "پسر", "مقدماتی", "تهران"])
    for i in range(1, len(IMPORT_HEADERS) + 1):
        ws.column_dimensions[get_column_letter(i)].width = 22

    response = HttpResponse(content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = 'attachment; filename="student-import-template.xlsx"'
    wb.save(response)
    return response


IMPORT_FIELDS = ["first_name", "last_name", "phone", "parent_phone", "father_name", "father_phone", "mother_phone", "birth_date", "gender", "current_level", "address", "class_name"]
FIELD_LABELS = {
    "first_name": "نام",
    "last_name": "نام خانوادگی",
    "phone": "شماره تماس",
    "parent_phone": "شماره تماس والدین",
    "father_name": "نام پدر",
    "father_phone": "شماره تماس پدر",
    "mother_phone": "شماره تماس مادر",
    "birth_date": "تاریخ تولد",
    "gender": "جنسیت",
    "current_level": "سطح فعلی",
    "address": "آدرس",
    "class_name": "نام کلاس",
}
# کلیدواژه برای حدس خودکار نگاشت ستون‌ها بر اساس عنوان ستون در اکسل کاربر
_GUESS_KEYWORDS = [
    ("last_name", ["خانوادگی", "family", "last name", "last_name"]),
    ("father_name", ["نام پدر", "father name", "father_name"]),
    ("father_phone", ["تماس پدر", "شماره پدر", "father phone", "father_phone"]),
    ("mother_phone", ["تماس مادر", "شماره مادر", "mother phone", "mother_phone"]),
    ("parent_phone", ["والدین", "parent"]),
    ("phone", ["تماس", "موبایل", "تلفن", "phone", "mobile"]),
    ("birth_date", ["تولد", "birth"]),
    ("gender", ["جنسیت", "gender"]),
    ("current_level", ["سطح", "level"]),
    ("address", ["آدرس", "address"]),
    ("class_name", ["کلاس", "class", "پروژه", "project"]),
    ("first_name", ["نام"]),
]


def _cell_to_json_safe(value):
    if isinstance(value, datetime.datetime):
        return value.date().isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    return value


def _read_excel_raw(uploaded_file):
    """فایل اکسل دلخواه کاربر را می‌خواند: ردیف اول به‌عنوان عنوان ستون‌ها و بقیه به‌عنوان داده."""
    import openpyxl
    wb = openpyxl.load_workbook(uploaded_file, data_only=True)
    ws = wb.active
    all_rows = list(ws.iter_rows(min_row=1, values_only=True))
    if not all_rows:
        return [], []

    header_row = all_rows[0]
    headers = []
    for idx, h in enumerate(header_row):
        headers.append(str(h).strip() if h not in (None, "") else f"ستون {idx + 1}")

    data_rows = []
    for row in all_rows[1:]:
        if row is None or all(c in (None, "") for c in row):
            continue
        data_rows.append([_cell_to_json_safe(c) for c in row])
    return headers, data_rows


def _guess_mapping(headers):
    mapping = {f: None for f in IMPORT_FIELDS}
    used_cols = set()
    for field, keywords in _GUESS_KEYWORDS:
        for idx, h in enumerate(headers):
            if idx in used_cols:
                continue
            label = (h or "").strip().lower()
            if any(kw.lower() in label for kw in keywords):
                mapping[field] = idx
                used_cols.add(idx)
                break
    return mapping


def _cell_value(row, col_idx):
    if col_idx is None or col_idx >= len(row):
        return None
    return row[col_idx]


def _parse_mapped_rows(data_rows, mapping):
    """بر اساس نگاشت انتخابی کاربر، ردیف‌های اکسل را به رکورد دانش‌آموز تبدیل می‌کند."""
    valid, errors = [], []
    for i, row in enumerate(data_rows, start=2):
        if row is None or all(c in (None, "") for c in row):
            continue

        first_name = _cell_value(row, mapping.get("first_name"))
        last_name = _cell_value(row, mapping.get("last_name"))
        phone = _cell_value(row, mapping.get("phone"))
        parent_phone = _cell_value(row, mapping.get("parent_phone"))
        father_name = _cell_value(row, mapping.get("father_name"))
        father_phone = _cell_value(row, mapping.get("father_phone"))
        mother_phone = _cell_value(row, mapping.get("mother_phone"))
        birth_date = _cell_value(row, mapping.get("birth_date"))
        gender = _cell_value(row, mapping.get("gender"))
        level = _cell_value(row, mapping.get("current_level"))
        address = _cell_value(row, mapping.get("address"))
        class_name = _cell_value(row, mapping.get("class_name"))

        row_errors = []
        # دیگر هیچ فیلدی اجباری نیست؛ فقط مقادیر نامعتبر (نه خالی) خطا محسوب می‌شوند.

        parsed_birth_date = None
        if birth_date:
            try:
                parsed_birth_date = datetime.datetime.strptime(str(birth_date).strip()[:10], "%Y-%m-%d").date().isoformat()
            except ValueError:
                row_errors.append("تاریخ تولد نامعتبر است (فرمت درست: YYYY-MM-DD)")

        gender_code = ""
        if gender:
            gender_code = GENDER_MAP.get(str(gender).strip(), "")
            if not gender_code:
                row_errors.append(f"جنسیت «{gender}» شناخته‌شده نیست")

        level_code = ""
        if level:
            level_code = LEVEL_MAP.get(str(level).strip(), "")
            if not level_code:
                row_errors.append(f"سطح «{level}» شناخته‌شده نیست")

        record = {
            "row": i,
            "first_name": str(first_name).strip() if first_name else "",
            "last_name": str(last_name).strip() if last_name else "",
            "phone": str(phone).strip() if phone else "",
            "parent_phone": str(parent_phone).strip() if parent_phone else "",
            "father_name": str(father_name).strip() if father_name else "",
            "father_phone": str(father_phone).strip() if father_phone else "",
            "mother_phone": str(mother_phone).strip() if mother_phone else "",
            "birth_date": parsed_birth_date,
            "gender": gender_code,
            "current_level": level_code,
            "address": str(address).strip() if address else "",
            "class_name": str(class_name).strip() if class_name else "",
        }
        if row_errors:
            errors.append({"row": i, "errors": row_errors, "data": record})
        else:
            valid.append(record)
    return valid, errors


@admin_required
def student_import(request):
    # مرحله ۴ (نهایی): تایید نهایی و ثبت در دیتابیس
    if request.method == "POST" and "confirm_data" in request.POST:
        try:
            records = json.loads(request.POST["confirm_data"])
        except (json.JSONDecodeError, KeyError):
            messages.error(request, "داده‌ی ارسالی معتبر نیست. لطفاً دوباره تلاش کنید.")
            return redirect("students:import")

        try:
            class_course_map = json.loads(request.POST.get("class_course_map") or "{}")
        except json.JSONDecodeError:
            class_course_map = {}

        class_cache = {}  # نام کلاس (نرمال‌شده) -> نمونهٔ SchoolClass، برای جلوگیری از ساخت تکراری در همین دفعه ثبت

        def _get_or_create_class(name):
            """برمی‌گرداند: (نمونهٔ کلاس یا None, آیا تازه ساخته شد)"""
            key = name.strip().lower()
            if key in class_cache:
                return class_cache[key], False
            existing = SchoolClass.objects.filter(name__iexact=name.strip()).first()
            if existing:
                class_cache[key] = existing
                return existing, False
            course_id = class_course_map.get(name.strip()) or class_course_map.get(key)
            course = Course.objects.filter(pk=course_id).first() if course_id else None
            if course is None:
                class_cache[key] = None
                return None, False
            new_class = SchoolClass.objects.create(
                name=name.strip(), course=course, submitted_by=request.user,
            )
            class_cache[key] = new_class
            return new_class, True

        created = 0
        classes_created = 0
        enrolled = 0
        skipped_class_names = set()
        for rec in records:
            student = Student.objects.create(
                first_name=rec["first_name"], last_name=rec["last_name"], phone=rec["phone"],
                parent_phone=rec.get("parent_phone", ""),
                father_name=rec.get("father_name", ""), father_phone=rec.get("father_phone", ""),
                mother_phone=rec.get("mother_phone", ""),
                birth_date=rec.get("birth_date") or None,
                gender=rec.get("gender", ""), current_level=rec.get("current_level", ""),
                address=rec.get("address", ""), submitted_by=request.user,
            )
            StudentTimelineEvent.objects.create(student=student, title="ثبت از طریق ورود اکسل (پیش‌نویس)")
            created += 1

            class_name = (rec.get("class_name") or "").strip()
            if class_name:
                school_class, was_created = _get_or_create_class(class_name)
                if school_class is None:
                    skipped_class_names.add(class_name)
                else:
                    if was_created:
                        classes_created += 1
                    Enrollment.objects.get_or_create(
                        student=student, school_class=school_class,
                        defaults={"submitted_by": request.user},
                    )
                    enrolled += 1

        log_action(request, action="create", section="Student Management",
                   description=f"ورود گروهی {created} دانش‌آموز از اکسل ({classes_created} کلاس جدید، {enrolled} ثبت‌نام)")

        summary = f"{created} دانش‌آموز با موفقیت وارد شد و در انتظار تایید مدیر قرار گرفت."
        if classes_created:
            summary += f" {classes_created} کلاس جدید (به‌صورت پیش‌نویس) ساخته شد که باید جزئیاتش (استاد، منتور، زمان‌بندی) تکمیل شود."
        if enrolled:
            summary += f" {enrolled} دانش‌آموز به کلاس مربوطه تخصیص یافت."
        messages.success(request, summary)

        if skipped_class_names:
            messages.warning(
                request,
                "برای این نام‌های کلاس چون دوره‌ای انتخاب نشده بود، کلاسی ساخته نشد و دانش‌آموز فقط ثبت شد: "
                + "، ".join(sorted(skipped_class_names)),
            )

        return redirect("students:list")

    # مرحله ۳: کاربر برای هر نام کلاس تازه، دوره‌اش را مشخص کرده است
    if request.method == "POST" and "assign_class_courses" in request.POST:
        try:
            valid = json.loads(request.POST["valid_data"])
            errors = json.loads(request.POST["errors_data"])
            new_class_names = json.loads(request.POST["class_names"])
        except (KeyError, json.JSONDecodeError):
            messages.error(request, "داده‌ی ارسالی معتبر نیست. لطفاً دوباره فایل را آپلود کنید.")
            return redirect("students:import")

        class_course_map = {}
        for idx, name in enumerate(new_class_names):
            course_id = request.POST.get(f"course_idx_{idx}") or ""
            if course_id:
                class_course_map[name] = course_id

        return render(request, "students/import_preview.html", {
            "valid": valid, "errors": errors,
            "confirm_data": json.dumps(valid, ensure_ascii=False),
            "class_course_map": json.dumps(class_course_map, ensure_ascii=False),
            "has_class_field": True,
        })

    # مرحله ۲: کاربر نگاشت ستون‌ها را مشخص کرده و ارسال کرده است
    if request.method == "POST" and "apply_mapping" in request.POST:
        try:
            raw = json.loads(request.POST["raw_data"])
            headers, data_rows = raw["headers"], raw["rows"]
        except (KeyError, json.JSONDecodeError):
            messages.error(request, "داده‌ی ارسالی معتبر نیست. لطفاً دوباره فایل را آپلود کنید.")
            return redirect("students:import")

        mapping = {}
        for field in IMPORT_FIELDS:
            selected = request.POST.get(f"map_{field}", "")
            is_included = request.POST.get(f"include_{field}") == "on"
            mapping[field] = int(selected) if (is_included and selected != "") else None

        if not any(v is not None for v in mapping.values()):
            messages.error(request, "حداقل باید یک فیلد را تیک بزنید و ستون آن را انتخاب کنید.")
            return render(request, "students/import_mapping.html", {
                "headers": headers, "sample_rows": data_rows[:3], "raw_data": request.POST["raw_data"],
                "fields": IMPORT_FIELDS, "field_labels": FIELD_LABELS, "mapping": mapping,
            })

        valid, errors = _parse_mapped_rows(data_rows, mapping)
        if not valid and not errors:
            messages.warning(request, "هیچ ردیفی در فایل پیدا نشد.")
            return redirect("students:import")

        # اگر «نام کلاس» نگاشت شده، ببینیم کدام نام‌های کلاس در سیستم وجود ندارند و باید دوره‌شان مشخص شود
        if mapping.get("class_name") is not None:
            distinct_names = []
            seen = set()
            for rec in valid:
                name = (rec.get("class_name") or "").strip()
                if name and name.lower() not in seen:
                    seen.add(name.lower())
                    distinct_names.append(name)

            existing_names_lower = {
                n.lower() for n in
                SchoolClass.objects.values_list("name", flat=True)
            }
            new_class_names = [n for n in distinct_names if n.lower() not in existing_names_lower]

            if new_class_names:
                courses = Course.objects.filter(status="active").order_by("title")
                return render(request, "students/import_class_courses.html", {
                    "new_class_names": new_class_names,
                    "existing_count": len(distinct_names) - len(new_class_names),
                    "courses": courses,
                    "valid_data": json.dumps(valid, ensure_ascii=False),
                    "errors_data": json.dumps(errors, ensure_ascii=False),
                    "class_names_data": json.dumps(new_class_names, ensure_ascii=False),
                })

        return render(request, "students/import_preview.html", {
            "valid": valid, "errors": errors,
            "confirm_data": json.dumps(valid, ensure_ascii=False),
            "class_course_map": "{}",
            "has_class_field": mapping.get("class_name") is not None,
        })

    # مرحله ۱: آپلود فایل اکسل و تشخیص خودکار ستون‌ها
    if request.method == "POST" and request.FILES.get("file"):
        try:
            headers, data_rows = _read_excel_raw(request.FILES["file"])
        except Exception:
            messages.error(request, "خواندن فایل اکسل ممکن نشد. لطفاً از فرمت xlsx استفاده کنید.")
            return redirect("students:import")

        if not data_rows:
            messages.warning(request, "هیچ ردیفی در فایل پیدا نشد.")
            return redirect("students:import")

        mapping = _guess_mapping(headers)
        courses = Course.objects.filter(status="active").order_by("title")

        return render(request, "students/import_mapping.html", {
            "headers": headers, "sample_rows": data_rows[:3],
            "raw_data": json.dumps({"headers": headers, "rows": data_rows}, ensure_ascii=False),
            "fields": IMPORT_FIELDS, "field_labels": FIELD_LABELS, "mapping": mapping, "courses": courses,
        })

    return render(request, "students/import_form.html")
