# Attendance Management System (AMS)

A web app for managing employees, shifts, rosters and attendance. It reads fingerprint punches from a ZKTeco terminal, stores them in SQL Server, and shows who was on time and who was late.

I built it as my internship project at Expert Tech Solutions, Lahore (June to August 2026).

![Dashboard](docs/dashboard.png)

*All names and records in these screenshots are made up.*

## How it works

```mermaid
flowchart LR
    A[ZKTeco terminal] -->|TCP/IP| B[device_sync.py]
    B -->|new punches only| C[(SQL Server)]
    C -->|trigger| D[Daily report]
    C --> E[Flask web app]
    D --> E
    E --> F[Browser]
```

1. An employee scans a finger, and the terminal stores the punch with their enrolment number.
2. `device_sync.py` connects to the terminal through the manufacturer's Windows DLL and reads its log.
3. Each enrolment number is matched to an employee code. Unknown numbers are counted and reported.
4. Punches that are already saved are skipped, so the sync can run again and again.
5. A database trigger updates that day's check-in, check-out, late minutes and overtime.
6. The web app shows the result.

![Daily report with late minutes and overtime](docs/reports.png)

## Features

- Employees, departments, shifts and team rosters
- Attendance by day or employee, plus manual entries
- Daily report with late minutes and overtime, with CSV export
- Device list
- Login required on every page

## Details worth knowing

- **Reading punches another program has already read.** The terminal marks each record once it's read, so a normal request returns nothing if another client got there first. The sync asks for all records instead, and skips the ones already saved.
- **Calling a Windows DLL from Python.** The terminal's SDK has no Python version, so `device_sync.py` calls its functions directly with `ctypes`.
- **No silent data loss.** Punches from unknown enrolment numbers are counted and reported, and the terminal keeps its own copy of the log.

## Tech

Python, Flask, SQLAlchemy, SQL Server, Jinja, Tailwind CSS

## Run it

You need Windows, Python 3, SQL Server and ODBC Driver 17.

1. Install the packages:
   ```powershell
   python -m venv .venv
   .venv\Scripts\python -m pip install -r requirements.txt
   ```
2. Create a database called `AttendanceManagementSystem`, then run `schema.sql` and `triggers.sql` in it.
3. Copy `.env.example` to `.env` and fill in the database settings and a new `SECRET_KEY`.
4. Create your login, then start the app:
   ```powershell
   .venv\Scripts\python create_admin.py
   .venv\Scripts\python main.py
   ```
5. Optional: add sample data with `seed.py`.

To sync a real terminal, get `SBXPCDLL64.dll` from the ZKTeco SDK, set the `DEVICE_*` values in `.env`, and run `device_sync.py`.

## Limits

- Each sync reads one terminal.
- There are no automated tests yet.
- `main.py` starts Flask's development server, which isn't meant for production.
