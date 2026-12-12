# FleetShield

Simple safety & DOT compliance for trucking carriers: drivers, trucks, documents and expiry alerts in one place.

- **frontend/**: React + Vite + TypeScript, plain CSS. Its only runtime dependencies are `react` and `react-dom`.
- **backend/**: Python + FastAPI + SQLAlchemy + PostgreSQL

## What V1 does

| Area | Features |
|---|---|
| Accounts | Sign up creates a company and its owner. Sign in uses a JWT token. Each company only sees its own data. |
| Team | Invite people by email or a link, as **Admin**, **Editor** or **Viewer**. Change roles or remove people any time (see below) |
| Drivers | CDL number/state/expiry, medical card expiry, hire and birth dates, assigned truck, Active / Inactive / Terminated. **Hiring checklist** (signed paperwork, pre-employment drug test, Clearinghouse, MVR) with yearly Clearinghouse and MVR reminders. **Drop a CDL to fill the form** (see below) |
| Trucks | Unit, VIN, make/model/year, plate, registration, annual inspection, insurance, driver. **State permits** (IFTA decals, NY HUT, KYU, NM, Oregon, CT, CARB, PrePass) with number and expiry. **Drop a registration or IRP cab card to fill the form** (see below) |
| Import | **Upload the driver & truck spreadsheet you already keep** (Excel or CSV) and check every row before it is saved (see below) |
| Documents | **Drag & drop** one or many PDF/JPG/PNG files (max 10 MB each) anywhere on the page. Type is detected from the file name. Attach to a driver or truck, optional expiry date |
| Safety (FMCSA) | Look up any USDOT number: carrier details, MCS-150 date, operating authority and insurance on file, 24 months of roadside inspections, out-of-service rates, violations by BASIC. Inspected VINs are matched to your trucks (see below) |
| Reminders | **Daily email and Telegram message** about anything expired or expiring: 30/14/7/1 days before (you choose), on the day, then weekly while expired. Each reminder is sent once. Choose who gets them; see what the next reminder will include and the history |
| Dashboard | Counts, plus a "Needs attention" list (expired and due within 30 days) |
| Activity | Every create/update/delete/upload is logged with who and when |

### CDL scanning

In the Add/Edit driver window, **choose the license state**, then drop a photo or PDF of the CDL (front or back). The name, CDL number, state and expiry date are filled in for you to check before saving. The file can also be saved to the driver's documents.

1. **Back of the license (most accurate):** the PDF417 barcode is decoded on your server (`zxing-cpp`). Free and exact.
2. **Front of the license:** local text recognition (`rapidocr`) reads the card. It then picks values by their printed labels (`4d DLN`, `4b EXP`, `1`/`2` names…) and by the chosen state's license-number format (`app/cdl_states.py`). It also repairs common OCR mix-ups like `O`/`0`. Free, runs offline, about 3–10 s per photo depending on the CPU. The OCR models (~30 MB) are downloaded on the first start.
3. **AI (optional):** if `ANTHROPIC_API_KEY` is set in `backend/.env` and step 2 misses fields, Claude reads the card. **This sends the image to Anthropic.** Leave the key empty to keep everything local.

State formats in `app/cdl_states.py` come from public references. Check and adjust them when real cards read wrong.

The driver's address is read too: from the barcode, or from the address lines on the front.

### Registration / cab card scanning

In the Add/Edit truck window, drop a registration or IRP cab card (`app/vehicle_scan.py`). Values are found by their printed labels (PLATE, VIN, YEAR, MAKE, UNIT, EXPIRES…), whether the value is after the label, to its right, or under it.

1. **PDF from the state website:** its text is read directly. Exact and instant.
2. **VIN barcode,** if there is one on the page.
3. **Photos and scans:** local text recognition (same engine as the CDL reader).
4. **VIN check digit:** the 9th character proves the VIN was read right. A single misread character is repaired only when exactly one fix is possible. Otherwise the form says "check this VIN".
5. **Make, model and year** come from NHTSA's free VIN decoder (only the VIN is sent). Set `VIN_LOOKUP=false` to keep it offline.
6. **AI (optional),** only if `ANTHROPIC_API_KEY` is set and fields are still missing.

### Reminders (email and Telegram)

Email reminders are sent over SMTP, so any email provider works. Add the `SMTP_*` settings to `backend/.env` (examples for Gmail, Outlook, Zoho and SendGrid are in `.env.example`) and restart the backend. Then open **Reminders** in the app and click **Send test email**.

- **One message a day per company and channel,** at `REMINDER_HOUR` (default 8:00, server time). A background job in the backend checks every 5 minutes. It claims each company's daily run before sending, so two backend processes never send it twice.
- **Each reminder is sent once.** Every item goes through steps (each "days before" setting, the expiry day, then weekly for 8 weeks after). Each step is sent once per channel (table `reminder_deliveries`), so email and Telegram are tracked separately. Missed steps are caught up. A renewed item with a new expiry date starts over.
- **Recipients:** by default the account owner. You can set a list of addresses on the Reminders page.
- **Failures:** if sending fails, nothing is marked as sent on that channel. The error shows in the Reminders history, and it tries again the next day (or click **Send these now**).

#### Telegram

1. In Telegram, message **@BotFather**, send `/newbot`, pick a name and a username, and copy the token.
2. Put it in `backend/.env` as `TELEGRAM_BOT_TOKEN=...` and restart the backend.
3. In the app, open **Reminders** and click **Connect Telegram**. Then **Open in Telegram** (your own chat) or **Add to a group** (the whole safety team), and press **Start**. The page shows the chat when it's connected. Each link works once, for 30 minutes.

The backend reads the bot's messages by polling Telegram, so no public URL or webhook is needed. Run only one backend process with the token (or set `TELEGRAM_POLLING=false` on the others): Telegram lets one process poll at a time. In a chat, `/stop` disconnects it; blocking the bot or removing it from a group does too. You can also remove a chat on the Reminders page. The token is a password for the bot: keep it out of git and logs.

### Team and roles

| Role | Can |
|------|-----|
| Owner | Everything. The person who signed up; can't be removed or changed. |
| Admin | Everything: drivers, trucks, documents, the team, company profile, reminder settings. |
| Editor | Add, update and remove drivers, trucks and documents; scan CDLs and cab cards. |
| Viewer | See everything, change nothing. |

- **Inviting:** on the **Team** page, enter an email and a role. If email is set up, the invite is emailed; you always get the link too, to send by text or Telegram. A link works once, for 7 days. **New link** makes a fresh one (the old one stops working). Only a hash of the link's token is stored.
- **Joining:** the person opens the link, enters a name and password, and is signed in to your company. One email = one account = one company.
- **Rules are checked by the backend** (`require_role` in `security.py`); the frontend only hides what a role can't use. A role change applies on the next request. A removed person is signed out right away; the activity log keeps their name.
- Nobody can change their own role or remove themselves, so a company always keeps its owner.

### Import from Excel / CSV

On the Drivers page, **Import from Excel** reads a spreadsheet with one row per driver and their truck on the same row (like most carriers keep in Google Sheets: File → Download → Microsoft Excel).

- **Columns are found by their headers**, in any order: "Drivers Full Name" or "First name"/"Last name", "Hired date", "CDL Expire date", "Medical Examiner's Certificate", "DOB", "Signed paperwork", "Pre-employment Test", "Clearing House", "MVR", "Unit #", "VIN #", "Plate #", "Cab card expire date", "Annual Inspection", "NY permit", "KYU permit", "IFTA Decals", "Prepass", and so on. The preview shows how each column was read and which ones were left out.
- **Values as people type them:** dates like 07/25/2026, 5/26/2028 or #06/08/2027; a month and year ("2027-Fevral" → Feb 1, with a note); "Waiting for driver", "Signed", "Negative", "Completed", "Owner" (not needed); permits "Have"/"Not Have", a date, or a number (PrePass). "FRHT"/"VOLVO" in a Model column become the make.
- **Full names** in one column are split per row: a word ending like a surname (-ov, -ev, -ova, -eva, -enko...) is taken as the last name, so "Sultanov Gayrat" and "Farhod Nabidjanov" both come out right. You can force one order for the whole file, and the ⇄ button swaps a row (the driver form has the same button).
- **Sheets:** every sheet with driver or truck columns is read. Drivers on a sheet named "Terminated" are imported as terminated (their old trucks are not imported).
- **Nothing is saved until you click Import.** Each row shows *New* or *Update* and any problems; untick rows to skip them. Drivers are matched by CDL number or name, trucks by unit number or VIN, so importing the same file again updates instead of making copies. An update only changes the cells that have something in them.

### FMCSA lookup

The Safety page reads FMCSA's public open data from data.transportation.gov (no account or key needed):

| Data | Dataset |
|---|---|
| Carrier details (Company Census) | `az4n-8mr2` |
| Operating authority + insurance | `inys-ebih` |
| Roadside inspections (SMS, last 24 months) | `rbkj-cgst` |
| Violations on those inspections | `8mt8-2mdr` |

Results are cached in the `fmcsa_cache` table for `FMCSA_CACHE_HOURS` (12 by default). The SMS inspection files are updated about once a month, so the newest inspections can be missing for a few weeks. Without a token the portal sometimes limits requests (HTTP 429). A free Socrata app token in `SOCRATA_APP_TOKEN` raises that limit.

## Database migrations

Tables are created and changed by [Alembic](https://alembic.sqlalchemy.org) migrations in `backend/migrations/versions/`. The backend applies any new ones when it starts (`AUTO_MIGRATE=true`, the default), so usually there's nothing to run by hand. A database made before migrations existed is adopted automatically: it is marked as the baseline (`0001`) instead of being created again.

After changing `app/models.py`, create a migration and check it:

```powershell
cd backend
.venv\Scriptsctivate
alembic revision --autogenerate -m "add trailer table"   # writes migrations/versions/<date>_<id>_add_trailer_table.py
# Read the new file. Autogenerate can't tell a rename from drop+add, and new NOT NULL columns
# on tables that have rows need a server_default or a data step.
alembic upgrade head        # or just restart the backend
```

Other commands: `alembic current` (where the database is), `alembic history`, `alembic downgrade -1` (undo the last one). If the models and the database ever differ, the backend logs a warning at startup with the command to run. The tests check that the migrations build exactly the database the models describe.

## Tests

```powershell
cd backend
.\.venv\Scripts\pip install -r requirements-dev.txt   # once
.\.venv\Scripts\python -m pytest tests
```

All test data (licenses, barcodes) is made up.

## Run it locally (Windows)

### 1. Database (once)

Create an empty database named `fleetshield` in PostgreSQL. You can use pgAdmin, or run this in a terminal:

```powershell
& "C:\Program Files\PostgreSQL\18\bin\createdb.exe" -U postgres fleetshield
```

### 2. Backend

```powershell
cd backend
python -m venv .venv                    # once
.\.venv\Scripts\pip install -r requirements.txt   # once
copy .env.example .env                  # once, then edit DATABASE_URL and JWT_SECRET
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

Tables are created automatically on first start. API docs: http://localhost:8000/docs

### 3. Frontend

```powershell
cd frontend
npm install       # once
npm run dev
```

Open http://localhost:5173. Requests to `/api` are forwarded to the backend on port 8000.

## Project layout

```
backend/app/
  main.py          app setup, CORS, routers
  config.py        settings from .env
  database.py      SQLAlchemy engine/session
  models.py        tables: companies, users, invites, drivers, trucks, documents, reminders, audit_logs, ...
  schemas.py       request/response shapes (Pydantic)
  security.py      password hashing, JWT, current user, roles (require_role)
  audit.py         activity log helper
  fmcsa.py         FMCSA open-data download + safety report
  cdl_scan.py, cdl_ocr.py, cdl_states.py   CDL reading
  vehicle_scan.py  registration / cab card reading
  migrate.py       runs the database migrations at startup
  alerts.py        expiring/expired items (dashboard + reminders)
  fleet_import.py  reading a driver & truck spreadsheet (Excel/CSV)
  reminders.py, mailer.py, telegram.py   daily reminders by email (SMTP) and Telegram (Bot API)
  routers/         auth, company, drivers, trucks, documents, dashboard (+ activity), fmcsa, reminders, team, imports

backend/migrations/versions/   database migrations (Alembic), one file per change

frontend/src/
  main.tsx, App.tsx   entry + routes
  router.tsx          tiny router (no library)
  api.ts, auth.tsx    API calls and login state
  fleet.ts            checklist and permit labels
  styles.css          all styles
  components/         layout, modal, icons, expiry badge, import dialog
  pages/              Landing, AuthPages, Dashboard, Drivers, Trucks, Documents, Safety, Reminders, Team, Activity
```

## Next steps (planned)

1. SMS reminders, and reminders to drivers themselves
2. AI assistant over fleet data
