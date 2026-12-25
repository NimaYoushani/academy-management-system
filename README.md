# Academy Management System

A Persian (RTL) web platform for running a programming academy, with separate panels for admins, teachers and mentors.

![Admin dashboard](docs/dashboard.png)

**Stack:** Django, SQLite, server-rendered templates, PWA with Web Push, Jalali calendar

## Features
- Students, courses, classes, scheduling and attendance
- Evaluation forms, mentor reports and report cards
- Equipment inventory, announcements, approval drafts
- Audit log, global search, JSON backup and restore

## Run locally with demo data
```bash
python -m venv .venv && .venv\Scripts\activate      # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo      # demo login: admin / admin12345
python manage.py runserver
```

## Deploying
Set `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`, `DJANGO_ALLOWED_HOSTS` and change all demo passwords. Web Push stays off until you generate your own VAPID key pair: save the private key as `vapid_private_key.pem` and set `VAPID_PUBLIC_KEY`.
