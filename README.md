# Dellivery NDR Rescue

> A multilingual NDR recovery application for cash-on-delivery shipments, built with FastAPI, React and a mock Transport Management System (TMS). It helps customers resolve failed deliveries through structured conversations and gives operations teams shipment and recovery visibility.

[![Python](https://img.shields.io/badge/Python-3.13%2B-blue)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/API-FastAPI-009688)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/Frontend-React-61DAFB)](https://react.dev/)
[![Tests](https://img.shields.io/badge/Backend%20tests-155%20passed-success)](https://pytest.org/)

## Overview

Dellivery NDR Rescue is a delivery-exception recovery application designed to help operations teams resolve Non-Delivery Report (NDR) cases before shipments become Return to Origin (RTO).

The project integrates with the Dellivery TMS sandbox, maintains structured conversation state, validates customer-provided information, records recovery operations and displays shipment and operational information in a React dashboard.

Conversation workflows cover **English, Hindi, Hinglish and Tamil**. Supported recovery paths include delivery reattempt requests, address correction, COD-to-prepaid requests, refusal/RTO handling and customer opt-out through `STOP`.

This repository is a development and sandbox implementation. It is not a production deployment.

## Business context

The client brief describes the following operating context:

- Dellivery serves approximately 2,000 D2C brands.
- Around 18% of COD orders fail on the first delivery attempt.
- The existing manual NDR team reaches approximately 35% of customers.
- An RTO costs a brand an estimated ₹150–₹200.

These are figures supplied in the discovery brief, not performance results measured by this application. The brief also mentions a 31% RTO baseline for a proposed pilot; that baseline needs validation against client operational data. The 18% first-attempt failure rate and 31% RTO baseline are different measures and should not be compared as if they were the same metric.

## Workflow

1. Retrieve NDR shipments from the TMS using paginated API requests.
2. Identify the shipment, AWB, NDR reason, payment mode and available language information.
3. Start a structured conversation for the delivery exception.
4. Detect and respond in the customer's supported language.
5. Collect the information needed for a reattempt, address correction or another supported resolution.
6. Validate the information and obtain customer confirmation before a recovery write.
7. Submit supported actions to the TMS with duplicate-operation protection.
8. Treat ambiguous write results as uncertain and reconcile them rather than blindly repeating a potentially successful write.
9. Persist conversation and shipment activity for operations visibility.

## Features

### TMS integration

- Authenticated TMS API client.
- Paginated NDR retrieval and shipment lookup.
- Shipment timeline and pincode serviceability support.
- Request pacing for the sandbox limit of 30 requests per minute per API key.
- HTTP 429 handling using `Retry-After`.
- Retry/backoff for safe GET requests and transient failures.
- Idempotency protection and explicit handling for uncertain write outcomes.

### Conversation workflows

- English, Hindi, Hinglish and Tamil conversation support.
- Intent handling for delivery reattempts, address correction, prepaid conversion, refusal/RTO-related requests, help and opt-out.
- Step-based conversation state and validation.
- Address correction with pincode verification.
- Customer confirmation before supported recovery actions.
- STOP handling takes priority over other pending steps.
- Reminder/session persistence components are included in the backend.

### WhatsApp Sandbox

A Twilio WhatsApp Sandbox webhook is implemented at:

```text
POST /api/webhooks/twilio/whatsapp
```

The webhook validates Twilio's request signature, processes inbound WhatsApp messages and returns TwiML replies. The inbound greeting, AWB lookup prompt and pincode-verification prompt were exercised against the sandbox.

**Scope note:** this is a sandbox integration, not a production WhatsApp rollout. The current webhook replies using TwiML in the inbound webhook response. Proactive outbound messaging, production WhatsApp onboarding/templates, delivery receipts, production consent management and a full multi-agent support handoff are not claimed as complete. A successful end-to-end customer-confirmed TMS write-back through the live WhatsApp conversation has not been demonstrated as part of the recorded manual test.

### Operations dashboard

The React dashboard includes:

- Overview and operational metrics.
- Shipment list and shipment status context.
- Conversation views and customer-related information.
- Analytics and settings/support views.
- Shipment and recovery activity backed by the local project database and TMS data.

Some dashboard controls are presentation or local-preference features. The human-takeover UI should not be interpreted as a complete live agent assignment and notification workflow.

## Dashboard preview

![Dellivery NDR Rescue operations dashboard](docs/dashboard-overview.webp)

*Development/sandbox screenshot. Values are point-in-time and are not production performance claims.*

## Architecture

```text
TMS sandbox
    |
    | paginated NDR API / shipment lookup
    v
FastAPI backend -------------------- Twilio WhatsApp Sandbox
    |                                      |
    v                                      | inbound webhook
Conversation orchestrator <---------------+
    |
    +--> language and intent handling
    |
    +--> structured workflow and validation
    |
    +--> confirmation and idempotency controls
    |
    +--> TMS recovery write-back
    |
    v
SQLite persistence
    |
    +--> conversations and messages
    +--> operation records
    +--> shipment events / timeline
    |
    v
React + Vite operations dashboard
```

## Technology stack

| Layer | Technologies |
|---|---|
| Backend API | Python 3.13, FastAPI, Pydantic |
| TMS HTTP client | HTTPX |
| Messaging | Twilio SDK, WhatsApp Sandbox, TwiML |
| Persistence | SQLite |
| Frontend | React, JavaScript, Vite |
| Charts | Recharts |
| Icons | Lucide React |
| Tests | Pytest |
| Configuration | python-dotenv |

## Repository structure

```text
dellivery-ndr-rescue/
├── backend/
│   └── app/
│       ├── agents/          # Intent classification and conversation logic
│       ├── api/             # API-related modules
│       ├── database/        # Conversation, session, reminder and operation persistence
│       ├── integrations/    # TMS and messaging integrations
│       ├── models/          # Data models
│       ├── services/        # Orchestration, validation and background workers
│       └── main.py          # FastAPI application and routes
├── docs/
│   ├── discovery.md         # Discovery note (scope, users, metrics and risks)
│   └── dashboard-overview.webp
├── frontend/                # React + Vite operations dashboard
├── requirements.txt
├── pytest.ini
├── .env.example
└── README.md
```

Local databases, real environment credentials, virtual environments, build output and temporary debugging files should not be committed.

## Getting started

### Prerequisites

- Python 3.13.
- Node.js and npm compatible with the Vite project.
- Git.
- TMS sandbox URL and API key for TMS-backed functionality.

### 1. Clone the repository

```powershell
git clone https://github.com/Junaiduddin-dev/dellivery-ndr-rescue.git
cd dellivery-ndr-rescue
```

### 2. Create a Python virtual environment

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

### 3. Configure environment variables

```powershell
Copy-Item .env.example .env
```

Edit `.env` and provide your own sandbox credentials. Never commit `.env` or paste credentials into logs, screenshots or issue reports.

### 4. Start the backend

From the repository root:

```powershell
python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```

- API root: http://localhost:8000
- Health check: http://localhost:8000/health
- Twilio webhook path: `/api/webhooks/twilio/whatsapp`

### 5. Start the frontend

The dashboard requires sign-in. Add `BACKEND_URL=http://127.0.0.1:8000`, `DASHBOARD_PASSWORD` and `SESSION_SECRET` (any long random string) to the root `.env`, then in a second terminal:

```powershell
cd frontend
npm install
node --env-file=../.env server/index.js
```

And in a third:

```powershell
cd frontend
npm run dev
```

Dashboard: http://localhost:5173

In production, `frontend/Dockerfile` builds the app and runs `server/index.js`, which signs users in and forwards API calls. It needs `BACKEND_URL`, `APP_API_KEY`, `DASHBOARD_PASSWORD` and `SESSION_SECRET`. `APP_API_KEY` is only read on the server; never give it a `VITE_` prefix. Run its tests with `npm test`.

Keep the backend and frontend terminals running while using the dashboard. For local Twilio Sandbox testing, expose the backend using a secure HTTPS tunnel and configure the exact public webhook URL in the Twilio Sandbox and `TWILIO_WEBHOOK_URL`.

## Configuration

The committed `.env.example` is a safe template. The main variables are:

| Variable | Purpose |
|---|---|
| `TMS_BASE_URL` | TMS API base URL |
| `TMS_API_KEY` | TMS sandbox API key |
| `APP_API_KEY` | Application key for protected development endpoints |
| `ENABLE_EVAL_ENDPOINTS` | Enables the automated evaluation endpoints; set to `true` in the evaluator environment |
| `TWILIO_AUTH_TOKEN` | Twilio Auth Token used to validate webhook signatures |
| `TWILIO_WEBHOOK_URL` | Exact public HTTPS webhook URL, including `/api/webhooks/twilio/whatsapp` |

Example:

```dotenv
TMS_BASE_URL=https://your-tms-sandbox.example
TMS_API_KEY=
APP_API_KEY=
ENABLE_EVAL_ENDPOINTS=false
TWILIO_AUTH_TOKEN=
TWILIO_WEBHOOK_URL=
```

Keep evaluation endpoints disabled by default. Enable them only in the controlled evaluation environment. Never put real secrets in source control.

## API overview

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/` | Basic API status |
| `GET` | `/health` | Health check |
| `GET` | `/api/metrics` | Operational metrics |
| `GET` | `/api/ndr` | Paginated NDR shipment list |
| `GET` | `/api/shipments/{awb}` | Shipment details |
| `GET` | `/api/shipments/{awb}/timeline` | Shipment timeline |
| `GET` | `/api/conversations/{awb}/history` | Conversation history |
| `POST` | `/api/conversations/{awb}/messages` | Protected development message endpoint |
| `POST` | `/api/webhooks/twilio/whatsapp` | Twilio WhatsApp inbound webhook |
| `POST` | `/api/eval/conversations` | Start an evaluator conversation |
| `POST` | `/api/eval/conversations/{id}/messages` | Send a customer message to an evaluator conversation |

### Automated evaluation endpoints

Set `ENABLE_EVAL_ENDPOINTS=true` in the evaluation environment.

Start a conversation:

```http
POST /api/eval/conversations
Content-Type: application/json
```

```json
{
  "awb": "SHIPMENT_AWB",
  "tms_api_key": "YOUR_TMS_SANDBOX_KEY"
}
```

The response contains a `conversation_id` and initial `messages` array.

Send a customer message:

```http
POST /api/eval/conversations/{conversation_id}/messages
Content-Type: application/json
```

```json
{
  "text": "Please reschedule my delivery for tomorrow"
}
```

The response contains the agent's `messages` array. The evaluation conversation state is held by the running application process; restarting the process or using multiple unshared instances can invalidate an active evaluation conversation. Use the exact request schemas implemented in `backend/app/main.py` if the contract changes.

## Reliability and safety

### TMS reliability

- Respect the documented 30-requests-per-minute sandbox limit.
- Honour `Retry-After` for HTTP 429 responses when supplied.
- Retry safe GET requests after transient failures using backoff.
- Do not blindly retry an ambiguous write: the TMS may have committed it even if the client did not receive the response.

### Idempotency and uncertain writes

- Recovery operations use deterministic idempotency protection to prevent duplicate local operations.
- Operation states distinguish in-progress, successful, failed and uncertain outcomes.
- An uncertain write requires reconciliation against TMS state before another write is attempted.

### Customer safeguards

- Validate customer-provided information and obtain confirmation before supported recovery writes.
- Validate address pincodes and serviceability before address updates.
- Honour `STOP` and suppress further automated conversation activity for opted-out customers.
- Do not promise refunds, discounts, free delivery or unverified delivery outcomes.
- A payment-link request is not proof that payment has been completed.
- Escalate ambiguous or unresolved cases to operations staff.

## Verification performed

The following checks were run in the development environment for this submission:

| Check | Result |
|---|---|
| Backend automated tests | **155 passed, 1 skipped** |
| Frontend production build (`npm run build`) | **Passed** |
| FastAPI health endpoint | **HTTP 200 OK** |
| TMS sandbox connection and NDR retrieval | **Connected; 2,000 NDR events retrieved** |
| Twilio WhatsApp Sandbox webhook | **Inbound webhook and TwiML greeting/prompt replies observed** |
| AWB and pincode flow | **AWB prompt and incorrect-pincode rejection observed** |

These are development/sandbox verification results. A successful end-to-end customer-confirmed TMS write-back through the live WhatsApp flow was not verified in the recorded manual test. The test suite passing should not be interpreted as proof of production deployment, RTO reduction or a rescued-shipment rate.

## Testing

Run the backend tests from the repository root:

```powershell
python -m pytest backend/app -q
```

Build the frontend:

```powershell
cd frontend
npm install
npm run build
```

A skipped test may require a live external sandbox or a separately configured environment. Review test output before treating an external integration as verified.

## Current limitations and next steps

- The Twilio integration is a Sandbox implementation; production WhatsApp onboarding, approved templates for business-initiated messages, delivery receipts and full consent operations remain to be completed.
- The manual WhatsApp test verified inbound processing and TwiML replies, but not a complete customer-confirmed TMS write-back.
- Evaluation conversation state is process-local and is not designed for multi-instance production evaluation without shared session storage.
- The dashboard's human-takeover controls do not yet constitute a complete live agent assignment and notification workflow.
- Operational metrics combine TMS data and local SQLite activity; they are not a unified production analytics warehouse.
- Production deployment, monitoring, load testing, retention policy, privacy review and end-to-end operational validation remain outstanding.
- Intent and language quality should continue to be measured against the full sample conversation set and new representative customer messages.

## Discovery note

See [docs/discovery.md](docs/discovery.md) for the discovery summary, intended users, current process, success metrics, scope, non-scope, risks and operating constraints.

## License

No license has been added. Unless a license is added, standard copyright applies; reuse, modification and redistribution are not automatically granted.
