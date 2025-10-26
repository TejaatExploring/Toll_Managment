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

### Database objects: full reference and behavior

Below is a concise reference of the MySQL objects used by this app. See `dbcode.sql` in the project root for the full definitions you can run as-is.

#### Functions

- fn_GetStartPlazaID(f_booth_id INT) → INT
  - Purpose: Resolve the plaza for a given booth.
  - Logic: SELECTs the `plaza_id` from `TOLL_BOOTH` where `booth_id = f_booth_id` and returns it.
  - Returns: plaza_id (INT) if found; NULL when the booth doesn’t exist.
  - Usage: Called by procedures and triggers to derive the start plaza from a booth.

- fn_GetFare(f_start_plaza_id INT, f_destination_plaza_id INT, f_type_id INT) → DECIMAL(10,2)
  - Purpose: Look up the fare for a route and vehicle type.
  - Logic: SELECTs `fare` from `FARE_RULES` for the exact (start_plaza_id, destination_plaza_id, type_id).
  - Returns: The fare when a matching rule exists; NULL if no fare rule is defined for that combination.
  - Usage: Called by procedures and triggers for consistent fare computation.

#### Procedures

- sp_LogNewTransaction(
  IN p_plate_no VARCHAR(20),
  IN p_type_id INT,
  IN p_start_booth_id INT,
  IN p_destination_plaza_id INT,
  IN p_payment_mode VARCHAR(50)
  )
  - Purpose: One-stop, authoritative way to record a completed, pre-paid transaction.
  - Steps:
    1) Upsert vehicle: INSERT `VEHICLE(plate_no, type_id)` with ON DUPLICATE KEY UPDATE.
    2) Derive start plaza: v_start_plaza_id ← fn_GetStartPlazaID(p_start_booth_id).
    3) Compute fare: v_fare ← fn_GetFare(v_start_plaza_id, p_destination_plaza_id, p_type_id).
    4) Insert transaction: INSERT into `TOLL_TRANSACTION` with the computed fare.
       - BEFORE INSERT trigger `tr_ValidateFareOnInsert` runs here and validates correctness.
  - Error modes (surface back to Flask as errors):
    - If no matching fare rule exists: trigger raises SQLSTATE '45000' with message 'No fare rule exists for this route. Transaction blocked.'
    - If the computed fare doesn’t match `NEW.fare_amount` (defense-in-depth): trigger raises 'Invalid fare amount...'.
    - Foreign key violations (e.g., invalid booth/plaza) will also raise errors.
  - Optional: You can append a final SELECT (e.g., `SELECT LAST_INSERT_ID() AS ticket_id, v_fare AS fare;`) to return values to the app.

- sp_AddNewFareRule(
  IN p_start_plaza_id INT,
  IN p_dest_plaza_id INT,
  IN p_type_id INT,
  IN p_fare DECIMAL(10,2)
  )
  - Purpose: Safely add a new fare rule, preventing duplicates.
  - Logic:
    - COUNT(*) checks if a rule already exists for (start, destination, type).
    - If none, INSERT into `FARE_RULES`.
    - Else, SIGNAL SQLSTATE '45000' with message 'This fare rule already exists.'
  - Trigger interaction: Later updates to a rule’s `fare` are captured by `tr_AuditFareChanges`.

#### Triggers

- tr_AuditFareChanges (AFTER UPDATE ON FARE_RULES)
  - Purpose: Audit fare modifications.
  - Logic: If `OLD.fare != NEW.fare`, INSERT a row into `FARE_RULES_AUDIT` recording `rule_id`, `old_fare`, `new_fare`, `changed_by` (via `USER()`), and `changed_at`.
  - Effect: Maintains a historical ledger of fare changes for compliance and analysis.

- tr_ValidateFareOnInsert (BEFORE INSERT ON TOLL_TRANSACTION)
  - Purpose: Enforce fare integrity on transactions.
  - Logic:
    - v_start_plaza_id ← fn_GetStartPlazaID(NEW.start_booth_id)
    - v_type_id ← SELECT type_id FROM VEHICLE WHERE plate_no = NEW.plate_no
    - v_correct_fare ← fn_GetFare(v_start_plaza_id, NEW.destination_plaza_id, v_type_id)
    - If v_correct_fare IS NULL ⇒ SIGNAL 'No fare rule exists for this route. Transaction blocked.'
    - Else if NEW.fare_amount != v_correct_fare ⇒ SIGNAL 'Invalid fare amount...'
  - Effect: Even if an application attempts a wrong insert, the trigger blocks it, ensuring DB remains the source of truth.

#### Example usage (SQL)

- Log a transaction
  - CALL sp_LogNewTransaction('KA-01-AB-1234', 1, 1, 3, 'FASTag');

- Add a fare rule (via procedure)
  - CALL sp_AddNewFareRule(1, 2, 1, 50.00);
  - If the (1,2,1) rule already exists, the procedure raises an error with SQLSTATE '45000'.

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
