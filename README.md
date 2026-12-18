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
| 1 | Project setup, database, authentication, roles | Implemented |
| 2 | Donor profile and consent | Implemented; retention policy needs product-owner/legal review |
| 3 | Hospital verification and requests | Implemented; administrator document review only, no automated licence validation |
| 4 | Matching and scheduler | Scheduler implemented; automatic matching is disabled by default and the rule set is demo-only |
| 5 | Acceptance and hospital handoff | Implemented |
| 6 | Testing, security, deployment notes | Implemented for the documented scope; production hardening and legal/medical review still open |

No phase is claimed as clinically approved or production-ready without that
review. There are exactly three roles: donor, hospital and administrator. There
is no SMS, no inventory, no gamification and no AI in this project.

## Enhancement features

| Area | What is included |
|---|---|
| Awareness | Purpose, donor and hospital how-it-works flows, general visit preparation, medical-boundary reminders, published awareness articles and admin article management |
| Donation history | Self-reported records, hospital-verified records, totals and milestones |
| Community | Guidelines, participation paths, aggregate non-identifying activity counts, donation camps, registrations, awareness campaigns, verified hospital directory, shareable requests and verification/reporting guidance |
| Components | Blood component education and published component articles |
| Sharing | Privacy-safe shareable blood requests at `/requests/:id` |
| Map | Approximate self-contained hospital/request map with blood group, component and urgency filters, legend, accessible list view and optional user-initiated distance |
| Hospital details | Donation days and times, floor, room and bed number |
| Reusable UI | Shared section headings, process steps, hospital cards and map legend; existing Alert, EmptyState, Skeleton and StatCard components are reused |

Seed starter awareness content with `flask seed-awareness`.

## Technology

* Frontend: React, Vite, TypeScript, Tailwind CSS, React Router, Axios.
* Backend: Python Flask, SQLAlchemy, Flask-Migrate, PostgreSQL.
* Sessions: Flask-Session with PostgreSQL storage.
* Scheduler: one separate process. PostgreSQL is the queue.

No Celery and no external message broker. Production rate limiting needs a
shared store such as Redis; development and tests can use in-memory storage.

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

For the application you must set:

* `SECRET_KEY` - generate with
  `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
* `DATABASE_URL` - your PostgreSQL URL, for example
  `postgresql+psycopg://bloodconnect:change-me@127.0.0.1:5432/bloodconnect`.

For tests set `TEST_DATABASE_URL` to a dedicated test database whose name
contains `test`; tests do not need `SECRET_KEY` or `DATABASE_URL`.

Tests need only `TEST_DATABASE_URL` (below). Optional keys include
`MATCHING_MODE`, `SCHEDULER_POLL_SECONDS`, `DELIVERY_MAX_ATTEMPTS`, `SMTP_*`,
`VAPID_*`, `SMARTQUEUE_*`, `INTEGRATION_API_KEY` and `FRONTEND_ORIGIN`. See
`.env.example` for placeholders and explanations.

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

### Delivery semantics and failures

Delivery is **at-least-once**, never exactly-once. A crash after the provider
accepts a message but before PostgreSQL records `SENT` can send that message
again. A unique key on (request, donor, channel, purpose) stops duplicate
delivery **records**, and a donor is never matched twice for one request.

Email and web push use bounded retries (`DELIVERY_MAX_ATTEMPTS`, capped at 10)
only for temporary failures such as timeouts, network errors and HTTP 429/5xx.
Permanent failures - missing SMTP/VAPID credentials, authentication failures,
rejected recipients and expired push subscriptions (404/410) - are marked
`FAILED` immediately. Delivery rows store short safe codes such as
`email_not_configured` or `push_subscription_invalid`, never raw provider
errors or credentials. A disabled optional integration needs no credentials.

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

The testing app is self-contained: tests do not read the development or
production `SECRET_KEY` or `DATABASE_URL`. Tests need only a dedicated
PostgreSQL `TEST_DATABASE_URL` whose database name contains `test` (for example
`bloodconnect_test`). The app refuses to start in test mode when that setting
is missing, when the name has no `test`, or when it points at the same database
as `DATABASE_URL`. This guard stops a test run from wiping real data.

A new contributor can run tests from a clean checkout with:

```bash
# Create the test role/database once (see PostgreSQL setup above).
cd bloodconnect/backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
set TEST_DATABASE_URL=postgresql+psycopg://bloodconnect:change-me@127.0.0.1:5432/bloodconnect_test
# macOS/Linux: export TEST_DATABASE_URL=...
python -m pytest -q
```

Set `TEST_DATABASE_URL` in `.env` or the shell environment. `SECRET_KEY` and
`DATABASE_URL` are not required for the test configuration. Tests never call
real SmartQueue, email or web-push services; those calls are mocked or stubbed.

The suite covers authentication and sessions, donor profile and consent,
account deletion and retention, hospital verification, upload safety, requests
and the status machine, matching rules, the scheduler, responses and the
handoff, notifications and external-service failures, the admin API and the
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

To try the blood-request flow, add two approved demo hospitals with sample
stock in one command:

```bash
flask seed-demo-hospitals --password 'DemoHospital#2026'
```

It creates `demo.hospital@bloodconnect.local` (requester) and
`demo.supplier@bloodconnect.local` (supplier). The requester starts with 1 unit
of O+; the supplier starts with O+ 12, A+ 5 and B+ 3. If the accounts already
exist, the command keeps them and fills any missing stock rows.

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

3. Restart the API. A donor booking (or a hospital that sets the time) creates
   a token in SmartQueue. The token number appears on the hospital and donor
   visit cards ("Queue token T-0472"). The cards also read the live token state
   and show a short label such as "Waiting · Position 3" or "Now called".
   Completing the visit marks the token `completed`. Cancelling the visit from
   either side marks it `skipped`.

BloodConnect calls SmartQueue with a short timeout and bounded retries for
temporary failures (timeouts, network errors, HTTP 429/5xx and invalid
responses). Permanent client errors are not retried. Calls are idempotent
because the visit id is the external reference, so a retry reuses the same
token. If SmartQueue is off, has no API key, or is down, visits still work and
show no token. Logs never include the API key, donor details or payload. To
turn the link off, leave `SMARTQUEUE_URL` empty (no key needed then).

## What each role can do

**Donor.** Save a profile (name, phone, blood group, date of birth, an area
label and coordinates rounded to about 1 km), record donation history, grant
or withdraw consent, switch availability and alerts, see incoming requests,
accept, decline or withdraw, read the in-app inbox, see verified hospitals
nearest first with distance, floor, room, bed and donation times, book a
donation appointment by choosing a hospital, a future date and time (with an
optional note), add a booked appointment to their phone calendar (`.ics`
file), cancel an open appointment, register for donation camps, add a camp to
their calendar, read awareness content and browse the request map. The donor
also sees the queue token and its live state when SmartQueue is on.

**Hospital.** Save details and donation timing, upload a licence document,
submit for review, see the review outcome, create a request with a requisition
slip, start a mobilisation round, adjust the acceptance target before the
first wave, see accepting donors, open a donor's contact (this is logged),
record arrival, completion or no-show, cancel a request, mark it fulfilled, see
the blood group and the donor availability of each patient, set the time and
place for a donor's donation visit, create or cancel donation camps, update
their own blood availability, see other approved hospitals' blood availability,
and request blood units from them. A blood group chip with units opens the
request page with that group already selected. A request stays pending until
the supplying hospital approves or rejects it. The requesting hospital can
cancel its own request while it is pending. Approval moves the units between
the two recorded stock figures; rejection and cancellation change no stock.
Request lists can be filtered by status (All, Pending, Approved, Rejected,
Cancelled).

**Administrator.** Review hospitals, open their documents, approve, reject or
suspend them, watch the request overview without donor contact details, manage
awareness articles and campaigns, moderate donation camps, and read the audit
trail and matching state. The administrator also combines the hospital and
supplier desk in one account: open the hospital workspace to set its blood
availability, see other approved hospitals' stock, request blood from them,
and approve or reject incoming requests. Its hospital record is created
approved with the name "Administrator".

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
| GET | `/api/community/overview` | anyone (aggregate counts only) |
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
folder with random file names. Uploads are checked for size, allowed
extension, declared MIME type, file signature and basic format integrity
(PDF `startxref`/`%%EOF`, PNG `IHDR`/`IEND`, JPEG end marker). Original file
names are display-only and sanitised; path traversal names are never used on
disk. A failed write or database commit removes the stored file so no orphan
is left. Every download checks the caller's role and ownership and writes an
audit entry.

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
* Deleting a donor account follows the documented deletion/anonymisation
  policy below. Sessions are revoked and the account cannot log in again.
* The public request map shows approved hospital locations rounded to about
  1 km and active request details only. It never shows patient references,
  requisition files, donor contacts or exact donor locations. The optional
  distance feature uses browser location only after the user chooses it; the
  coordinates stay in the browser and are not sent to the API.
* The community overview returns aggregate counts only. It contains no donor,
  patient, contact or medical details. There is no public chat, social feed or
  public reporting form in this version.
* Public request pages show hospital and request details only, never patient
  or donor information.

## Deletion and anonymisation policy

This policy is implemented by `DELETE /api/donor/account` after password
re-verification. It is a product/engineering policy, not a legal determination.

**Removed or stopped immediately**
* Login access: password verifier replaced with an unusable marker, status set
to `DELETED`, sessions revoked, email replaced with a non-routable
`deleted-<uuid>@invalid.local` address and last-login data cleared.
* Direct identifiers in the donor profile (name, phone, email, date of birth,
blood group, rounded location, last donation date, consent history).
* Push subscriptions, the donor's own notifications, camp registrations,
self-reported donation records and free-text notes on retained records.
* Pending/processing notification deliveries are marked `EXPIRED`; open visits
are cancelled and their queue tokens closed/cleared; open alerts become
`DECLINED`; open acceptances/contacted responses become `WITHDRAWN` so the
request can remobilise. The hospital is notified that a donor withdrew.
* The donor's name is redacted from in-app notifications already sent to other
users. Messages already delivered by email or browser push cannot be recalled.

**Retained as pseudonymous operational/audit history**
* The donor profile row remains as `"Deleted donor"` with no direct identifiers,
so foreign keys in retained records remain valid.
* Verified donation records (without notes), request history, matches,
responses, outcomes (without notes), contact-access logs and audit logs stay
linked to the pseudonymous donor id.
* These records are needed for request safety/audit and to explain prior
contact disclosures. The account holder's legal name and phone are no longer
available through the app.

**Product-owner decisions still needed**
* A retention period for pseudonymous audit/history rows and a process to purge
or further anonymise them after that period.
* Whether verified donation history should be purged on deletion or kept longer
for hospital audit, and whether delegating/legal-hold exceptions apply.
* The final privacy notice wording and lawful basis (this code does not invent
legal requirements or claim DPDP compliance).

## Feature status and remaining work

| Feature | Status | Notes |
|---|---|---|
| Donor accounts, profiles, consent, deletion | Implemented | Retention periods need product-owner/legal sign-off |
| Awareness and components education | Implemented | General non-medical content; no individualized eligibility or compatibility advice |
| Community, camps, campaigns and shareable requests | Implemented | No public chat/social feed and no public reporting form; hospital approval is admin-reviewed only |
| Community aggregate overview | Implemented | Counts computed from real deployment data only; no donor, patient or contact details |
| Map | Implemented | Approximate SVG diagram plus accessible list view; no external tile provider or API key; optional distance is client-side and user-initiated |
| Hospital verification and requests | Implemented | Documents are admin-reviewed; no automated licence validation |
| Automatic matching | Disabled by default; demo rule set only | Production startup requires `MATCHING_MODE=disabled`; not medically approved |
| Acceptance, handoff, outcomes | Implemented | Contact reveal is logged; no clinical eligibility decision |
| Donation history | Implemented | Donation records are self-reported or hospital-marked, not a medical record |
| In-app notifications | Implemented | Durable inbox |
| Email and web push | Optional | Require SMTP or VAPID credentials; disabled without them |
| SmartQueue link | Optional/demo | Best-effort queue tokens; not required for visits |
| SMS and inventory management | Not implemented | Out of scope; use e-RaktKosh/blood-bank systems for inventory |
| Password reset and email verification | Not implemented | Remaining work |
| DPDP/legal compliance and clinical approval | Not established | Needs legal, institutional and qualified medical review |

## Known limitations

* The project is **not** claimed to be compliant with India's DPDP framework.
  Data-protection obligations need legal and institutional review. Items that
  need that review: notice language and consent records, data-retention
  periods, grievance-officer details, cross-border storage, breach reporting
  and a formal data-processing agreement with each hospital.
* Email addresses are not verified yet, and there is no password reset flow.
* Production refuses in-memory rate-limit storage because each worker keeps
  its own counts. Multi-worker deployment needs Redis or another supported
  shared store.
* Browser alerts need VAPID keys and a browser that allows notifications. The
  service worker is not cached, so it does not run offline.
* Delivery is at-least-once, as described above.
* No production donor alert can be sent until a medical officer reviews the
  matching rules.
* This application is not a clinical decision system and is not medically
  approved for donor eligibility, compatibility or inventory decisions.
* There is no public reporting form, moderation queue or public messaging in
  this version. Reporting guidance tells users to contact the hospital or the
  deployment administrator directly. An in-app reporting and moderation
  workflow needs a product-owner decision and an abuse-handling process.
* The map is a self-contained approximate diagram with no external tile
  provider or API key. If a tile provider is added later, configure it
  server-side, never expose a private key in the frontend bundle, and keep the
  list view as a graceful fallback when map tiles are unavailable.
* Existing seeded awareness articles are content rows, not medically reviewed
  guidance. An administrator should review any edited or newly seeded article
  content before publishing.

## Production deployment and operations

### 1. Server and database setup

* Run PostgreSQL 16 with TLS, a dedicated application role/database and a
  separate role/database for tests. Keep the test database off production.
* Serve the site over HTTPS only (reverse proxy or managed load balancer). Use
  a production WSGI server (for example Gunicorn on Linux or Waitress on
  Windows); do not expose Flask's development server. Multiple API workers are
  supported, but rate limiting then requires shared storage.
* Build the frontend with `npm run build` and serve `frontend/dist` on the same
  site as the API, proxying `/api` to the WSGI server. If the frontend is on a
  different site, set `FRONTEND_ORIGIN` to that exact https origin and use
  `SESSION_COOKIE_SAMESITE=None` with `SESSION_COOKIE_SECURE=true`.
* Create a private, persistent upload directory (`UPLOAD_DIR`) with permissions
  limited to the API user. Back it up with the database.

### 2. Environment configuration

Set `FLASK_ENV=production` and copy placeholders from `.env.example` into your
secret manager or server environment. At startup the app fails for unsafe or
missing settings, including:

* weak/placeholder `SECRET_KEY` (at least 32 random characters);
* missing or non-PostgreSQL `DATABASE_URL`, or placeholder password;
* `SESSION_COOKIE_SECURE=false`, invalid `SESSION_COOKIE_SAMESITE`, or a
  non-https/wildcard `FRONTEND_ORIGIN`;
* `RATELIMIT_STORAGE_URI` using `memory://` instead of a shared store such as
  `redis://` or `rediss://` (install the matching Python client, e.g. `redis`);
* `MATCHING_MODE` other than `disabled`;
* `DELIVERY_MAX_ATTEMPTS` outside 1-10;
* enabled SmartQueue without a strong `SMARTQUEUE_API_KEY`, weak
  `INTEGRATION_API_KEY`, SMTP with missing sender/auth password, or only one
  VAPID key / a missing VAPID key file.

Optional integrations stay disabled when their URL/host/keys are empty and need
no credentials. Never put secrets in `.env.example`, the repository or logs.

### 3. Database migrations and scheduler

1. Back up the database before upgrading.
2. Run `flask db upgrade` from `backend/` with `FLASK_APP=run.py`.
3. Run the API under the production WSGI server.
4. Run exactly one scheduler process (`python scheduler.py`) as a managed
   service. Multiple schedulers are safe for correctness because of
   `SELECT ... FOR UPDATE SKIP LOCKED`, but one is enough. Set
   `SCHEDULER_POLL_SECONDS` appropriately and monitor its logs.

No schema migration is required for the reliability changes in this batch;
the existing tables already support the deletion policy and delivery statuses.

### 4. Health checks and monitoring

* `GET /api/health` returns `200 {"status":"ok","database":"ok"}` when the
  app can query PostgreSQL, and `503` with `degraded` otherwise. Use it for the
  load-balancer/readiness probe; it does not expose secrets.
* Monitor API 5xx responses, scheduler errors, `notification_deliveries` rows
  in `PENDING`/`FAILED` with `attempts`/`last_error`, disk space for
  `UPLOAD_DIR`, and database connection health.
* Confirm the scheduler is running: due requests should move through
  `OPEN -> ALERTING` and deliveries should leave `PENDING` when channels work.

### 5. Backups and restore

1. Back up the database daily with `pg_dump` (or managed snapshots) and keep
   `UPLOAD_DIR` in the same encrypted backup set. Retain backups for a period
   agreed with the product owner, subject to legal/privacy review.
2. Also back up the deployment environment/secrets through your secret manager
   (not in the same plain file as database dumps).
3. Test restore regularly in an isolated environment:
   * stop API and scheduler writes;
   * restore the database dump into a fresh database with the application role;
   * restore `UPLOAD_DIR` files to the configured path with correct ownership;
   * point a staging app at the restored data, run `flask db upgrade` if the
     dump is older than the code, start the API and check `/api/health` plus
     login/download of a known document;
   * confirm counts and recent audit rows before switching traffic back.
4. Never restore a production dump into the test database used by automated
   tests.

### 6. Secret management and rotation

* Keep `SECRET_KEY`, `DATABASE_URL`, SMTP, VAPID, SmartQueue and
  `INTEGRATION_API_KEY` values in a secret manager or restricted environment
  file; exclude `.env`, keys and uploads from git. `.env.example` contains
  placeholders only.
* Restrict file permissions and access to deployment roles. Do not log secrets,
  raw provider errors, donor payloads or credentials.
* Rotate `SECRET_KEY` after a suspected leak: changing it invalidates signed
  state and sessions; users must sign in again. Rotate database/SMTP/VAPID/
  SmartQueue credentials by updating the secret store and restarting API and
  scheduler processes together. Revoke old integration keys in SmartQueue when
  rotating `INTEGRATION_API_KEY`.
* Rotate keys with different values for development, staging and production.


## Notes for the demonstration

Set `MATCHING_MODE=demo` to show alerts with the labelled synthetic rules.
Never commit the `.env` file, and never use a production secret in a
screenshot.
