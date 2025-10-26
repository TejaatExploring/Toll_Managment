# Toll Plaza Management System (Pre-Paid, Point-to-Point)

A Flask + MySQL web application to manage toll transactions. Operators log a complete, pre-paid transaction in one step. Fare is calculated immediately from Start Plaza → Destination Plaza based on vehicle type.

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
- Vehicle upsert: operator selects the vehicle type; backend inserts or updates `VEHICLE` automatically.
- Fare calculation from `FARE_RULES (start_plaza_id, destination_plaza_id, type_id)`.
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

## Database schema (DDL)
This app expects the following tables. Create the database and tables before running:

```sql
CREATE DATABASE IF NOT EXISTS toll_plaza_db;
USE toll_plaza_db;

CREATE TABLE IF NOT EXISTS VEHICLE_TYPE (
    type_id INT PRIMARY KEY AUTO_INCREMENT,
    type_name VARCHAR(50) NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS TOLL_PLAZA (
    plaza_id INT PRIMARY KEY AUTO_INCREMENT,
    name VARCHAR(100) NOT NULL,
    location VARCHAR(255) NOT NULL
);

CREATE TABLE IF NOT EXISTS TOLL_BOOTH (
    booth_id INT PRIMARY KEY AUTO_INCREMENT,
    booth_no INT NOT NULL,
    plaza_id INT NOT NULL,
    CONSTRAINT fk_plaza FOREIGN KEY (plaza_id)
        REFERENCES TOLL_PLAZA(plaza_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS VEHICLE (
    plate_no VARCHAR(20) PRIMARY KEY,
    type_id INT NOT NULL,
    CONSTRAINT fk_vehicle_type FOREIGN KEY (type_id)
        REFERENCES VEHICLE_TYPE(type_id) ON DELETE RESTRICT
);

CREATE TABLE IF NOT EXISTS FARE_RULES (
    rule_id INT PRIMARY KEY AUTO_INCREMENT,
    start_plaza_id INT NOT NULL,
    destination_plaza_id INT NOT NULL,
    type_id INT NOT NULL,
    fare DECIMAL(10, 2) NOT NULL,
    CONSTRAINT fk_fare_start_plaza FOREIGN KEY (start_plaza_id)
        REFERENCES TOLL_PLAZA(plaza_id) ON DELETE CASCADE,
    CONSTRAINT fk_fare_dest_plaza FOREIGN KEY (destination_plaza_id)
        REFERENCES TOLL_PLAZA(plaza_id) ON DELETE CASCADE,
    CONSTRAINT fk_fare_vehicle_type FOREIGN KEY (type_id)
        REFERENCES VEHICLE_TYPE(type_id) ON DELETE CASCADE,
    CONSTRAINT uq_fare UNIQUE (start_plaza_id, destination_plaza_id, type_id)
);

CREATE TABLE IF NOT EXISTS TOLL_TRANSACTION (
    ticket_id INT PRIMARY KEY AUTO_INCREMENT,
    plate_no VARCHAR(20) NOT NULL,
    entry_time DATETIME NOT NULL,
    start_booth_id INT NOT NULL,
    destination_plaza_id INT NOT NULL,
    payment_mode VARCHAR(50) NOT NULL,
    fare_amount DECIMAL(10, 2) NOT NULL,
    CONSTRAINT fk_trans_vehicle FOREIGN KEY (plate_no)
        REFERENCES VEHICLE(plate_no) ON DELETE RESTRICT,
    CONSTRAINT fk_trans_start_booth FOREIGN KEY (start_booth_id)
        REFERENCES TOLL_BOOTH(booth_id) ON DELETE CASCADE,
    CONSTRAINT fk_trans_dest_plaza FOREIGN KEY (destination_plaza_id)
        REFERENCES TOLL_PLAZA(plaza_id) ON DELETE RESTRICT
);
```

### Quick seed (optional)
Insert a few types, plazas, booths, and fare rules for testing:
```sql
INSERT INTO VEHICLE_TYPE (type_name) VALUES ("Car"), ("Bus"), ("Truck")
  ON DUPLICATE KEY UPDATE type_name=VALUES(type_name);

INSERT INTO TOLL_PLAZA (name, location) VALUES
  ("Alpha Plaza", "City A"),
  ("Bravo Plaza", "City B"),
  ("Charlie Plaza", "City C");

-- Booths: 2 per plaza
INSERT INTO TOLL_BOOTH (booth_no, plaza_id) VALUES
  (1, 1), (2, 1),
  (1, 2), (2, 2),
  (1, 3), (2, 3);

-- Fare rules: Alpha->Bravo for Car/Bus/Truck (example)
INSERT INTO FARE_RULES (start_plaza_id, destination_plaza_id, type_id, fare) VALUES
  (1, 2, 1, 120.00),
  (1, 2, 2, 180.00),
  (1, 2, 3, 250.00)
ON DUPLICATE KEY UPDATE fare=VALUES(fare);
```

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
   - Upsert the vehicle into `VEHICLE(plate_no, type_id)`.
   - Compute fare from `FARE_RULES`.
   - Insert a completed `TOLL_TRANSACTION` row.

## Routes
- `/` (GET/POST): Live Toll Entry (pre-paid).
- `/transactions` (GET): Completed transactions with filters.
- `/fares` (GET/POST + update/delete): Manage fare rules.
- `/staff` (GET/POST + update/delete): Manage staff.
- `/plazas` (GET/POST + update/delete): Manage plazas and booths.
- `/api/booths` (GET): Query booths by `plaza_id` (for dependent dropdowns).

## Notes
- `vehicles.html` and the vehicles CRUD routes are not used. Vehicle details are maintained automatically during entry via upsert.
- `entry.html` and `exit.html` are deprecated legacy templates and not linked; safe to remove later.
- Ensure you’ve seeded `VEHICLE_TYPE`, `TOLL_PLAZA`, `TOLL_BOOTH`, and `FARE_RULES` for the form to be usable.

## Troubleshooting
- MySQL connection errors: verify `.env` DB settings and that MySQL is running.
- Fare rule not found: add the corresponding `(start_plaza_id, destination_plaza_id, type_id)` in `FARE_RULES`.
- Booth dropdown empty: ensure you created booths for your plazas.
