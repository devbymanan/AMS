# Attendance Management System (AMS)

A web app for managing employees, shifts, rosters and attendance. It takes fingerprint punches from ZKTeco's ZKBioTime software, stores them in its own SQL Server database, and shows who was on time and who was late.

I built it as my internship project at Expert Tech Solutions, Lahore (June to August 2026).

![Dashboard](docs/dashboard.png)

*All names and records in these screenshots are made up.*

## How it works

```mermaid
flowchart LR
    A[ZKTeco terminal] --> B[(ZKBioTime database)]
    B -->|new punches| C[RawTransactions]
    subgraph AMS database
        C -->|trigger 1| D[Attendance]
        D -->|trigger 2| E[Daily report]
    end
    D --> F[Flask web app]
    E --> F
```

1. An employee scans a finger, and ZKBioTime (ZKTeco's own software) saves the punch in its database.
2. New punches are copied into the `RawTransactions` table in the AMS database.
3. The first trigger copies each one into `Attendance`, if the employee exists in AMS and the punch isn't already there.
4. The second trigger updates that day's check-in, check-out, late minutes and overtime.
5. The web app reads only from the AMS database, so it never touches ZKBioTime's.

![Daily report with late minutes and overtime](docs/reports.png)

## Features

- Employees, departments, shifts and team rosters
- Attendance by day or employee, plus manual entries
- Daily report with late minutes and overtime, with CSV export
- Device list
- Login required on every page

## Details worth knowing

- **The database does the work.** Triggers run as part of saving a punch, so the report is up to date without a scheduled job.
- **No duplicates.** Each punch keeps its ZKBioTime transaction ID, and a punch whose ID is already saved is skipped.
- **An optional direct route.** `device_sync.py` reads a terminal over TCP/IP without ZKBioTime, by calling the manufacturer's Windows DLL through `ctypes`. It has been tested with simulated punches, not yet on a real terminal.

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

To use the direct route, get `SBXPCDLL64.dll` from the ZKTeco SDK, set the `DEVICE_*` values in `.env`, and run `device_sync.py`.

## Limits

- The step that copies punches from ZKBioTime into `RawTransactions` isn't in this repository, so a new setup needs its own.
- The triggers skip punches from employees who aren't in AMS. Those stay in `RawTransactions`.
- `device_sync.py` reads one terminal per run.
- There are no automated tests yet.
- `main.py` starts Flask's development server, which isn't meant for production.
