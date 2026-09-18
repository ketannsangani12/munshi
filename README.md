# Munshi — Business Manager

A simple accounting and business management web application for a small embroidery business
(sarees, chundadi, les patti, and related items). It is **not** a manufacturing or production
tracking tool — it exists to manage parties, invoices, bills, payments, expenses, simple
inventory, and reports.

> **Status:** Authentication, Parties, and Items are built. Sales, Purchases, Payments,
> Expenses, Inventory, and Reports are intentionally not implemented yet. See
> [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md) for what's next.

## 1. Technology stack

**Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4, shadcn/ui-style components, React
Router, TanStack Query, React Hook Form, Zod, Axios, Lucide icons.

**Backend:** Python 3.13, Django 6, Django REST Framework, PostgreSQL, JWT auth via
`djangorestframework-simplejwt`.

**Tooling:** Git, `.env`-based configuration, ESLint + Prettier (frontend), Ruff (backend).

## 2. Project structure

```
munshi/
├── frontend/                  React + TypeScript + Vite SPA
│   ├── src/
│   │   ├── components/
│   │   │   ├── ui/            shadcn-style primitives (Button, Input, Card, ...)
│   │   │   ├── layout/        AppLayout, Sidebar, Header
│   │   │   └── common/        PageHeader, EmptyState, ErrorState, LoadingState, PlaceholderPage
│   │   ├── features/            auth/, parties/, items/ — vertical slices (forms, schemas, selects)
│   │   ├── pages/              One file per route (business modules real, rest placeholders)
│   │   ├── routes/             AppRoutes, ProtectedRoute, PublicRoute
│   │   ├── services/           apiClient.ts (Axios), authService.ts, partyService.ts, itemService.ts, ...
│   │   ├── hooks/               Reusable hooks (useIsMobile, useDebouncedValue, ...)
│   │   ├── lib/                 cn(), queryClient, sidebar navigation config
│   │   ├── types/               Shared TypeScript types (api.ts, auth.ts, party.ts, item.ts)
│   │   ├── utils/                env.ts, tokenStorage.ts
│   │   ├── App.tsx / main.tsx
│   ├── public/
│   └── package.json
├── backend/                    Django + DRF API
│   ├── config/                 Settings package, root urls, wsgi/asgi
│   │   └── settings/            base.py / development.py / production.py
│   ├── apps/
│   │   ├── common/              Shared abstract models, error envelope, health check, HasCompany
│   │   ├── companies/            Company tenant model (see docs/ARCHITECTURE.md §2.6)
│   │   ├── users/                Custom user model + JWT auth endpoints
│   │   ├── parties/              Customers/suppliers
│   │   └── items/                Products/services/materials, categories, units
│   ├── manage.py
│   └── requirements.txt
├── docs/
│   ├── ARCHITECTURE.md
│   ├── ITEMS_MODULE.md
│   └── DEVELOPMENT_PLAN.md
├── .gitignore
├── .env.example                 Reference only — see backend/.env.example & frontend/.env.example
└── README.md
```

## 3. Prerequisites

- Node.js 20.x (or 22.x) and npm
- Python 3.11+ (developed against 3.13)
- PostgreSQL 14+ running locally or reachable over the network
- Git

## 4. Backend setup

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt  # or requirements.txt for a production install

cp .env.example .env                 # then fill in SECRET_KEY, DATABASE_*, etc.
```

Generate a secret key:

```bash
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
```

### PostgreSQL setup

Create a database and a role for the app (adjust names/password to match your `.env`):

```sql
CREATE ROLE munshi WITH LOGIN PASSWORD 'munshi' CREATEDB;
CREATE DATABASE munshi OWNER munshi;
```

Or from the shell:

```bash
createuser munshi --createdb --pwprompt
createdb munshi --owner=munshi
```

### Migrate and run

```bash
python manage.py migrate
python manage.py createsuperuser   # prompts for email, name, password
python manage.py check             # sanity check
python manage.py runserver 8000
```

The API is now served at **http://localhost:8000/api/**.

### Backend scripts

| Command                      | Purpose              |
| ---------------------------- | -------------------- |
| `python manage.py runserver` | Start the dev server |
| `python manage.py migrate`   | Apply migrations     |
| `python manage.py test`      | Run the test suite   |
| `python manage.py check`     | Django system checks |
| `ruff check .`               | Lint                 |
| `ruff format .`              | Format               |

## 5. Frontend setup

```bash
cd frontend
npm install
cp .env.example .env   # VITE_API_BASE_URL defaults to http://localhost:8000/api
npm run dev
```

The app is served at **http://localhost:5173/** (Vite picks the next free port — e.g. 5174 — if
5173 is already in use by another project; update `VITE_API_BASE_URL`/backend CORS accordingly if
so).

### Frontend scripts

| Command                | Purpose                             |
| ---------------------- | ----------------------------------- |
| `npm run dev`          | Start the Vite dev server           |
| `npm run build`        | Type-check and build for production |
| `npm run preview`      | Preview the production build        |
| `npm run lint`         | ESLint                              |
| `npm run format`       | Prettier — write                    |
| `npm run format:check` | Prettier — check only               |

## 6. Environment variables

Each app has its own `.env`, copied from its own `.env.example`:

**`backend/.env`**

| Variable                                | Purpose                                       |
| --------------------------------------- | --------------------------------------------- |
| `SECRET_KEY`                            | Django secret key (never commit a real value) |
| `DEBUG`                                 | `True` for local dev, `False` in production   |
| `ALLOWED_HOSTS`                         | Comma-separated hostnames Django may serve    |
| `DATABASE_NAME/USER/PASSWORD/HOST/PORT` | PostgreSQL connection                         |
| `FRONTEND_URL`                          | SPA origin, allowed by CORS                   |
| `CORS_ALLOWED_ORIGINS`                  | Extra comma-separated origins (optional)      |
| `JWT_ACCESS_TOKEN_LIFETIME_MINUTES`     | Access token lifetime (default 30)            |
| `JWT_REFRESH_TOKEN_LIFETIME_DAYS`       | Refresh token lifetime (default 7)            |
| `LOG_LEVEL`                             | Root log level (default `INFO`)               |

**`frontend/.env`**

| Variable            | Purpose                               |
| ------------------- | ------------------------------------- |
| `VITE_API_BASE_URL` | Base URL of the API, including `/api` |

## 7. API base URL & structure

All endpoints are mounted under `/api/`:

```
GET  /api/health/               Liveness/readiness probe (public)
POST /api/auth/login/           Email + password -> {access, refresh, user}
POST /api/auth/refresh/         Refresh token -> {access, refresh}  (rotates refresh tokens)
POST /api/auth/logout/          Blacklists the given refresh token
GET  /api/auth/me/              Current authenticated user

GET/POST      /api/parties/            List (search/filter/paginate) + create
GET/PUT/PATCH/DELETE /api/parties/{id}/  Retrieve/update/delete
GET           /api/parties/{id}/ledger/  Placeholder ledger (opening balance only, no transactions yet)

GET/POST      /api/items/                     List (search/filter/paginate) + create
GET/PUT/PATCH/DELETE /api/items/{id}/           Retrieve/update/delete
GET/POST      /api/items/categories/            List + create
GET/PUT/PATCH/DELETE /api/items/categories/{id}/  Retrieve/update/delete
GET/POST      /api/items/units/                 List + create
GET/PUT/PATCH/DELETE /api/items/units/{id}/       Retrieve/update/delete
```

Every error response uses the same envelope:

```json
{
  "error": {
    "code": "validation_error",
    "message": "Please correct the highlighted fields.",
    "details": { "email": ["This field is required."] }
  }
}
```

Parties and Items endpoints are scoped to the authenticated user's company and paginated
(`?page=`, `?page_size=`) like every list endpoint in this API — see
[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/ITEMS_MODULE.md](docs/ITEMS_MODULE.md) for
details. Sales, Purchases, Payments, Expenses, Inventory, and Reports are **not implemented
yet** — see [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md).

## 8. Authentication flow

1. User submits email + password on `/login`.
2. Frontend calls `POST /api/auth/login/`; backend returns a JWT access + refresh token pair and
   the user object.
3. Tokens are stored in `localStorage` (via `src/utils/tokenStorage.ts`); every subsequent API
   request attaches `Authorization: Bearer <access>` through a centralized Axios client
   (`src/services/apiClient.ts`).
4. On a 401 caused by an expired access token, the client transparently calls
   `POST /api/auth/refresh/`, retries the original request once, and de-duplicates concurrent
   refreshes so multiple failed requests don't each trigger their own refresh call.
5. If the refresh token itself is invalid/expired, the client clears local storage and the app
   redirects to `/login`.
6. Signing out calls `POST /api/auth/logout/` (blacklisting the refresh token) and clears local
   storage.

Route guards (`src/routes/ProtectedRoute.tsx`, `PublicRoute.tsx`) redirect an unauthenticated
visitor away from app routes to `/login`, and redirect an authenticated user away from `/login`
to `/dashboard`.

## 9. Development conventions

- **Backend:** thin views, validation in DRF serializers, business logic in `services.py`
  modules, consistent error envelope via `apps/common/exceptions.py`, abstract
  `TimeStampedModel` base for future models, Ruff for lint/format.
- **Frontend:** strong typing (avoid `any`), API calls only inside `src/services/*`, no business
  logic inside components, small focused components, shared primitives in
  `src/components/ui`, one page per route, reusable `PageHeader` / `EmptyState` / `ErrorState` /
  `LoadingState` for consistency across future modules.
- **New business module checklist:**
  - Backend: create `apps/<module>/` (models, serializers, views, services, urls), register its
    URLs in `config/api_urls.py`, add migrations.
  - Frontend: create `src/services/<module>Service.ts`, replace the placeholder in
    `src/pages/<Module>Page.tsx` with real filters/table/forms built from the `common/` primitives,
    keep the route already defined in `src/routes/AppRoutes.tsx`.
- See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for more detail and
  [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md) for the implementation order.
