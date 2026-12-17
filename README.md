# BloodConnect

BloodConnect is an India-focused donor mobilisation platform. A **verified
hospital** can ask willing blood donors to come to it. Donors choose to take
part, and can stop at any time.

BloodConnect is **not** a blood inventory system and does not replace
e-RaktKosh, a licensed blood bank, or any medical professional.

> All eligibility checks, screening, compatibility testing and transfusion
> decisions belong to licensed blood-bank professionals. BloodConnect never
> labels a donor medically eligible or compatible and never confirms that a
> donation will happen.

## Project state

| Phase | Scope | Status |
|---|---|---|
| 1 | Project setup, database, authentication, roles | Done |
| 2 | Donor profile and consent | Done |
| 3 | Hospital verification and requests | Done |
| 4 | Matching and scheduler | Done (demo rule set only) |
| 5 | Acceptance and hospital handoff | Done |
| 6 | Testing, security, deployment notes | Done |

There are exactly three roles: donor, hospital and administrator. There is no
SMS, no inventory, no gamification and no AI in this project.

## Enhancement features

| Area | What is included |
|---|---|
| Awareness | Public awareness articles, admin article management, blood component education |
| Donation history | Self-reported records, hospital-verified records, totals and milestones |
| Community | Donation camps, registrations, awareness campaigns, verified hospital directory |
| Sharing | Privacy-safe shareable blood requests at `/requests/:id` |
| Map | Active request map with blood group, component and urgency filters |
| Hospital details | Donation days and times, floor, room and bed number |

Seed starter awareness content with `flask seed-awareness`.

## Technology

* Frontend: React, Vite, TypeScript, Tailwind CSS, React Router, Axios.
* Backend: Python Flask, SQLAlchemy, Flask-Migrate, PostgreSQL.
* Sessions: Flask-Session with PostgreSQL storage.
* Scheduler: one separate process. PostgreSQL is the queue.

No Celery, no Redis, no external message broker.

## Requirements

* Python 3.12 or newer.
* Node.js 20 or newer.
* PostgreSQL 16 (server must be running).

## Set up PostgreSQL

Create a role and two databases: one for the app, one for the tests.

```sql
CREATE ROLE bloodconnect LOGIN PASSWORD 'change-me';
CREATE DATABASE bloodconnect OWNER bloodconnect;
CREATE DATABASE bloodconnect_test OWNER bloodconnect;
```

Run these with `psql -U postgres`, or use pgAdmin.

## Backend setup

```bash
cd bloodconnect
cp .env.example .env          # then edit .env
```

In `.env` you must set:

* `SECRET_KEY` - generate with
  `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
* `DATABASE_URL` - your PostgreSQL URL, for example
  `postgresql+psycopg://bloodconnect:change-me@127.0.0.1:5432/bloodconnect`.
* `TEST_DATABASE_URL` - the test database. Its name must contain `test`.

Optional keys: `MATCHING_MODE`, `SCHEDULER_POLL_SECONDS`, `SMTP_*` and
`FRONTEND_ORIGIN`. See `.env.example`.

Then:

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # macOS / Linux
python -m pip install -r requirements.txt
set FLASK_APP=run.py              # Windows
# export FLASK_APP=run.py         # macOS / Linux
flask db upgrade
python run.py
```

The API answers on `http://127.0.0.1:5000`. Check it with
`http://127.0.0.1:5000/api/health`.

### Run the scheduler

The scheduler is a second process. Start it beside Flask, in its own terminal:

```bash
cd backend
python scheduler.py
```

Set `SCHEDULER_ONCE=1` to run one poll and exit, which is useful in a demo.

The scheduler claims due requests with `SELECT ... FOR UPDATE SKIP LOCKED`.
It writes the whole wave in one short transaction and sends notifications
after that transaction commits. A pending delivery survives a restart.

### Browser alerts (web push)

Browser alerts need HTTPS, or `localhost` / `127.0.0.1` during development.
Generate a key pair:

```bash
cd backend
python -m pip install pywebpush
python -c "from py_vapid import Vapid; import base64; v=Vapid(); v.generate_keys(); v.save_key('var/vapid_private.pem'); n=v.public_key.public_numbers(); print(base64.urlsafe_b64encode(b'\x04'+n.x.to_bytes(32,'big')+n.y.to_bytes(32,'big')).rstrip(b'=').decode())"
```

This writes `var/vapid_private.pem` and prints the public key. Put the public
key and the private key file in `.env`:

* `VAPID_PUBLIC_KEY` - the base64url public key.
* `VAPID_PRIVATE_KEY` - the private key PEM file path (or the PEM text).
* `VAPID_SUBJECT` - a contact address, for example `mailto:admin@example.org`.

Restart the API and the scheduler after a key change. A donor opens the donor
page, accepts the consent terms, and turns on "Browser alerts". The service
worker at `/sw.js` shows the alert, even when the tab is closed. The three
`/api/notifications/push-*` routes store and remove the subscription.

Keep the keys out of git, and use different keys for production.

### Delivery semantics

Delivery is **at-least-once**, never exactly-once. A crash after the provider
accepts a message but before PostgreSQL records `SENT` can send that message
again. A unique key on (request, donor, channel, purpose) stops duplicate
delivery **records**, and a donor is never matched twice for one request.

## Create the first administrator

There is no default administrator and no password in the code. Run:

```bash
flask create-admin
```

The command asks for the email and for the password. The password is hidden
while you type it and is stored only as an Argon2 hash. A second administrator
needs the `--force` flag.

Other administrator commands:

```bash
flask list-admins
flask suspend-user someone@example.com --reason "Reason"
flask reactivate-user someone@example.com
```

Suspension revokes every active session of that account at once, on the server.

## Frontend setup

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`.

The dev server proxies `/api` to Flask, so the browser uses one origin. That is
why the session cookie can stay `SameSite=Lax` during development.

## Run the tests

The tests need `TEST_DATABASE_URL`, and the database name must contain `test`.
The application refuses to start in test mode otherwise, so a test run cannot
wipe the development database.

```bash
cd backend
python -m pytest -q
```

The suite covers authentication and sessions, donor profile and consent,
hospital verification, requests and the status machine, matching rules, the
scheduler, responses and the handoff, notifications, the admin API and the
security headers. The application clock is injected, so no test waits for a
real interval.

## Matching: a deliberate safety gate

Matching rules are medical policy, not code decoration:

* `MATCHING_MODE=disabled` (the default): no automatic donor alert leaves the
  server. This is the production default.
* `MATCHING_MODE=demo`: a synthetic rule set for tests and the offline
  demonstration, labelled **DEMO/TEST ONLY**.

The production rule set is deliberately empty and is marked
**PENDING REVIEW BY A QUALIFIED BLOOD-BANK MEDICAL OFFICER**. Until a qualified
officer reviews and signs off the rules, the scheduler sends no donor alert and
tells the hospital that matching is off. The admin dashboard shows the current
matching state, and no production alert is sent from unreviewed configuration.

## Demo hospitals

Add 30 verified hospitals around Bengaluru with their own accounts:

```bash
cd backend
export FLASK_APP=run.py
flask seed-hospitals --count 30
```

The command asks for one password and uses it for every seeded account
(`hospital01@demo.bloodconnect.local` and so on). Each hospital gets a small
sample licence PDF, so an approved hospital never shows an empty document
list. Run it again and it skips the accounts that already exist, and it adds a
licence to any seeded hospital that has none.

## SmartQueue link (blood bank queue tokens)

SmartQueue is a small Flask app in the folder `SmartQueue` beside this one. It
runs a clinic queue with digital tokens. When both apps run, a scheduled
donation visit gets a queue token the donor can show at the blood bank.

1. Start SmartQueue on port 5001 (see `SmartQueue/README.md`):

   ```bash
   cd SmartQueue
   ENABLE_DEMO_SEEDING=1 .venv/Scripts/python.exe run.py
   ```

2. In this project's `.env`, set the link:

   ```bash
   SMARTQUEUE_URL=http://127.0.0.1:5001
   SMARTQUEUE_API_KEY=dev-smartqueue-key
   ```

   The key must match `INTEGRATION_API_KEY` in SmartQueue.

3. Restart the API. A hospital that sets the time for a visit now creates a
   token in SmartQueue. The token number appears on the hospital and donor
   visit cards ("Queue token T-0472"). Completing the visit marks the token
   `completed`. Cancelling the visit marks it `skipped`.

BloodConnect calls SmartQueue with a short timeout and ignores errors. If
SmartQueue is off or down, visits still work and show no token. To turn the
link off, leave `SMARTQUEUE_URL` empty.

## What each role can do

**Donor.** Save a profile (name, phone, blood group, date of birth, an area
label and coordinates rounded to about 1 km), record donation history, grant
or withdraw consent, switch availability and alerts, see incoming requests,
accept, decline or withdraw, read the in-app inbox, see verified hospitals
nearest first with distance, floor, room, bed and donation times, ask a
hospital for a donation time, register for donation camps, read awareness
content and browse the request map.

**Hospital.** Save details and donation timing, upload a licence document,
submit for review, see the review outcome, create a request with a requisition
slip, start a mobilisation round, adjust the acceptance target before the
first wave, see accepting donors, open a donor's contact (this is logged),
record arrival, completion or no-show, cancel a request, mark it fulfilled, see
the blood group and the donor availability of each patient, set the time and
place for a donor's donation visit, and create or cancel donation camps.

**Administrator.** Review hospitals, open their documents, approve, reject or
suspend them, watch the request overview without donor contact details, manage
awareness articles and campaigns, moderate donation camps, and read the audit
trail and matching state.

A request that reaches its acceptance target stops alerting. If a donor
withdraws later, the same round sends a new wave to new donors: same round id,
same deadline. A new round always gets a new id and a new deadline. The same
donor is never alerted twice for one request.

## API surface (main routes)

| Method | Path | Who |
|---|---|---|
| GET | `/api/health`, `/api/auth/csrf` | anyone |
| POST | `/api/auth/register`, `/api/auth/login`, `/api/auth/logout` | anyone / logged in |
| GET/PUT | `/api/donor/profile` | donor |
| POST | `/api/donor/consent`, `/api/donor/consent/withdraw` | donor |
| PATCH | `/api/donor/availability`, `/api/donor/alerts` | donor |
| PUT | `/api/donor/donation-history` | donor |
| DELETE | `/api/donor/account` | donor |
| GET | `/api/donor/requests` | donor |
| GET | `/api/donor/hospitals`, `/api/donor/visits` | donor |
| POST | `/api/donor/hospitals/:id/visits`, `/api/donor/visits/:id/cancel` | donor |
| GET | `/api/hospital/visits` | hospital |
| POST | `/api/hospital/visits/:id/schedule`, `.../complete`, `.../cancel` | hospital |
| POST | `/api/donor/requests/:id/accept`, `.../decline`, `.../withdraw` | donor |
| GET/PUT | `/api/hospital/profile` | hospital |
| POST | `/api/hospital/documents`, `/api/hospital/submit-verification` | hospital |
| GET/POST | `/api/hospital/requests` | hospital |
| GET | `/api/hospital/requests/:id` | hospital |
| POST | `/api/hospital/requests/:id/rounds`, `.../cancel`, `.../fulfil`, `.../target` | hospital |
| POST | `/api/hospital/requests/:id/donors/:donorId/contact` | hospital |
| POST | `/api/hospital/requests/:id/donors/:donorId/outcome`, `.../did-not-arrive` | hospital |
| GET | `/api/awareness/articles`, `/api/awareness/articles/:slug` | anyone |
| GET | `/api/community/camps`, `/api/community/campaigns`, `/api/community/hospitals` | anyone |
| GET | `/api/community/requests/shareable`, `/api/community/requests/:id` | anyone |
| GET | `/api/community/request-map` | anyone (privacy-safe fields only) |
| POST/DELETE | `/api/donor/camps/:id/register` | donor |
| POST/DELETE | `/api/donor/donation-records`, `/api/donor/donation-records/:id` | donor |
| GET/POST/PUT/PATCH/DELETE | `/api/hospital/camps`, `/api/hospital/camps/:id` | hospital |
| GET/POST/PUT | `/api/admin/awareness/articles`, `/api/admin/campaigns` | admin |
| GET | `/api/notifications`, `/api/notifications/push-key` | logged in |
| POST | `/api/notifications/:id/read`, `/api/notifications/read-all` | logged in |
| GET | `/api/admin/hospitals`, `/api/admin/requests`, `/api/admin/audit-logs`, `/api/admin/matching` | admin |
| POST | `/api/admin/hospitals/:id/approve`, `.../reject`, `.../suspend` | admin |
| POST | `/api/admin/users/:id/suspend` | admin |

## Security choices

**Sessions.** Login data is stored in PostgreSQL in the `sessions` table. The
browser receives only a random session id in an HTTP-only cookie. JavaScript
cannot read it. No token is stored in `localStorage`.

**Revocation.** Each account has a `session_version` number. A session copies
that number at login. Every request compares the two. Suspension, "log out
everywhere" or account deletion increases the number, so older sessions stop
working on their very next request.

**CSRF.** Every write request must send the session-bound token in the
`X-CSRFToken` header. Requests without it get `400 csrf_failed`.

**Roles.** Each blueprint has one central guard. A role cannot reach another
role's routes by hiding or editing a button in the browser.

**Documents.** Hospital licences and requisition slips live in a private
folder with random file names. Every download checks the caller's role and
ownership and writes an audit entry.

**Passwords.** Argon2id hashes, a minimum length, a letter, a number and a
short blocklist of common passwords. Login failures give the same message for
an unknown email and a wrong password.

## Privacy choices

* No Aadhaar field and no exact home address field exist.
* Donor coordinates are stored rounded to about 1 km.
* Alerts never contain the patient's name, only a hospital reference.
* There is no endpoint that lists donors and no public donor directory.
* A hospital sees a donor's name and phone only after that donor accepts, and
  each contact reveal is logged.
* Deleting a donor account anonymises the profile and revokes the session.
  Operational history stays for audit, without personal details.
* The public request map shows approved hospital locations rounded to about
  1 km and active request details only. It never shows patient references,
  requisition files, donor contacts or exact donor locations.
* Public request pages show hospital and request details only, never patient
  or donor information.

## Known limitations

* The project is **not** claimed to be compliant with India's DPDP framework.
  Data-protection obligations need legal and institutional review. Items that
  need that review: notice language and consent records, data-retention
  periods, grievance-officer details, cross-border storage, breach reporting
  and a formal data-processing agreement with each hospital.
* Email addresses are not verified yet, and there is no password reset flow.
* The in-memory rate-limit store is per process. A multi-worker production
  deployment needs a shared store.
* Browser alerts need VAPID keys and a browser that allows notifications. The
  service worker is not cached, so it does not run offline.
* Delivery is at-least-once, as described above.
* No production donor alert can be sent until a medical officer reviews the
  matching rules.

## Deploying and backing up (outline)

1. Run PostgreSQL with a strong password and TLS. Use a separate database and a
   separate role for tests.
2. Set `FLASK_ENV=production`, `SESSION_COOKIE_SECURE=true` and
   `SESSION_COOKIE_SAMESITE=Lax` (or `None` with HTTPS for a cross-site split).
   Serve over HTTPS only.
3. Build the frontend (`npm run build`) and serve `frontend/dist` from a static
   server that proxies `/api` to Flask on the same site.
4. Run `flask db upgrade` before starting the API.
5. Run exactly one scheduler process. More than one is safe for correctness
   thanks to `SKIP LOCKED`, but one is enough.
6. Back up the database daily with `pg_dump`, keep the upload folder
   (`UPLOAD_DIR`) in the same backup set, and test a restore.
7. Keep `SECRET_KEY` and database credentials outside the repository, and
   rotate them if they leak.

## Notes for the demonstration

Set `MATCHING_MODE=demo` to show alerts with the labelled synthetic rules.
Never commit the `.env` file, and never use a production secret in a
screenshot.
