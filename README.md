# PrintShop — Flask Starter

Small-scale printing business management app (Flask + psycopg2 + PostgreSQL + Bootstrap).
Roles: Business Owner, Worker, Customer. Manual M-Pesa confirmation, FIFO production queue with live ETA.

## Quick start

```bash
# 1. Python env
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. PostgreSQL (local)
createdb printshop
psql printshop < schema.sql

# 3. Configure
cp .env.example .env
# edit DATABASE_URL, SECRET_KEY, SMTP_* for password reset emails

# 4. Run
flask --app app run --debug
# open http://127.0.0.1:5000
```

## First-time setup
1. Register at `/auth/register/owner` — upload KRA PIN, Owner ID, Business Name, Location.
2. Log in as owner. From the dashboard:
   - Create services & prices (Owner → Services)
   - Create workers (Owner → Staff)
3. Customers register at `/auth/register/customer` and place orders.

## Roles
- **Owner**: full admin — services/prices, staff CRUD, customer list, ledger, M-Pesa approvals, daily overview.
- **Worker**: production queue only — update status (Pending → In Progress → Completed).
- **Customer**: place orders (Full Service or Printing Only), upload design, track live ETA.

## M-Pesa manual flow
1. Customer places order → status `awaiting_payment`.
2. Customer pays to Paybill/Till offline, enters M-Pesa confirmation code in their order.
3. Owner sees pending code in **Ledger**, clicks **Approve** → order moves to FIFO queue (`in_queue`).
4. Workers pick it up → `in_progress` → `completed`.

## FIFO queue & ETA
- Orders in queue ordered by `approved_at ASC`.
- ETA for an order = sum of `estimated_minutes` of all `in_queue`/`in_progress` orders ahead of it + its own time.
- `estimated_minutes` = `service.base_minutes_per_item × quantity`.
- Frontend polls `/api/queue/eta/<order_id>` every 30s for live updates.

## Deploy
Works on Render, Railway, Fly.io. Set env vars, attach managed Postgres, point `gunicorn app:app`.

## Security notes
- Passwords hashed with Werkzeug (`pbkdf2:sha256`).
- Sessions = Flask signed cookies; single-session enforced via `session_token` column.
- CSRF via Flask-WTF on all POST forms.
- File uploads validated by extension + size (max 5 MB).
- All DB access via parameterized psycopg2 queries (no string interpolation).
