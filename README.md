<p align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=0:172554,55:1D4ED8,100:7C3AED&height=180&section=header&text=Academy%20Management%20System&fontSize=36&fontColor=FFFFFF&fontAlignY=38&desc=A%20Persian%20RTL%20Platform%20for%20Programming%20Academies&descAlignY=60&descSize=13" alt="Academy Management System banner" width="100%" />
</p>
<p align="center">
  <img src="https://img.shields.io/badge/Django-6.0.7-092E20?style=for-the-badge&logo=django&logoColor=white" alt="Django" />
  <img src="https://img.shields.io/badge/Python-Backend-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python" />
  <img src="https://img.shields.io/badge/SQLite-Database-003B57?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite" />
  <img src="https://img.shields.io/badge/PWA-Web%20App-5A0FC8?style=for-the-badge" alt="PWA" />
</p>

# Academy Management System

**A Persian, right-to-left web platform for managing the day-to-day operations of a programming academy.**

The system brings student administration, classes, attendance, evaluations, and staff workflows together, with separate spaces for administrators, teachers, and mentors.

<p align="center">
  <img src="docs/dashboard.png" alt="Academy Management System dashboard" width="88%" />
</p>

## ✨ Core modules

- **People and learning:** students, courses, classes, and class scheduling.
- **Attendance and evaluation:** attendance records, evaluation forms, and report cards.
- **Staff workflows:** dedicated teacher and mentor panels, mentor reports, and approval drafts.
- **Operations:** equipment inventory and announcements.
- **Administration:** audit log, global search, and JSON backup/restore.
- **Web experience:** PWA support, Web Push capability, and Jalali calendar.

## 🧰 Technology

- Django 6
- SQLite
- Server-rendered Django templates
- Jalali calendar support via **jdatetime**
- PWA and Web Push support via **pywebpush**
- WhiteNoise for static files

## 🚀 Run locally

```bash
python -m venv .venv

# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

The demo seed creates a local test account:

- **Username:** admin
- **Password:** admin12345

Use these credentials only in a local development environment. Change or remove demo accounts and passwords before deploying anywhere accessible to others.

## 🔐 Production checklist

Before deployment:

1. Set a long, unique **DJANGO_SECRET_KEY**.
2. Set **DJANGO_DEBUG=False**.
3. Configure **DJANGO_ALLOWED_HOSTS** for your real domain.
4. Replace all demo credentials.
5. Configure your own VAPID key pair before enabling Web Push. The private key should never be committed to the repository.

---

<p align="center"><sub>Designed for the workflows of a programming academy.</sub></p>