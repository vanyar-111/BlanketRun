# Blanket Run

**A serverless winter donation coordination platform connecting Collection Centres, Volunteers, and Shelters.**

Built for **Winter Hacks (WeMakeDevs × AWS)** — prioritizing an end-to-end working MVP with database-level concurrency safety so two volunteers can never claim the same donation pickup.

---

## Problem

During severe winter cold waves, donation collection centres accumulate blankets, winter coats, and gloves while emergency shelters face urgent shortages. Without real-time coordination:
- Shelters cannot broadcast urgent item needs to nearby collection centres.
- Volunteers risk duplicating trips or arriving at a collection centre after another volunteer already picked up the batch.

## Solution

Blanket Run provides a unified coordination workflow across three actors:
1. **Shelters** register their location, broadcast needed winter items, set urgency (`HIGH`, `MEDIUM`, `LOW`), and track incoming deliveries.
2. **Collection Centres** publish packed winter donation batches routed to a shelter in need.
3. **Volunteers** browse open pickups, atomically claim a run, and update delivery progress (`AVAILABLE → CLAIMED → PICKED_UP → DELIVERED`, or release a claim back to `AVAILABLE`).

---

## Architecture & AWS Stack

```text
+-----------------------------------+
|   React + Vite SPA (frontend/)    |
|  [Volunteer | Centre | Shelter]   |
|     AWS Amplify (amplify.yml)     |
+-----------------+-----------------+
                  | HTTPS (JSON)
                  v
+-----------------------------------+
|   Amazon API Gateway (HTTP API)   |
|   CORS + Route -> Python Lambda   |
+-----------------+-----------------+
                  | APIGateway v2 Event
                  v
+-----------------------------------+
|   AWS Lambda (Python 3.12)        |
|  handlers/ -> services/ ->        |
|  repositories/ -> domain/         |
+-----------------+-----------------+
                  | boto3
                  v
+-----------------------------------+
|         Amazon DynamoDB           |
|  - BlanketRunLocations (+ GSI)    |
|  - BlanketRunPickups (+ 2 GSIs)   |
+-----------------------------------+
```

- **Frontend:** React 19 + Vite 6 (`frontend/`), configured for **AWS Amplify Hosting** ([amplify.yml](amplify.yml)).
- **Backend:** Modular Python 3.12 (**AWS Lambda** + **Amazon API Gateway HTTP API v2**) with zero external runtime dependencies beyond AWS's built-in `boto3`.
- **Database:** **Amazon DynamoDB** (`PAY_PER_REQUEST`) defined in **AWS SAM** ([infra/template.yaml](infra/template.yaml)).
- **Local AWS Workflow:** Validated and built locally with **AWS SAM CLI** (`sam validate --lint`, `sam build`) and run locally through the exact Lambda handler via `moto`-backed DynamoDB ([local_server.py](backend/src/blanket_run/local_server.py)).

---

## Core Technical Highlight: Preventing Double-Claiming via DynamoDB Conditional Writes

To prevent two volunteers from claiming the same donation pickup concurrently, [`PickupsRepository.claim_pickup`](backend/src/blanket_run/repositories/pickups.py) enforces atomicity inside DynamoDB using a `ConditionExpression`:

```python
ConditionExpression=(
    "attribute_exists(pickup_id) AND #status = :available "
    "AND attribute_not_exists(volunteer_id)"
)
```

1. When Volunteer A and Volunteer B attempt `POST /pickups/{pickup_id}/claim` at the same time, DynamoDB serializes writes on the `pickup_id` partition key.
2. Volunteer A's `UpdateItem` succeeds (`200 OK`), setting `status = "CLAIMED"`, assigning `volunteer_id`, and incrementing `version`.
3. Volunteer B's `UpdateItem` fails with `ConditionalCheckFailedException`, which the API maps to **`409 Conflict`**, prompting Volunteer B's UI to warn them and refresh the open feed.
4. Subsequent transitions (`PICKED_UP`, `DELIVERED`, claim release, and centre `CANCELLED`) use the same `ConditionExpression` pattern to enforce ownership (`403 Forbidden`) and valid state-machine transitions (`409 Conflict`).

---

## DynamoDB Schema

Defined in [infra/template.yaml](infra/template.yaml) and [dynamodb.py](backend/src/blanket_run/repositories/dynamodb.py):

- **`LocationsTable`** (`PK: location_id`)
  - `TypeIndex` GSI (`PK: location_type`, `SK: name`) — lists Centres or Shelters without a table `Scan`.
- **`PickupsTable`** (`PK: pickup_id`)
  - `StatusCreatedIndex` GSI (`PK: status`, `SK: created_at`) — queries open (`AVAILABLE`) or completed pickups newest-first.
  - `VolunteerStatusIndex` GSI (`PK: volunteer_id`, `SK: created_at`) — queries a volunteer's active and past runs.

---

## API Endpoints

| Method & Path | Purpose |
| :--- | :--- |
| `GET /health` | Service health check |
| `POST /locations` | Register a Collection Centre or Shelter |
| `GET /locations?type=CENTRE\|SHELTER` | List locations via `TypeIndex` |
| `PATCH /locations/{location_id}/needs` | Update a Shelter's needed winter items and urgency |
| `POST /pickups` | Publish a new donation pickup batch (`AVAILABLE`) |
| `GET /pickups?status=...` | List pickups by status (`StatusCreatedIndex`) or `volunteer_id` (`VolunteerStatusIndex`) |
| `POST /pickups/{pickup_id}/claim` | Atomically claim an `AVAILABLE` pickup (`409 Conflict` on race) |
| `POST /pickups/{pickup_id}/status` | Advance (`PICKED_UP`, `DELIVERED`), release (`AVAILABLE`), or `CANCELLED` |

---

## Project Structure

```text
BlanketRun/
├── backend/src/blanket_run/
│   ├── domain/           # Entities, state machine, input validators, typed errors
│   ├── repositories/     # DynamoDB repositories & ConditionExpression guards
│   ├── services/         # Cross-entity coordination business logic
│   ├── handlers/         # API Gateway HTTP API v2 Lambda handler & CORS
│   └── local_server.py   # Local HTTP bridge using seeded moto DynamoDB
├── frontend/             # React + Vite coordination dashboard
├── infra/template.yaml   # AWS SAM template (DynamoDB, Lambda, HTTP API, IAM)
├── scripts/              # Race-condition demonstration script
├── tests/                # 35 unit & moto-backed integration tests
├── amplify.yml           # AWS Amplify Hosting build spec
└── start-demo.ps1        # One-command local full-stack launcher
```

---

## Running & Verifying Locally

### 1. Run the Automated Test Suite (`35` tests)

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest
```

### 2. Validate & Build with AWS SAM CLI

```powershell
sam validate -t infra/template.yaml --lint
sam build -t infra/template.yaml
```

### 3. Run the Full-Stack App Locally

```powershell
.\start-demo.ps1
```

- Local API (Lambda handler + seeded `moto` DynamoDB): `http://127.0.0.1:8000`
- React + Vite UI: `http://localhost:5173`

While `start-demo.ps1` is running, test the `409 Conflict` double-claim guard from another terminal:

```powershell
.venv\Scripts\python.exe scripts/demo_race_condition.py
```

### 4. Deploy to AWS (When Deploying to an Active AWS Account)

```bash
sam build -t infra/template.yaml
sam deploy --guided --template-file .aws-sam/build/template.yaml
```

Set `VITE_API_BASE_URL` in **AWS Amplify Hosting** (which uses [amplify.yml](amplify.yml)) to the `ApiBaseUrl` output from SAM.

---

## AI Coding Tools Used

- **Antigravity (Google Deepmind AI coding assistant):** Used for architecture planning, modular implementation, unit/integration test creation, and SAM/build verification.
