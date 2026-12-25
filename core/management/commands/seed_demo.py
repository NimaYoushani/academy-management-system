import datetime
import random

from django.core.management.base import BaseCommand
from django.utils import timezone

from accounts.models import User, TeacherProfile, MentorProfile
from core.models import SchoolSettings, DraftStatus
from courses.models import Course
from students.models import Student, StudentTimelineEvent
from classes.models import SchoolClass, Enrollment, ClassSession
from evaluations.models import Exam, EvaluationForm, EvaluationQuestion, MentorReport
from equipment.models import EquipmentCategory, Equipment
from classes.services import generate_class_sessions
from attendance.models import AttendanceRecord


class Command(BaseCommand):
    help = "داده‌های نمونه برای تست پنل مدیریت می‌سازد (کاربر مدیر + چند استاد/منتور/دوره/کلاس/دانش‌آموز)."

    def handle(self, *args, **options):
        settings_obj = SchoolSettings.load()
        settings_obj.name = "آموزشگاه برنامه‌نویسی کدستان"
        settings_obj.phone = "021-88889999"
        settings_obj.email = "info@codestan.example"
        settings_obj.save()

        if not User.objects.filter(username="admin").exists():
            User.objects.create_superuser(
                username="admin", password="admin12345",
                first_name="مدیر", last_name="سیستم", role=User.Role.ADMIN,
            )
            self.stdout.write(self.style.SUCCESS("کاربر مدیر ساخته شد → admin / admin12345"))

        teachers = []
        for fn, ln, spec in [("علی", "رضایی", "Frontend & JavaScript"), ("سارا", "احمدی", "Python & Django"), ("محمد", "کریمی", "الگوریتم و ساختمان داده")]:
            username = f"teacher_{fn}"
            user, created = User.objects.get_or_create(
                username=username, defaults=dict(first_name=fn, last_name=ln, role=User.Role.TEACHER, phone="0912" + str(random.randint(1000000, 9999999)))
            )
            if created:
                user.set_password("teacher12345")
                user.save()
            profile, _ = TeacherProfile.objects.get_or_create(user=user, defaults=dict(specialty=spec))
            teachers.append(profile)

        mentors = []
        for fn, ln, spec in [("نگار", "حسینی", "پیگیری هنرجویان مقدماتی"), ("امیر", "قاسمی", "پیگیری هنرجویان پیشرفته")]:
            username = f"mentor_{fn}"
            user, created = User.objects.get_or_create(
                username=username, defaults=dict(first_name=fn, last_name=ln, role=User.Role.MENTOR, phone="0935" + str(random.randint(1000000, 9999999)))
            )
            if created:
                user.set_password("mentor12345")
                user.save()
            profile, _ = MentorProfile.objects.get_or_create(user=user, defaults=dict(specialty=spec))
            mentors.append(profile)

        courses = []
        for title, cat, level, sessions in [
            ("Frontend Development", "برنامه‌نویسی وب", "مقدماتی تا پیشرفته", 40),
            ("Python Backend", "برنامه‌نویسی وب", "متوسط", 32),
            ("Algorithms Bootcamp", "مبانی کامپیوتر", "پیشرفته", 24),
        ]:
            course, _ = Course.objects.get_or_create(
                title=title, defaults=dict(category=cat, level=level, sessions_count=sessions, duration_weeks=sessions // 2)
            )
            courses.append(course)

        mentor_form, form_created = EvaluationForm.objects.get_or_create(
            title="ارزیابی هفتگی منتور", form_for=EvaluationForm.FormFor.MENTOR_REPORT,
        )
        if form_created:
            default_questions = [
                "کیفیت انجام تکالیف و تمرین‌ها را در هفته گذشته چگونه ارزیابی می‌کنید؟",
                "نظم و حضور به‌موقع این هنرجو در جلسات این هفته چگونه بوده است؟",
                "میزان درک هنرجو از مباحث تدریس‌شده در این هفته چگونه بوده است؟",
                "میزان مشارکت هنرجو در فعالیت‌ها و پرسش‌های کلاسی این هفته چگونه بوده است؟",
                "میزان تمرکز و توجه هنرجو در طول کلاس‌های این هفته چگونه بوده است؟",
                "میزان مسئولیت‌پذیری هنرجو در انجام وظایف محول‌شده چگونه بوده است؟",
                "روند پیشرفت هنرجو نسبت به هفته گذشته چگونه ارزیابی می‌شود؟",
                "میزان انگیزه و علاقه هنرجو برای یادگیری در این هفته چگونه بوده است؟",
            ]
            for i, text in enumerate(default_questions):
                EvaluationQuestion.objects.create(form=mentor_form, text=text, question_type=EvaluationQuestion.QType.SCORE, order=i)
            self.stdout.write(self.style.SUCCESS("فرم ارزیابی هفتگی منتور (۸ سوال پیش‌فرض) ساخته شد."))

        teacher_form, teacher_form_created = EvaluationForm.objects.get_or_create(
            title="ارزیابی هفتگی استاد", form_for=EvaluationForm.FormFor.TEACHER_REPORT,
        )
        if teacher_form_created:
            teacher_questions = [
                "کیفیت یادگیری مطالب توسط هنرجو در این هفته چگونه بوده است؟",
                "کیفیت انجام تمرین‌های این هفته چگونه بوده است؟",
                "میزان مشارکت هنرجو در کلاس چگونه بوده است؟",
                "میزان پیشرفت هنرجو نسبت به هفته گذشته چگونه بوده است؟",
            ]
            for i, text in enumerate(teacher_questions):
                EvaluationQuestion.objects.create(form=teacher_form, text=text, question_type=EvaluationQuestion.QType.SCORE, order=i)
            self.stdout.write(self.style.SUCCESS("فرم ارزیابی هفتگی استاد (۴ سوال پیش‌فرض) ساخته شد."))

        for course in courses:
            if course.mentor_eval_form_id is None:
                course.mentor_eval_form = mentor_form
                course.save(update_fields=["mentor_eval_form"])
            if course.teacher_eval_form_id is None:
                course.teacher_eval_form = teacher_form
                course.save(update_fields=["teacher_eval_form"])

        first_names = ["امیرحسین", "پارسا", "مبینا", "کیانا", "آرمین", "هستی", "رادین", "الینا", "دانیال", "ترانه", "پویا", "نیایش"]
        last_names = ["موسوی", "صادقی", "نجفی", "رحیمی", "کاظمی", "شریفی", "یوسفی", "قربانی"]

        students = []
        for i in range(24):
            fn, ln = random.choice(first_names), random.choice(last_names)
            student, created = Student.objects.get_or_create(
                first_name=fn, last_name=f"{ln}-{i}",
                defaults=dict(
                    phone=f"0910{1000000 + i}", current_level=random.choice(["beginner", "intermediate", "advanced"]),
                    status=DraftStatus.APPROVED, is_active=True,
                ),
            )
            if created:
                StudentTimelineEvent.objects.create(student=student, title="ثبت اولیه دانش‌آموز")
                # پخش تاریخ ثبت‌نام در ۶ ماه اخیر (نه همه دقیقاً «امروز») تا نمودار
                # «روند ثبت‌نام دانش‌آموزان» در داشبورد از همان ابتدا یک روند واقعی
                # (نه یک میله‌ی تنها) نشان بدهد. auto_now_add با .update() دور زده می‌شود
                # چون در save() معمولی همیشه مقدار «الان» را می‌نویسد.
                months_ago = random.choices(range(6), weights=[18, 14, 12, 10, 8, 6])[0]
                backdated = timezone.now() - datetime.timedelta(days=months_ago * 30 + random.randint(0, 27))
                Student.objects.filter(pk=student.pk).update(created_at=backdated)
            students.append(student)

        # دو دانش‌آموز در وضعیت پیش‌نویس برای نمایش صندوق تایید
        for i in range(24, 26):
            fn, ln = random.choice(first_names), random.choice(last_names)
            Student.objects.get_or_create(
                first_name=fn, last_name=f"{ln}-{i}",
                defaults=dict(phone=f"0910{1000000 + i}", status=DraftStatus.DRAFT),
            )

        classes = []
        for idx, course in enumerate(courses):
            cls, created = SchoolClass.objects.get_or_create(
                name=f"{course.title} - گروه {idx + 1}",
                defaults=dict(
                    course=course, teacher=teachers[idx % len(teachers)], mentor=mentors[idx % len(mentors)],
                    capacity=15, start_date=timezone.now().date() - datetime.timedelta(days=30),
                    weekdays="sat,mon,wed", start_time=datetime.time(17, 0), end_time=datetime.time(19, 0),
                    status=DraftStatus.APPROVED, class_status=SchoolClass.ClassStatus.ACTIVE,
                ),
            )
            classes.append(cls)

            enrolled_students = students[idx * 6: idx * 6 + 8] or students[:8]
            for student in enrolled_students:
                Enrollment.objects.get_or_create(student=student, school_class=cls, defaults=dict(status=DraftStatus.APPROVED))
            Exam.objects.get_or_create(
                school_class=cls, title="میان‌ترم", exam_type=Exam.ExamType.MIDTERM,
                defaults=dict(exam_date=timezone.now().date() + datetime.timedelta(days=10), max_score=100),
            )

            # چند جلسه نمونه (برگزارشده + امروز) برای نمایش «ثبت جلسات و تکالیف» در پنل استاد
            today = timezone.now().date()
            session_topics = [
                ("مقدمات و آشنایی با محیط", "تمرین نصب و راه‌اندازی محیط توسعه"),
                ("مفاهیم پایه", "حل ۵ تمرین از جزوه کلاسی"),
                ("پروژه عملی هفته", "تکمیل بخش اول پروژه کلاسی"),
            ]
            for w, (topic, hw) in enumerate(reversed(session_topics), start=1):
                session, _ = ClassSession.objects.get_or_create(
                    school_class=cls, date=today - datetime.timedelta(weeks=w),
                    defaults=dict(topic=topic, homework=hw, is_held=True),
                )
                # حضور و غیاب نمونه برای همین چند جلسه‌ی گذشته — تا نمودار «وضعیت
                # کلی حضور و غیاب» در بخش «نمودار گزارشات» از همان ابتدا داده‌ی
                # واقعی نشان بدهد، نه یک نمودار خالی.
                for student in enrolled_students:
                    roll = random.random()
                    status = "present" if roll < 0.78 else ("late" if roll < 0.9 else ("excused" if roll < 0.96 else "absent"))
                    AttendanceRecord.objects.update_or_create(
                        session=session, student=student,
                        defaults=dict(status=status, late_minutes=random.randint(3, 15) if status == "late" else 0),
                    )
            ClassSession.objects.get_or_create(school_class=cls, date=today)

            # بقیه‌ی جلسات کلاس (تا رسیدن به تعداد جلسات دوره) به همان روشی که برای
            # کلاس‌های واقعی هم استفاده می‌شود، خودکار ساخته می‌شوند — تا رفتار دمو با
            # رفتار واقعی سیستم یکی باشد و از همان ابتدا سرفصل کامل کلاس دیده شود.
            generate_class_sessions(cls)

            # چند گزارش هفتگی نمونه تا سیستم تحلیل افت/رشد چیزی برای نمایش داشته باشد
            # (با update_or_create نوشته می‌شود تا اجرای دوباره‌ی این دستور بی‌خطر باشد)
            if cls.mentor and enrolled_students:
                today = timezone.now().date()
                current_saturday = today - datetime.timedelta(days=(today.weekday() - 5) % 7)

                decline_student = enrolled_students[0]
                for w in range(4):
                    week = current_saturday - datetime.timedelta(weeks=w)
                    MentorReport.objects.update_or_create(
                        school_class=cls, student=decline_student, mentor=cls.mentor, week_start=week,
                        defaults=dict(average_score=round(random.uniform(2.5, 4.5), 1), notes="نیاز به پیگیری بیشتر"),
                    )

                if len(enrolled_students) > 1:
                    growth_student = enrolled_students[1]
                    for w in range(4):
                        week = current_saturday - datetime.timedelta(weeks=w)
                        MentorReport.objects.update_or_create(
                            school_class=cls, student=growth_student, mentor=cls.mentor, week_start=week,
                            defaults=dict(average_score=round(random.uniform(7, 9.5), 1), notes="پیشرفت خوب"),
                        )

        # یک کلاس در وضعیت پیش‌نویس برای نمایش صندوق تایید
        if courses:
            draft_cls, created = SchoolClass.objects.get_or_create(
                name="Frontend Development - گروه جدید",
                defaults=dict(course=courses[0], capacity=12, weekdays="sun,tue", status=DraftStatus.DRAFT),
            )

        cat, _ = EquipmentCategory.objects.get_or_create(name="سخت‌افزار عمومی")
        Equipment.objects.get_or_create(name="لپ‌تاپ آموزشی", category=cat, defaults=dict(total_count=10, available_count=6, status=Equipment.Status.AVAILABLE))
        Equipment.objects.get_or_create(name="پروژکتور", category=cat, defaults=dict(total_count=3, available_count=1, status=Equipment.Status.OUT))
        Equipment.objects.get_or_create(name="کیبورد", category=cat, defaults=dict(total_count=15, available_count=0, status=Equipment.Status.BROKEN))

        self.stdout.write(self.style.SUCCESS("داده‌های نمونه با موفقیت ساخته شدند."))
        self.stdout.write(self.style.SUCCESS("ورود منتور نمونه → mentor_نگار / mentor12345"))
        self.stdout.write(self.style.SUCCESS("ورود استاد نمونه → teacher_علی / teacher12345"))
