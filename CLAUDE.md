# CLAUDE.md — Enterprise School Management System (SMS)

## 1. Project Overview
We are building a multi-tenant, offline-resilient, enterprise-grade **School Management System (SMS)** designed for East African (Uganda UNEB CBC & O/A-Level) and international schools.
- **Core Value Propositions:** Zero fee leakage (automated Mobile Money/bank reconciliation), offline-first PWA capability for teachers, omnichannel parent communication (WhatsApp + SMS), smart gate/infirmary security, and AI academic insights.
- **Architecture Style:** Multi-tenant SaaS with strict tenant isolation (`tenant_id` on every tenant-scoped table + Row-Level Security / middleware enforcement).

---

## 2. Tech Stack & Conventions
- **Backend Core API:** Python (FastAPI, SQLAlchemy 2.0 async, Pydantic v2, Alembic migrations) OR Go (Gin/Fiber, sqlc/pgx) for high-concurrency webhook & notification workers. *(Keep core CRUD/business logic in `backend/` and high-throughput webhook/PDF workers in `workers/`).*
- **Database & Cache:** PostgreSQL 16+ (ACID double-entry ledgers, `JSONB` for flexible curriculum grading rules) + Redis (background job queues, rate limiting, session/timetable caching).
- **Frontend:** Next.js (App Router) + TypeScript + Tailwind CSS + Shadcn UI. Mobile-first responsive design with IndexedDB (`Dexie.js`) + Service Workers for offline mark entry and attendance syncing.
- **Authentication & Security:** JWT access/refresh tokens, Argon2id password hashing, RBAC (`super_admin`, `director`, `headteacher`, `bursar`, `teacher`, `parent`, `student`), mandatory 2FA for `bursar` and `director` roles, and immutable `audit_logs` on all financial and grade mutations.

---

## 3. Repository Structure
```text
sms-platform/
├── CLAUDE.md                  # Architectural rules (this file)
├── docker-compose.yml         # PostgreSQL, Redis, MinIO (local S3 for PDFs/photos)
├── backend/                   # Main API service (FastAPI / Go)
│   ├── app/
│   │   ├── core/              # Config, DB session, Security, RBAC, Tenant middleware
│   │   ├── models/            # SQLAlchemy / DB schemas (all include tenant_id)
│   │   ├── schemas/           # Request/Response validation models
│   │   ├── api/v1/            # Versioned REST endpoints grouped by domain
│   │   └── services/          # Business logic (ledger, grading, webhooks, sync)
│   └── tests/                 # Pytest / Go unit & integration tests
├── workers/                   # Async workers (PDF report cards, SMS/WhatsApp, MoMo webhooks)
└── frontend/                  # Next.js TypeScript PWA
    ├── src/app/               # Role-based route groups: (admin), (bursar), (teacher), (parent)
    ├── src/lib/offline/       # IndexedDB sync queue & conflict resolution
    └── src/components/        # Reusable UI components
```

---

## 4. Strict Engineering & Database Rules (MUST FOLLOW)
1. **Multi-Tenancy Isolation:** EVERY tenant-owned table MUST include `tenant_id UUID NOT NULL REFERENCES tenants(id)`. Every database query MUST filter by `tenant_id` extracted from the authenticated user's token—never trust `tenant_id` from raw request bodies.
2. **Double-Entry Financial Ledger:** Never overwrite a student's fee balance directly with an `UPDATE balance = ...` query. Every invoice, bursary discount, Mobile Money payment, or reversal MUST be recorded as an immutable row in `ledger_entries` (`debit` or `credit`), with `reference_id` idempotency keys to prevent duplicate webhook credits.
3. **Webhook Idempotency & Signature Verification:** Payment webhooks (MTN MoMo, Airtel Money, SchoolPay, bank APIs) MUST verify cryptographic signatures/IP whitelists and check `external_tx_id` uniqueness before crediting a student ledger.
4. **Immutable Audit Trail:** Any `INSERT`, `UPDATE`, or `DELETE` on `grades`, `ledger_entries`, `fee_structures`, or `user_roles` MUST write an entry to `audit_logs` capturing `tenant_id`, `actor_id`, `action`, `old_value` (JSONB), `new_value` (JSONB), `ip_address`, and `timestamp`.
5. **Flexible Grading Engine:** Do NOT hardcode A-F or 1-9 grading scales. Store grading schemas per tenant/class in `grading_schemes` (`JSONB` rules supporting UNEB New Lower Secondary CBC 1–3 competency descriptors, traditional O/A-Level points, and custom percentages).
6. **Offline Sync Protocol:** Offline mutations from teacher devices must include a client-generated `client_mutation_id` (UUIDv4) and `client_timestamp` so the backend sync endpoint (`/api/v1/sync/push`) can process batches idempotently.

---

## 5. Phase 1 MVP Build Order (Follow Sequentially)
Do not jump ahead to AI or biometric hardware until Phases 1–4 pass tests:
- [ ] **Step 1:** Docker Compose (`postgres`, `redis`) + `tenants`, `users`, `roles`, `audit_logs` migrations + JWT Auth & RBAC middleware.
- [ ] **Step 2:** Student enrollment, guardians linking, academic years/terms, classes/streams, and bulk CSV student importer.
- [ ] **Step 3:** Fee structures, student invoicing, double-entry `ledger_entries`, and idempotent Mobile Money / SchoolPay payment webhook handler.
- [ ] **Step 4:** Continuous assessment & exam mark entry, configurable grading engine, and QR-code-verified PDF report card generator.
- [ ] **Step 5:** Automated WhatsApp Business API & Bulk SMS dispatcher for fee receipts and report card links.
- [ ] **Step 6:** Teacher offline PWA mark/attendance sync queue (`Dexie.js` + `/api/v1/sync`).

---

## 6. Agent Execution Guidelines (For Claude Code / NVIDIA NIM)
- **Atomic Changes:** Implement one module or migration at a time. Run tests or linter checks immediately after creating files.
- **No Placeholders:** Write complete, runnable code with proper error handling, database transactions, and type annotations—never leave `// TODO: implement logic` stubs in core services.
- **Environment Secrets:** Never hardcode API keys (NVIDIA, MTN MoMo, Airtel, WhatsApp, JWT secrets); always read from `.env` via centralized config.
