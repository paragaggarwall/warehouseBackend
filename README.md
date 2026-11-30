# warehouse-api

Django REST Framework API for the warehouse management application.

- Frontend and project overview:
  [warehouseFrontend](https://github.com/paragaggarwall/warehouseFrontend), which also
  holds [DESIGN.md](https://github.com/paragaggarwall/warehouseFrontend/blob/main/DESIGN.md)
  and [AI_USAGE.md](https://github.com/paragaggarwall/warehouseFrontend/blob/main/AI_USAGE.md)
- Hosted API: <https://warehouseapi.paragaggarwall.com>

A 5x5 warehouse (columns A-E, rows 1-5). A1 is the transfer point; the other 24
locations hold one pallet each.

## Requirements

Python 3.12.

## Local setup

```bash
python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env               # then fill in the three passwords
set -a; source .env; set +a        # bash/zsh: export the variables

python manage.py migrate --noinput
python manage.py seed_demo
python manage.py runserver 127.0.0.1:8000 --noreload
```

On Windows PowerShell, set each variable with `$env:NAME="value"` instead of loading
`.env`.

Check it: `curl http://127.0.0.1:8000/health/`

`migrate` creates the 24 storage locations and one shuttle. `seed_demo` creates or
updates the three demo accounts and, **only when there are no pallets at all**, adds
sample pallet history. Running either again does not duplicate anything or change
existing pallets. Neither command deletes data.

## Environment variables

| Name | Default (local) | Purpose |
| --- | --- | --- |
| `EVAL_{ADMIN,AUDITOR,TECHNICIAN}_USERNAME` / `_PASSWORD` | none | Demo accounts for `seed_demo` |
| `SQLITE_PATH` | `db.sqlite3` | SQLite file. Takes priority over `DATABASE_URL` |
| `DATABASE_URL` | none | Postgres URL for hosting |
| `DATABASE_URL_UNPOOLED` | `DATABASE_URL` | Optional direct connection for hosted migrations |
| `DJANGO_SECRET_KEY` | insecure local value | Required when hosted |
| `DJANGO_DEBUG` | off | `true` shows error detail |
| `DJANGO_ALLOWED_HOSTS` | `127.0.0.1,localhost` | Accepted host names |
| `CORS_ALLOWED_ORIGINS` | Vite on port 5173 (none when hosted) | UI origins |
| `LOGIN_RATE_LIMIT` | `30/min` | Login attempts per username |

"Hosted" means `DATABASE_URL` is in use or the app runs on Vercel.

## Endpoints

Send the token as `Authorization: Token <token>`. Tokens last 12 hours.

| Method and path | Who | Success |
| --- | --- | --- |
| `GET /health/` | anyone | `200` when the database answers |
| `POST /api/auth/login/` | anyone | `{token, expiry, user}` |
| `GET /api/auth/me/` | signed in | Current user |
| `POST /api/auth/logout/` | signed in | `204`; ends this session only |
| `GET /api/map/` | signed in | 24 locations, each with its pallet or `null` |
| `GET /api/shuttle/` | signed in | Identifier, status, battery |
| `POST /api/pallets/` | technician, admin | `201` the loaded pallet |
| `POST /api/pallets/{id}/unload/` | technician, admin | `200` the unloaded pallet |
| `GET /api/dashboard/` | auditor, admin | Counts, 7-day history, pallets, recent movements |
| `GET /api/users/` | admin | All users, including removed ones |
| `POST /api/users/` | admin | `201`; body `username`, `password`, `role` |
| `PATCH /api/users/{id}/` | admin | Change `role` |
| `POST /api/users/{id}/set-password/` | admin | `204`; ends that user's sessions |
| `POST /api/users/{id}/deactivate/` | admin | Removes access and ends sessions |

Load body:

```json
{"pallet_number": "PAL-100", "barcode": "8901234567890",
 "item_name": "Widgets", "quantity": 12, "location": "B4"}
```

### Errors

| Status | Meaning |
| --- | --- |
| `400` | Invalid input (also wrong login credentials) |
| `401` | Missing, expired or revoked token |
| `403` | Signed in, but the role is not allowed |
| `404` | No such pallet or user |
| `409` | Valid request that clashes with current data |
| `429` | Too many login attempts |

Field errors are keyed by field name, for example
`{"location": ["B2 is already occupied."]}`. Other errors use `{"detail": "..."}`.

## Rules

**Loading**

- Pallet number: 1-32 letters, digits, `-` or `_`; stored in upper case.
- Barcode: 4-64 characters without spaces; case is kept.
- Item name: 1-120 characters. Quantity: whole number, 1-100,000.
- A pallet number or barcode can be in stock only once. Both are reusable after unload.

**Simultaneous changes.** Partial unique constraints in the database allow one
in-stock pallet per location, number and barcode. A load inserts first and turns a
rejection into `409`, so two people cannot fill one location. An unload is a single
conditional update, so a pallet is unloaded once; later attempts get `409`. Unload
takes a pallet ID, so an out-of-date screen cannot remove a newer pallet.

Unloading returns the pallet to A1 and takes it out of stock. The record is kept as
history.

**Dashboard history.** Each day's `occupied` is the number of pallets in stock at the
end of that calendar day in `Asia/Kolkata`; `free` is 24 minus `occupied`. Today's
value is the current occupancy. The list holds today and the six days before it.
Timestamps are stored and returned in UTC.

**Sample history.** `seed_demo` adds 14 synthetic pallets (10 still in stock), dated
relative to the day of the first run, giving occupancy 6, 7, 7, 8, 9, 10, 10. It is
not refreshed later, so after about a week without new loads or unloads the chart is
flat.

**Users.** Admins create auditors and technicians. Removing access deactivates the
user instead of deleting the row, so history still names who moved stock. A removed
username cannot be reused. Admin accounts cannot be demoted or removed through the
API; their passwords can be set.

## Following a request

For `POST /api/pallets/`:

| Step | File | Express equivalent |
| --- | --- | --- |
| 1. Match the path | `config/urls.py`, then `warehouse/urls.py` | `app.use`, router |
| 2. Authenticate, check role | defaults in `config/settings.py`; `permission_classes` | middleware |
| 3. Controller | `LoadPalletView` in `warehouse/views.py` | controller |
| 4. Validate input | `warehouse/serializers.py` | Zod / Joi schema |
| 5. Business logic | `load_pallet` in `warehouse/services.py` | service |
| 6. Database | `warehouse/models.py` | Prisma model |

User administration follows the same layers in `accounts/`: `user_urls.py`,
`user_views.py`, `serializers.py`, `services.py`.

## Postman

Import `docs/warehouse.postman_collection.json`. Enter your local demo passwords in
the collection's variables (Current value), then run a Login request; the token is
saved automatically.

## Tests

```bash
python manage.py test
```

Recorded result, 30 November 2026, Ubuntu 24.04, Python 3.12.3, SQLite, commit
`507498f`: 55 tests passed. The browser tests are in the frontend repository.

## Deployment

The hosted API runs on Vercel in the Singapore region, with managed PostgreSQL.

1. Create a PostgreSQL database.
2. Import this repository into Vercel. It detects Django.
3. Add these Production environment variables, then deploy:

| Name | Value |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection string |
| `DATABASE_URL_UNPOOLED` | Only if `DATABASE_URL` goes through a connection pooler: the direct string |
| `DJANGO_SECRET_KEY` | A long random value |
| `CORS_ALLOWED_ORIGINS` | The hosted UI origin, for example `https://ui.example.com` |
| `DJANGO_ALLOWED_HOSTS` | Custom API domains; the Vercel production domain is added automatically |
| `EVAL_*` (six) | Demo usernames and passwords |

`vercel.json` sets the region and runs `migrate` and `seed_demo` on every build. A
redeploy therefore restores the three demo accounts and their passwords, and leaves
existing pallets unchanged. Environment variable changes apply after a redeploy.

## Local and hosted differences

- Local runs use SQLite, which allows one writer at a time. Hosted runs use Postgres.
- Login rate-limit counts are held in memory, per server process. On Vercel each
  function instance counts separately and counts are lost when an instance stops, so
  the limit is only approximate there.
- The first request after a quiet period can be slower while the function and the
  database start.
