"""
تولید PDF کارنامه — بازطراحی کامل، بر مبنای reportlab (بدون هیچ وابستگی
سیستمی مثل headless Chrome یا wkhtmltopdf، برای سازگاری با هاست اشتراکی
cPanel — رجوع کنید به core/pdf_utils.py).

بخش‌های کارنامه (طبق درخواست آموزشگاه):
  ۱. مشخصات دانش‌آموز و نمره نهایی
  ۲. میزان حضور در دوره — فقط ساعت حضور و تعداد غیبت، بدون نمره
  ۳. ارزیابی منتور به‌صورت اسکیل (نوار مقیاس ۰ تا ۱۰)
  ۴. نمرات امتحان به‌صورت نمودار میله‌ای (از ۱۰۰)
  ۵. نظر استاد (متن آزاد)
"""
import io

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from core.pdf_utils import register_fonts, rtl, wrap_rtl_lines
from core.jalali import jalali_str

PAGE_W, PAGE_H = A4
MARGIN = 16 * mm
CONTENT_TOP = PAGE_H - MARGIN
CONTENT_BOTTOM = MARGIN + 8 * mm

ACCENT = colors.HexColor("#1fb5a6")
ACCENT_DARK = colors.HexColor("#14877c")
ACCENT_SOFT = colors.HexColor("#e2f8f5")
INK = colors.HexColor("#171b26")
INK_SOFT = colors.HexColor("#545b6b")
INK_FAINT = colors.HexColor("#8b92a3")
BORDER = colors.HexColor("#e5e8ee")
SURFACE_ALT = colors.HexColor("#f8f9fb")
SUCCESS = colors.HexColor("#2fb473")
SUCCESS_SOFT = colors.HexColor("#e3f7ee")
DANGER = colors.HexColor("#e5484d")
DANGER_SOFT = colors.HexColor("#fbe6e7")
WARN = colors.HexColor("#ef9d1f")
WARN_SOFT = colors.HexColor("#fdf1de")
WHITE = colors.white


def _scale_color(fraction):
    """رنگ نوار مقیاس بر اساس نسبت پرشدگی (۰ تا ۱)."""
    if fraction >= 0.7:
        return SUCCESS
    if fraction >= 0.45:
        return WARN
    return DANGER


class ReportCardPDF:
    def __init__(self, student, school_class, report_card, result, settings_obj,
                 attendance, mentor_scale, exam_data, comment_text):
        register_fonts()
        self.student = student
        self.school_class = school_class
        self.report_card = report_card
        self.result = result
        self.s = settings_obj
        self.attendance = attendance
        self.mentor_scale = mentor_scale
        self.exam_data = exam_data
        self.comment_text = comment_text

        self.buffer = io.BytesIO()
        self.c = canvas.Canvas(self.buffer, pagesize=A4)
        self.right = PAGE_W - MARGIN
        self.left = MARGIN
        self.box_w = self.right - self.left
        self.y = CONTENT_TOP
        self._draw_header(main=True)

    # ------------------------------------------------------------------
    def build(self):
        self._draw_student_card()
        self._draw_final_score()
        self._draw_section_title("میزان حضور در دوره")
        self._draw_attendance_section()
        self._draw_section_title("ارزیابی منتور")
        self._draw_mentor_scale_section()
        self._draw_section_title("نمرات امتحان")
        self._draw_exam_section()
        self._draw_section_title("نظر استاد")
        self._draw_teacher_comment_section()
        self._draw_page_footer()
        self.c.showPage()
        self.c.save()
        self.buffer.seek(0)
        return self.buffer.getvalue()

    # ------------------------------------------------------------------
    def ensure_space(self, needed):
        if self.y - needed < CONTENT_BOTTOM:
            self._draw_page_footer()
            self.c.showPage()
            self.y = CONTENT_TOP
            self._draw_header(main=False)

    # ------------------------------------------------------------------
    def _draw_header(self, main):
        c = self.c
        band_h = 36 * mm if main else 18 * mm
        c.setFillColor(ACCENT)
        c.rect(0, PAGE_H - band_h, PAGE_W, band_h, stroke=0, fill=1)

        if main:
            logo_box = 24 * mm
            logo_x = self.right - logo_box
            logo_y = PAGE_H - 6 * mm - logo_box
            c.setFillColor(WHITE)
            c.roundRect(logo_x, logo_y, logo_box, logo_box, 4, stroke=0, fill=1)
            drawn = False
            if self.s.logo and getattr(self.s.logo, "name", ""):
                try:
                    img = ImageReader(self.s.logo.path)
                    iw, ih = img.getSize()
                    pad = 2.5 * mm
                    avail = logo_box - 2 * pad
                    scale = min(avail / iw, avail / ih)
                    dw, dh = iw * scale, ih * scale
                    c.drawImage(img, logo_x + (logo_box - dw) / 2, logo_y + (logo_box - dh) / 2,
                                width=dw, height=dh, mask="auto")
                    drawn = True
                except Exception:
                    drawn = False
            if not drawn:
                c.setFillColor(ACCENT_DARK)
                c.setFont("Vazirmatn-Bold", 22)
                initial = rtl((self.s.name or "آ").strip()[:1] or "آ")
                c.drawCentredString(logo_x + logo_box / 2, logo_y + logo_box / 2 - 7, initial)

            text_right = logo_x - 7 * mm
            c.setFillColor(WHITE)
            c.setFont("Vazirmatn-Bold", 19)
            c.drawRightString(text_right, PAGE_H - 16 * mm, rtl(self.s.name or "آموزشگاه برنامه‌نویسی"))
            c.setFont("Vazirmatn", 11)
            c.drawRightString(text_right, PAGE_H - 24 * mm, rtl("کارنامه دانش‌آموز"))

            c.setFont("Vazirmatn", 9)
            c.setFillColor(colors.Color(1, 1, 1, alpha=0.9))
            footer_bits = []
            if self.s.manager_name:
                footer_bits.append(f"مدیر آموزشگاه: {self.s.manager_name}")
            if self.s.phone:
                footer_bits.append(self.s.phone)
            if footer_bits:
                c.drawString(self.left, PAGE_H - band_h + 6 * mm, rtl("   ·   ".join(footer_bits)))
        else:
            c.setFillColor(WHITE)
            c.setFont("Vazirmatn-Bold", 12)
            c.drawRightString(self.right, PAGE_H - band_h / 2 - 3, rtl(f"ادامه‌ی کارنامه — {self.student.full_name}"))
            c.setFont("Vazirmatn", 9)
            c.drawString(self.left, PAGE_H - band_h / 2 - 3, rtl(self.s.name or ""))

        self.y = PAGE_H - band_h - 9 * mm

    def _draw_page_footer(self):
        c = self.c
        c.setStrokeColor(BORDER)
        c.line(self.left, CONTENT_BOTTOM - 4 * mm, self.right, CONTENT_BOTTOM - 4 * mm)
        c.setFont("Vazirmatn", 8)
        c.setFillColor(INK_FAINT)
        c.drawCentredString(
            PAGE_W / 2, CONTENT_BOTTOM - 9 * mm,
            rtl(f"تاریخ صدور: {jalali_str(self.report_card.generated_at)} — این کارنامه به‌صورت الکترونیکی صادر شده است."),
        )

    # ------------------------------------------------------------------
    def _draw_section_title(self, text):
        self.ensure_space(14 * mm)
        c = self.c
        c.setFillColor(ACCENT)
        c.rect(self.right - 3.2 * mm, self.y - 5.6 * mm, 3.2 * mm, 5.6 * mm, stroke=0, fill=1)
        c.setFont("Vazirmatn-Bold", 13)
        c.setFillColor(INK)
        c.drawRightString(self.right - 5.5 * mm, self.y - 4.6 * mm, rtl(text))
        self.y -= 12 * mm

    def _card_bg(self, height, fill=SURFACE_ALT, stroke=BORDER):
        c = self.c
        c.setFillColor(fill)
        if stroke:
            c.setStrokeColor(stroke)
        c.roundRect(self.left, self.y - height, self.box_w, height, 3 * mm, stroke=1 if stroke else 0, fill=1)

    # ------------------------------------------------------------------
    def _draw_student_card(self):
        rows = [
            ("نام و نام خانوادگی", self.student.full_name, "دوره آموزشی", self.school_class.course.title),
            ("کلاس", self.school_class.name, "استاد", str(self.school_class.teacher) if self.school_class.teacher_id else "—"),
            ("منتور", str(self.school_class.mentor) if self.school_class.mentor_id else "—",
             "تاریخ صدور", jalali_str(self.report_card.generated_at)),
        ]
        height = 8 * mm + len(rows) * 8.4 * mm
        self.ensure_space(height + 6 * mm)
        self._card_bg(height)

        col_gap = 4 * mm
        col_w = (self.box_w - col_gap) / 2
        col_right = [self.right - 6 * mm, self.right - 6 * mm - col_w - col_gap]
        y = self.y - 8 * mm
        c = self.c
        for r1_label, r1_value, r2_label, r2_value in rows:
            for i, (label, value) in enumerate([(r1_label, r1_value), (r2_label, r2_value)]):
                cx = col_right[i]
                c.setFont("Vazirmatn-Bold", 9.5)
                c.setFillColor(INK_SOFT)
                c.drawRightString(cx, y, rtl(f"{label}:"))
                c.setFont("Vazirmatn", 9.5)
                c.setFillColor(INK)
                c.drawRightString(cx - 30 * mm, y, rtl(value))
            y -= 8.4 * mm
        self.y -= height + 6 * mm

    def _draw_final_score(self):
        height = 30 * mm
        self.ensure_space(height + 8 * mm)
        result = self.result
        if not result["has_data"]:
            status_text, status_color, status_soft = "بدون داده", INK_FAINT, SURFACE_ALT
        elif not result["is_complete"]:
            status_text, status_color, status_soft = "ناقص — نتیجه هنوز قطعی نیست", INK_SOFT, SURFACE_ALT
        elif result["is_passing"]:
            status_text, status_color, status_soft = "قبول", SUCCESS, SUCCESS_SOFT
        else:
            status_text, status_color, status_soft = "مردود", DANGER, DANGER_SOFT

        c = self.c
        self._card_bg(height, fill=status_soft, stroke=None)

        score_text = f"{result['final_score']}" if result["has_data"] else "—"
        c.setFont("Vazirmatn-Bold", 30)
        c.setFillColor(status_color)
        c.drawRightString(self.right - 8 * mm, self.y - 20 * mm, score_text)
        score_w = c.stringWidth(score_text, "Vazirmatn-Bold", 30)
        c.setFont("Vazirmatn", 11)
        c.setFillColor(INK_SOFT)
        c.drawRightString(self.right - 8 * mm - score_w - 3 * mm, self.y - 16 * mm, rtl("از ۱۰۰"))

        c.setFont("Vazirmatn-Bold", 13)
        c.setFillColor(status_color)
        c.drawRightString(self.right - 8 * mm, self.y - 27 * mm, rtl(status_text))

        c.setFont("Vazirmatn", 9)
        c.setFillColor(INK_FAINT)
        wrapped = wrap_rtl_lines("نمره نهایی — میانگین وزنی نمرات امتحان و ارزیابی‌های دوره", "Vazirmatn", 9, 70 * mm)
        wy = self.y - 12 * mm
        for line in wrapped:
            c.drawString(self.left + 8 * mm, wy, line)
            wy -= 4.6 * mm

        self.y -= height + 8 * mm

    # ------------------------------------------------------------------
    def _stat_mini_card(self, x, width, label, value, sublabel=None):
        c = self.c
        h = 20 * mm
        c.setFillColor(colors.white)
        c.setStrokeColor(BORDER)
        c.roundRect(x, self.y - h, width, h, 2.5 * mm, stroke=1, fill=1)
        c.setFont("Vazirmatn", 8.5)
        c.setFillColor(INK_FAINT)
        c.drawCentredString(x + width / 2, self.y - 6.5 * mm, rtl(label))
        c.setFont("Vazirmatn-Bold", 15)
        c.setFillColor(INK)
        c.drawCentredString(x + width / 2, self.y - 14 * mm, rtl(str(value)))
        if sublabel:
            c.setFont("Vazirmatn", 7.5)
            c.setFillColor(INK_FAINT)
            c.drawCentredString(x + width / 2, self.y - 18.3 * mm, rtl(sublabel))
        return h

    def _draw_attendance_section(self):
        att = self.attendance
        if not att["has_data"]:
            self._draw_empty_note("هنوز حضور و غیابی برای این دانش‌آموز ثبت نشده است.")
            return

        self.ensure_space(24 * mm)
        cards = [
            ("جلسات برگزارشده", att["total_sessions"], None),
            ("حضور", att["attended_sessions"], None),
            ("غیبت", att["absences_count"], (f"غیبت موجه: {att['excused_count']}" if att["excused_count"] else None)),
            ("ساعت حضور", f"{att['hours_present']}", "ساعت"),
        ]
        gap = 3.5 * mm
        n = len(cards)
        card_w = (self.box_w - gap * (n - 1)) / n
        h_used = 0
        for i, (label, value, sub) in enumerate(cards):
            x = self.right - card_w - i * (card_w + gap)
            h_used = self._stat_mini_card(x, card_w, label, value, sub)
        self.y -= h_used + 4 * mm

        if att["late_count"]:
            c = self.c
            c.setFont("Vazirmatn", 8.5)
            c.setFillColor(INK_FAINT)
            c.drawRightString(self.right, self.y, rtl(f"تعداد تاخیر: {att['late_count']}"))
            self.y -= 6 * mm
        self.y -= 4 * mm

    # ------------------------------------------------------------------
    def _draw_scale_bar(self, label, value, max_value, value_text, bar_color=None):
        c = self.c
        fraction = max(0.0, min(1.0, (value or 0) / max_value)) if max_value else 0
        color = bar_color or _scale_color(fraction)

        label_font_size = 9.5
        label_lines = wrap_rtl_lines(label, "Vazirmatn", label_font_size, self.box_w)
        line_h = 4.6 * mm
        row_h = len(label_lines) * line_h + 2 * mm + 8 * mm
        self.ensure_space(row_h)

        c.setFont("Vazirmatn", label_font_size)
        c.setFillColor(INK)
        ly = self.y - 3.5 * mm
        for line in label_lines:
            c.drawRightString(self.right, ly, line)
            ly -= line_h

        meter_y = ly - 1 * mm
        value_w = 22 * mm
        c.setFont("Vazirmatn-Bold", 9.5)
        c.setFillColor(color)
        c.drawRightString(self.right, meter_y - 3.3 * mm, rtl(value_text))

        track_y = meter_y - 6.2 * mm
        track_h = 3.2 * mm
        track_w = self.box_w - value_w
        c.setFillColor(BORDER)
        c.roundRect(self.left, track_y, track_w, track_h, track_h / 2, stroke=0, fill=1)
        fill_w = max(track_h, track_w * fraction)
        c.setFillColor(color)
        c.roundRect(self.left, track_y, fill_w, track_h, track_h / 2, stroke=0, fill=1)

        self.y -= row_h

    def _draw_empty_note(self, text):
        self.ensure_space(12 * mm)
        c = self.c
        c.setFont("Vazirmatn", 9.5)
        c.setFillColor(INK_FAINT)
        c.drawRightString(self.right, self.y - 4 * mm, rtl(text))
        self.y -= 12 * mm

    def _draw_mentor_scale_section(self):
        data = self.mentor_scale
        if not data["has_data"]:
            self._draw_empty_note("هنوز ارزیابی منتور برای این دانش‌آموز ثبت نشده است.")
            return

        if data["overall"]:
            self._draw_scale_bar("میانگین کلی ارزیابی منتور", data["overall"]["value"], 10,
                                  f"{data['overall']['value']} / ۱۰", bar_color=ACCENT_DARK)
            self.y -= 2 * mm
        for skill in data["skills"]:
            self._draw_scale_bar(skill["label"], skill["value"], 10, f"{skill['value']} / ۱۰")
        self.y -= 3 * mm

    def _draw_exam_section(self):
        data = self.exam_data
        if not data["has_data"]:
            self._draw_empty_note("هنوز امتحانی برای این دانش‌آموز نمره‌گذاری نشده است.")
            return
        for row in data["rows"]:
            value_text = f"{row['score']} / {row['max_score']}"
            self._draw_scale_bar(row["title"], row["percent"], 100, value_text, bar_color=ACCENT)
        self.y -= 3 * mm

    def _draw_teacher_comment_section(self):
        text = (self.comment_text or "").strip()
        if not text:
            self._draw_empty_note("استاد هنوز نظری برای این دانش‌آموز ثبت نکرده است.")
            return

        max_text_w = self.box_w - 10 * mm
        lines = wrap_rtl_lines(text, "Vazirmatn", 10, max_text_w)
        height = 10 * mm + len(lines) * 5.4 * mm
        self.ensure_space(height + 4 * mm)

        c = self.c
        c.setFillColor(SURFACE_ALT)
        c.roundRect(self.left, self.y - height, self.box_w, height, 3 * mm, stroke=0, fill=1)
        c.setFillColor(ACCENT)
        c.rect(self.right - 2 * mm, self.y - height, 2 * mm, height, stroke=0, fill=1)

        c.setFont("Vazirmatn", 10)
        c.setFillColor(INK)
        ty = self.y - 8 * mm
        for line in lines:
            c.drawRightString(self.right - 8 * mm, ty, line)
            ty -= 5.4 * mm
        self.y -= height + 4 * mm


def build_report_card_pdf(student, school_class, report_card, result):
    """تولید PDF کارنامه برای یک دانش‌آموز در یک کلاس مشخص."""
    from core.models import SchoolSettings
    from .models import TeacherComment
    from .services import attendance_summary_for, mentor_scale_breakdown, exam_grades_for_report_card

    settings_obj = SchoolSettings.load()
    attendance = attendance_summary_for(student, school_class)
    mentor_scale = mentor_scale_breakdown(student, school_class)
    exam_data = exam_grades_for_report_card(student, school_class)
    comment = TeacherComment.objects.filter(student=student, school_class=school_class).first()
    comment_text = comment.text if comment else ""

    pdf = ReportCardPDF(student, school_class, report_card, result, settings_obj,
                         attendance, mentor_scale, exam_data, comment_text)
    return pdf.build()
