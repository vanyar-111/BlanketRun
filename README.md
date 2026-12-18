# Blanket Run

A serverless winter donation coordination platform connecting **Collection Centres**, **Volunteers**, and **Shelters**.

## Architecture

- **Frontend:** React + Vite SPA (`frontend/`), ready for **AWS Amplify Hosting** (`amplify.yml`).
- **API:** **Amazon API Gateway (HTTP API v2)** routing RESTful JSON requests to **AWS Lambda (Python 3.12)**.
- **Database:** **Amazon DynamoDB** (`Locations` and `Pickups` tables) with Global Secondary Indexes (`TypeIndex`, `StatusCreatedIndex`, `VolunteerStatusIndex`).
- **Infrastructure:** Defined in **AWS SAM** (`infra/template.yaml`).

### Preventing Double-Claiming with DynamoDB Conditional Writes

The core concurrency invariant is enforced at the database level inside [`PickupsRepository.claim_pickup`](backend/src/blanket_run/repositories/pickups.py):

```python
ConditionExpression=(
    "attribute_exists(pickup_id) AND #status = :available "
    "AND attribute_not_exists(volunteer_id)"
)
```

DynamoDB evaluates the condition and applies the update atomically on the partition key `pickup_id`. If two volunteers attempt to claim the same pickup concurrently, the first succeeds (`200 OK`, moving `status` to `CLAIMED` and setting `volunteer_id`) while the second fails with `ConditionalCheckFailedException`, which the API translates into `409 Conflict`.

## Project Structure

```text
BlanketRun/
├── backend/src/blanket_run/
│   ├── domain/         # Entities, status state machine, input validators, typed errors
│   ├── repositories/   # DynamoDB repositories & ConditionExpression guards
│   ├── services/       # Cross-entity coordination business logic
│   ├── handlers/       # API Gateway HTTP API v2 Lambda handler
│   └── local_server.py # Local HTTP bridge using seeded moto DynamoDB
├── frontend/           # React + Vite coordination dashboard
├── infra/template.yaml # AWS SAM infrastructure template
├── tests/              # Unit & moto-backed integration tests
└── amplify.yml         # AWS Amplify Hosting build spec
```

## Local Development & Testing

### 1. Run Backend Tests

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest
```

### 2. Run Full-Stack Locally (One Command)

```powershell
.\start-demo.ps1
```

Or run them in two terminals:

Terminal 1 (seeded local API on `http://127.0.0.1:8000` using the exact Lambda handler):

```powershell
$env:PYTHONPATH="backend/src"
.venv\Scripts\python.exe -m blanket_run.local_server
```

Terminal 2 (React + Vite frontend on `http://localhost:5173`):

```powershell
pnpm --dir frontend install
pnpm --dir frontend run dev
```

While running, test the double-claim `409 Conflict` race guard live in another terminal:

```powershell
.venv\Scripts\python.exe scripts/demo_race_condition.py
```

### 3. Local AWS SAM Validation & Build (No AWS Account Required)

```powershell
sam validate -t infra/template.yaml --lint
sam build -t infra/template.yaml
```

See [SUBMISSION_GUIDE.md](SUBMISSION_GUIDE.md) for the 3-minute demo outline and hackathon writeup template.

## Deploying to AWS (When Ready)

1. **Deploy Backend (AWS SAM CLI):**
   ```bash
   sam build -t infra/template.yaml
   sam deploy --guided --template-file .aws-sam/build/template.yaml
   ```
   Copy the `ApiBaseUrl` output from SAM.
2. **Deploy Frontend (AWS Amplify Hosting):**
   - Connect the `vanyar-111/BlanketRun` GitHub repository in AWS Amplify Console.
   - Amplify automatically picks up `amplify.yml` (`appRoot: frontend`).
   - Add environment variable `VITE_API_BASE_URL` = `<ApiBaseUrl>`.
   - Optionally re-deploy the SAM stack with `AllowedOrigin` set to your Amplify domain.
