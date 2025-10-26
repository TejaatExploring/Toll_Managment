# Toll Plaza Management System (DB-driven: Stored Procedures & Triggers)

A Flask + MySQL web application to manage toll transactions. Operators log a complete, pre-paid transaction in one step. Business logic (vehicle upsert, fare calculation, validation, audit) lives in MySQL via Stored Procedures, Functions, and Triggers. The Flask app simply calls the procedures.

## Tech stack
- Backend: Flask (Python)
- Database: MySQL (mysql-connector-python)
- Frontend: HTML + Bootstrap 5

## Project structure
```
toll-plaza-project/
  app.py
  requirements.txt
  .env
  static/
    style.css
  templates/
    index.html        # Live Toll Entry (single operational screen)
    transactions.html # View completed transactions
    fares.html        # Manage fare rules (start plaza → destination plaza, per vehicle type)
    staff.html        # Manage staff and booth assignments
    plazas.html       # Manage plazas and booths
    layout.html       # Base template + navbar
    vehicles.html     # Deprecated (vehicle is upserted on entry)
    entry.html        # Deprecated (from old flow)
    exit.html         # Deprecated (from old flow)
```

## Features
- Single-screen, pre-paid transaction logging.
- DB-driven logic: stored procedures create/update the vehicle, compute the fare, and insert the transaction; triggers validate and audit.
- Fare rules managed in-app; updates are audited by a trigger.
- Admin pages for Plazas, Booths, Fare Rules, and Staff.
- Transactions list with filters.

## Prerequisites
- Python 3.10+
- MySQL 8.x (or compatible)

## Environment configuration (.env)
Create `.env` in the project root:
```
FLASK_RUN_HOST=127.0.0.1
FLASK_RUN_PORT=5000
FLASK_DEBUG=1
SECRET_KEY=change-me-please

DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=toll_plaza_db
```

## Database setup (schema + procedures + triggers)
This application uses advanced DB objects. Run your combined SQL script (schema, seed data, functions, procedures, triggers) in MySQL first. The script you provided creates and seeds:

Tables
- VEHICLE_TYPE, TOLL_PLAZA, TOLL_BOOTH, STAFF, VEHICLE, FARE_RULES, TOLL_TRANSACTION
- FARE_RULES_AUDIT (audit table for fare changes)

Functions
- fn_GetStartPlazaID(booth_id): returns the plaza_id for a booth
- fn_GetFare(start_plaza_id, dest_plaza_id, type_id): returns fare amount

Procedures
- sp_LogNewTransaction(plate_no, type_id, start_booth_id, destination_plaza_id, payment_mode): upserts vehicle, computes fare, inserts transaction
- sp_AddNewFareRule(start_plaza_id, dest_plaza_id, type_id, fare): safely inserts a new fare rule, preventing duplicates

Triggers
- tr_AuditFareChanges AFTER UPDATE ON FARE_RULES → writes old/new fare rows to FARE_RULES_AUDIT
- tr_ValidateFareOnInsert BEFORE INSERT ON TOLL_TRANSACTION → validates fare correctness and rule existence

Note: Ensure your MySQL user has privileges to CREATE ROUTINE, TRIGGER, and CALL procedures.

## Install and run (Windows PowerShell)
```powershell
cd C:\Users\bhanu\OneDrive\Desktop\SEM_5\DBMS\Prj\toll-plaza-project
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```
Open http://127.0.0.1:5000

## How it works (operator flow)
1. Open Live Entry (home page).
2. Enter:
   - Plate number (e.g., KA01AB1234)
   - Vehicle Type (dropdown)
   - Start Booth (optionally filter by Start Plaza)
   - Destination Plaza
   - Payment Mode (Cash / Card / UPI / FASTag)
3. Submit. The app will:
  - CALL `sp_LogNewTransaction(plate_no, type_id, start_booth_id, destination_plaza_id, payment_mode)`
  - The procedure upserts the vehicle, computes fare, and inserts the transaction
  - The validation trigger blocks invalid fares or missing rules with a database error

## Routes
- `/` (GET/POST): Live Toll Entry (pre-paid).
- `/transactions` (GET): Completed transactions with filters.
- `/fares` (GET/POST + update/delete): Manage fare rules.
- `/staff` (GET/POST + update/delete): Manage staff.
- `/plazas` (GET/POST + update/delete): Manage plazas and booths.
- `/api/booths` (GET): Query booths by `plaza_id` (for dependent dropdowns).

## Error handling
- Database errors from procedures/triggers (e.g., duplicate fare rule, invalid fare, missing rule) are surfaced to the UI as error alerts.
- If a procedure isn’t found, re-run the DB setup SQL and verify your DB_NAME and credentials in `.env`.

## Optional: returning computed values to UI
If you want to display the created `ticket_id` or computed `fare_amount` immediately after logging, you can add a final `SELECT` in `sp_LogNewTransaction` (e.g., `SELECT LAST_INSERT_ID() AS ticket_id, v_fare AS fare;`) and fetch it in Flask via `cursor.stored_results()`.

## Notes
- `vehicles.html` and the vehicles CRUD routes are not used. Vehicle details are maintained automatically during entry via upsert.
- `entry.html` and `exit.html` are deprecated legacy templates and not linked; safe to remove later.
- Ensure you’ve seeded `VEHICLE_TYPE`, `TOLL_PLAZA`, `TOLL_BOOTH`, and `FARE_RULES` for the form to be usable.

## Troubleshooting
- MySQL connection errors: verify `.env` DB settings and that MySQL is running.
- Fare rule not found / transaction blocked: add the corresponding `(start_plaza_id, destination_plaza_id, type_id)` in `FARE_RULES` or use the `/fares` page to insert via `sp_AddNewFareRule`.
- Booth dropdown empty: ensure you created booths for your plazas.
