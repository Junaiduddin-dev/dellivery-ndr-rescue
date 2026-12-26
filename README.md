# Dellivery NDR Rescue

AI-powered failed delivery recovery platform for COD shipments.

## Overview

Dellivery NDR Rescue helps operations teams recover failed deliveries through multilingual customer conversations and Transport Management System (TMS) integration.

## Features

- NDR event retrieval from the TMS.
- Customer conversation workflows.
- English, Hindi, Hinglish and Tamil language detection.
- Delivery reattempt scheduling.
- Address correction and validation.
- Prepaid conversion and RTO confirmation.
- Customer STOP / opt-out handling.
- Duplicate-write protection and uncertain-operation handling.
- Operations dashboard and shipment timeline.
- Evaluation endpoints and pilot metrics.

## Architecture

TMS API ? FastAPI backend ? Conversation orchestrator ? Customer interaction ? TMS write-back ? Operations dashboard.

## Technology Stack

**Backend:** Python, FastAPI, SQLite, HTTPX

**Frontend:** React, Vite, JavaScript

**Testing:** Pytest

## Local Setup

### Backend

1. Create and activate a Python virtual environment.
2. Install dependencies:

   `pip install -r requirements.txt`

3. Copy `.env.example` to `.env`.
4. Configure your own TMS API key and application API key.
5. Start the backend:

   `uvicorn backend.app.main:app --reload`

Backend: http://localhost:8000

### Frontend

Open another terminal:

`cd frontend`

Install dependencies:

`npm install`

Start the development server:

`npm run dev`

Dashboard: http://localhost:5173

## Evaluation Results

Pilot dataset: 300 records, with 279 cases containing messages.

| Metric | Accuracy |
|---|---:|
| Intent classification | 73.66% |
| Language detection | 93.19% |

These are first-message evaluation results, not full-conversation success rates.

## Tests

Run backend tests:

`python -m pytest backend/app/ -v`

Run frontend production build:

`cd frontend && npm run build`

## Security

- Never commit `.env` or API credentials.
- Customer sample data and local databases are excluded from Git.
- Validate customer confirmation before performing recovery write-backs.
- Avoid retrying uncertain TMS write operations without reconciliation.

## Project Status

Core backend and frontend builds have been verified. Further end-to-end, deployment and operational validation is required before production use.

## License

Add an appropriate license before public distribution.
