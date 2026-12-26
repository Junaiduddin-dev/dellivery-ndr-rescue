# Dellivery NDR Rescue

> A multilingual failed-delivery recovery platform for cash-on-delivery (COD) shipments, combining a FastAPI backend, a React operations dashboard and a Transport Management System (TMS) integration.

[![Python](https://img.shields.io/badge/Python-3.13%2B-blue)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/Frontend-React-61DAFB)](https://react.dev/)
[![Tests](https://img.shields.io/badge/Tests-Pytest-0A9EDC)](https://pytest.org/)

## Contents

- [Overview](#overview)
- [Business problem](#business-problem)
- [Solution and workflow](#solution-and-workflow)
- [Dashboard preview](#dashboard-preview)
- [Features](#features)
- [Architecture](#architecture)
- [Technology stack](#technology-stack)
- [Repository structure](#repository-structure)
- [Getting started](#getting-started)
- [Configuration](#configuration)
- [API overview](#api-overview)
- [Reliability and safety](#reliability-and-safety)
- [Evaluation results](#evaluation-results)
- [Testing](#testing)
- [Current limitations](#current-limitations)
- [Project status and next steps](#project-status-and-next-steps)

## Overview

Dellivery NDR Rescue is a delivery-exception recovery application designed to help operations teams resolve Non-Delivery Report (NDR) cases before shipments are returned to origin (RTO).

The application connects to a TMS to retrieve NDR shipments, supports structured customer-resolution conversations, records recovery operations and presents shipment and operational information in a React dashboard.

The conversation workflow supports **English, Hindi, Hinglish and Tamil**. Recovery paths include delivery reattempts, address correction, COD-to-prepaid requests, customer refusal/RTO handling and STOP-based opt-out.

This repository contains a working project implementation and sandbox integration. It is not presented as a production-ready WhatsApp deployment.

## Business problem

A failed first delivery attempt can become an avoidable return when the customer cannot be reached, the address is incomplete, the customer is unavailable or COD payment is not ready.

The project discovery brief describes the following operating context:

- Approximately 2,000 D2C brands are served.
- Around 18% of COD shipments fail on the first delivery attempt.
- The existing manual NDR team reaches approximately 35% of customers.
- An RTO is estimated to cost a brand approximately ₹150–₹200.

These figures are discovery-brief context, not independently measured results from this application. The brief also identifies a 31% RTO baseline for a proposed pilot; that baseline requires validation against the client's operational data. The 18% first-attempt failure figure and 31% RTO baseline describe different measures.

### Intended users

| User | Main need |
|---|---|
| Customer | Understand the failed delivery and choose a resolution in a familiar language |
| NDR operations agent | Review conversations, unresolved shipments and uncertain write operations |
| Operations manager | Monitor recovery activity, outcomes, exceptions and operational performance |

## Solution and workflow

1. **Retrieve NDR events** from the TMS through paginated API requests.
2. **Identify the shipment context**, including AWB, failure reason, payment mode and available language information.
3. **Start a structured resolution conversation** using the conversation workflow.
4. **Detect the customer's language** and respond using the supported English, Hindi, Hinglish or Tamil message set.
5. **Collect the required information** for a delivery reattempt, address correction or another supported resolution.
6. **Validate before writing**. For address corrections, the pincode is checked for validity and serviceability; customer confirmation is required before the address update.
7. **Record and execute the operation** using a deterministic idempotency key.
8. **Confirm only verified outcomes**. If a write result is ambiguous, the operation is marked uncertain and the case is directed to human support rather than blindly repeated.
9. **Persist conversation and shipment activity** for the local operations dashboard and shipment timeline.

## Dashboard preview

The overview dashboard brings together live TMS shipment retrieval and locally recorded recovery-operation metrics.

<!-- Add the optimized dashboard screenshot at docs/dashboard-overview.webp. -->

![Dellivery NDR Rescue operations dashboard](docs/dashboard-overview.webp)

*Dashboard preview. Shipment totals are retrieved from the TMS; recovery activity and operational data-quality counts are calculated from the local project database. Values shown in a screenshot are a point-in-time development/sandbox view, not a production performance claim.*

### Dashboard areas

- **Overview** — shipment volume, verified recovery actions, awaiting-resolution count, RTO-prevented count, recovery activity and operational data quality.
- **Shipments** — paginated NDR shipment list, search and shipment status context.
- **Conversations** — customer message history and resolution workflow status.
- **Customers** — customer-related view based on the data available to the application.
- **Analytics** — operational metrics and recovery activity.
- **Settings and Support** — dashboard configuration and support-oriented views.

Some dashboard controls are presentation or local-preference features rather than integrated production operations tooling. In particular, the current human-takeover control is UI-only; it does not yet provide a complete live agent-assignment workflow.

## Features

### TMS integration

- Authenticated HTTP client configured through environment variables.
- Paginated NDR retrieval, with a maximum page size of 50.
- Shipment lookup, timeline retrieval and pincode serviceability checks.
- Request pacing below the sandbox limit of 30 requests per minute per API key.
- Handling for HTTP 429 responses using `Retry-After`.
- Safe GET retry handling for temporary server and network failures.

### Multilingual conversation workflows

- Lightweight rule-based language detection for English, Hindi, Hinglish and Tamil.
- Intent classification for delivery rescheduling, address correction, prepaid conversion, refusal, RTO-related requests, human assistance and opt-out.
- Structured, step-based conversation state rather than a single free-form response.
- Customer confirmation before supported recovery write-backs.
- STOP handling takes priority over other pending conversation steps.

### Recovery operations

- Delivery reattempt scheduling.
- Address correction with pincode validation and customer confirmation.
- COD-to-prepaid conversion request.
- Customer refusal / RTO request handling.
- Persistent operation records and shipment event history.
- Duplicate-operation protection and uncertain-operation escalation.

### Operations visibility

- React dashboard with overview and operational pages.
- Shipment list and shipment timeline endpoints.
- Persisted local conversation message history.
- Metrics for successful address updates, reattempts, prepaid conversions, active conversations and uncertain operations.

## Architecture

```text
                 +----------------------+
                 |  Transport Mgmt      |
                 |  System (TMS)        |
                 +----------+-----------+
                            |
                     NDR API / TMS API
                            |
                            v
                 +----------------------+
                 | FastAPI Backend      |
                 | - NDR retrieval      |
                 | - Shipment timeline |
                 | - API authentication |
                 +----------+-----------+
                            |
                            v
                 +----------------------+
                 | Conversation         |
                 | Orchestrator         |
                 +----------+-----------+
                            |
             +--------------+----------------+
             |              |                |
             v              v                v
       +-----------+  +------------+  +--------------+
       | Language  |  | Intent and |  | Workflow     |
       | Detection |  | State Flow |  | Validation   |
       +-----------+  +------------+  +--------------+
                            |
                            v
                 +----------------------+
                 | Operation Safety     |
                 | - Idempotency        |
                 | - Confirmation       |
                 | - Uncertain status   |
                 +----------+-----------+
                            |
                      Confirmed action
                            |
                            v
                 +----------------------+
                 | TMS Write-back       |
                 +----------------------+

       +----------------------+      +----------------------+
       | SQLite project data  |<---->| React / Vite Ops UI  |
       | - Conversations      |      | - Overview           |
       | - Operations         |      | - Shipments          |
       | - Shipment events    |      | - Conversations      |
       +----------------------+      | - Analytics          |
                                     +----------------------+
```

The customer-facing conversation endpoint is currently a protected development API. A production WhatsApp provider, inbound webhook verification, outbound message delivery, delivery receipts and production identity/consent controls are not included as a complete channel integration in this repository.

## Technology stack

| Layer | Technologies |
|---|---|
| Backend API | Python, FastAPI, Pydantic |
| HTTP / TMS client | HTTPX |
| Persistence | SQLite |
| Frontend | React, JavaScript, Vite |
| Dashboard charts | Recharts |
| Icons | Lucide React |
| Backend tests | Pytest |
| Configuration | python-dotenv |

## Repository structure

```text
dellivery-ndr-rescue/
├── backend/
│   └── app/
│       ├── agents/          # Language detection, intent and conversation logic
│       ├── api/             # API-related modules
│       ├── database/        # Conversation, event and operation persistence
│       ├── integrations/    # TMS client and external validation
│       ├── models/          # Data models
│       ├── services/        # Orchestration, validation and workflows
│       └── main.py          # FastAPI application and endpoints
├── docs/
│   └── discovery.md         # Business context, scope, constraints and risks
├── frontend/                # React + Vite operations dashboard
├── reports/
│   └── pilot_baseline.json  # Aggregate evaluation output
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

Local databases, environment secrets, customer sample conversations, generated build output and Python virtual environments are excluded from version control.

## Getting started

### Prerequisites

- Python 3.13 (the project was developed and tested with Python 3.13).
- Node.js and npm compatible with the installed Vite version.
- Git.
- A valid TMS sandbox base URL and API key for live TMS-backed features.

### 1. Clone the repository

```powershell
git clone https://github.com/Junaiduddin-dev/dellivery-ndr-rescue.git
cd dellivery-ndr-rescue
```

### 2. Create and activate a Python virtual environment

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks activation, use the Python executable directly:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 3. Install backend dependencies

```powershell
python -m pip install -r requirements.txt
```

### 4. Configure environment variables

```powershell
Copy-Item .env.example .env
```

Open `.env` and add your own sandbox credentials. See [Configuration](#configuration). Never commit this file.

### 5. Start the backend

From the repository root, with the virtual environment activated:

```powershell
uvicorn backend.app.main:app --reload
```

Backend root: [http://localhost:8000](http://localhost:8000)  
Health check: [http://localhost:8000/health](http://localhost:8000/health)

### 6. Install and start the frontend

Open a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Dashboard: [http://localhost:5173](http://localhost:5173)

The Vite development server is configured to proxy API requests to the local backend. Keep both backend and frontend processes running while using the dashboard.

## Configuration

The repository includes a safe template in `.env.example`:

| Variable | Purpose |
|---|---|
| `TMS_BASE_URL` | Base URL of the TMS API |
| `TMS_API_KEY` | TMS sandbox API credential |
| `APP_API_KEY` | Application key used to protect the development customer-message endpoint |
| `ENABLE_EVAL_ENDPOINTS` | Enables or disables evaluation endpoints |

Example template:

```dotenv
TMS_BASE_URL=https://your-tms-sandbox.example
TMS_API_KEY=
APP_API_KEY=
ENABLE_EVAL_ENDPOINTS=false
```

Use the actual sandbox base URL supplied for your environment. Do not put real credentials in source code, screenshots, issue reports or chat messages.

## API overview

The FastAPI application exposes the following core routes:

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/` | Basic API status |
| `GET` | `/health` | Health check |
| `GET` | `/api/metrics` | Local operational metrics |
| `GET` | `/api/ndr` | Paginated NDR shipment list |
| `GET` | `/api/shipments/{awb}` | Shipment details and normalized timeline |
| `GET` | `/api/shipments/{awb}/timeline` | Shipment recovery timeline |
| `GET` | `/api/conversations/{awb}/history` | Persisted conversation messages |
| `POST` | `/api/conversations/{awb}/messages` | Process a customer message; requires `X-API-Key` |

The NDR list accepts `status=open|closed`, `page` and `per_page` query parameters. The page size is limited to 50. The customer-message endpoint is a development integration point and is not a substitute for verifying inbound messages from a production messaging provider.

Evaluation routes are available in the backend when enabled. Refer to the route definitions in `backend/app/main.py` for the current request schemas before using them.

## Reliability and safety

### TMS request handling

- Requests are paced to stay below the documented 30-requests-per-minute sandbox limit.
- HTTP 429 responses respect the server's `Retry-After` header when available.
- Safe GET requests can retry temporary 5xx and network failures with backoff.
- Ambiguous non-GET write failures are not automatically retried because the TMS may have accepted a request even if the client did not receive a successful response.

### Idempotency and reconciliation

- A deterministic SHA-256 operation key is generated from the shipment, action and normalized payload.
- SQLite operation claims use a transaction to prevent duplicate local claims.
- Operations are tracked with statuses such as `in_progress`, `succeeded`, `failed` and `uncertain`.
- An uncertain write is not blindly repeated. It requires reconciliation against the TMS before any further action.

### Customer safeguards

- Recovery writes are gated by workflow validation and customer confirmation where required.
- Address corrections include pincode serviceability validation.
- STOP is prioritized and locally suppresses further automated conversation activity.
- The application must not promise refunds, discounts, free delivery or unverified delivery outcomes.
- A payment-link request is not evidence that payment has been completed.
- Unresolved or ambiguous cases should be handled by operations staff.

## Evaluation results

The pilot baseline evaluator uses the sample conversation dataset and evaluates the **first customer message** for intent and language. It does not measure full multi-turn conversation resolution, delivery success or RTO reduction.

| Metric | Correct | Evaluated | Accuracy |
|---|---:|---:|---:|
| Intent classification | 165 | 224 | 73.66% |
| Language detection | 260 | 279 | 93.19% |

Dataset summary:

- 300 records in the sample dataset.
- 279 records contained customer messages.
- 21 records had no customer message and were excluded from first-message accuracy calculations.

Intent classification needs further improvement, particularly for reattempt, prepaid and RTO-related intents. Language detection is stronger on this baseline but should still be validated on new, representative messages, especially Roman-script Hinglish.

These are development evaluation results, not production KPIs or a claim that the application successfully rescues 73.66% of shipments.

## Testing

Activate the Python virtual environment and run the backend suite from the repository root:

```powershell
python -m pytest backend/app/ -v
```

A live TMS connectivity test is skipped during ordinary test runs. It is an external sandbox check and can fail independently of local application tests. Only enable live tests when you intentionally want to contact the configured sandbox and have reviewed the test's effects.

Build the frontend:

```powershell
cd frontend
npm install
npm run build
```

## Current limitations

- The customer interaction endpoint is a protected development API; a complete WhatsApp or other production messaging-provider integration is not included.
- Human takeover is currently represented in the dashboard UI but is not yet a complete live assignment, agent-notification and handoff workflow.
- Some dashboard preferences are local to the browser.
- Evaluation measures first-message classification, not full conversation quality or real-world delivery outcomes.
- The metrics endpoint combines local project-database activity with shipment data fetched separately from the TMS; these sources should not be interpreted as one unified production analytics warehouse.
- Production deployment, monitoring, load testing, data-retention policy, formal privacy review and end-to-end operational validation remain outstanding.

## Project status and next steps

The repository contains the core backend workflows, TMS client, SQLite operation tracking, React dashboard, evaluation baseline and automated tests. The development test run previously completed with **94 passed and 1 skipped**, and the frontend production build completed successfully in the development environment.

Recommended next steps:

1. Add and verify the dashboard screenshot asset referenced above.
2. Complete end-to-end tests across the customer workflow, API, database, dashboard and TMS sandbox.
3. Improve intent classification with representative out-of-sample evaluation.
4. Implement a production messaging channel and verified webhook handling.
5. Complete real human-agent assignment and takeover.
6. Add deployment configuration, structured monitoring and operational alerting.
7. Validate pilot baselines and success metrics with real client data before reporting business impact.

## License

No license has been added yet. Unless a license is added, standard copyright applies and reuse, modification and redistribution are not automatically granted.
