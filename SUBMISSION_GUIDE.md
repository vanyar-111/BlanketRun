# Blanket Run — Hackathon Submission & Demo Guide

## 1. Pre-Submission Checklist (WeMakeDevs / AWS Tour Rules)
- [ ] **Public GitHub Repository:** https://github.com/vanyar-111/BlanketRun
- [ ] **Student Verification:** University enrollment verified via SheerID on your AWS Builder Center profile and WeMakeDevs account.
- [ ] **Demo Video (< 3 minutes on YouTube):** Public or Unlisted, tested in an **incognito / signed-out browser**.
- [ ] **Writeup:** Covers the problem, what you built, where AWS fits, and lists the AI coding tools used.

---

## 2. Commands to Run Live During Your Demo Recording

1. **Start full-stack app (Terminal 1):**
   ```powershell
   .\start-demo.ps1
   ```
   Open `http://localhost:5173` in your browser.

2. **Demonstrate AWS SAM CLI validation & build + tests (Terminal 2):**
   ```powershell
   $env:PATH = "$env:USERPROFILE\.local\bin;$env:PATH"
   sam validate -t infra/template.yaml --lint
   sam build -t infra/template.yaml
   .venv\Scripts\python.exe -m pytest
   ```

3. **Demonstrate DynamoDB Conditional-Write Race Prevention (Terminal 2, while `start-demo.ps1` is running):**
   ```powershell
   .venv\Scripts\python.exe scripts/demo_race_condition.py
   ```
   Expected output: Volunteer 1 gets `HTTP 200` (`CLAIMED`), Volunteer 2 gets `HTTP 409` (`CONFLICT`).

---

## 3. Suggested 3-Minute Demo Video Outline

- **0:00 – 0:25 | Problem:** Winter shelters face sudden shortages while collection centres struggle to coordinate volunteer drivers—and naive assignment risks two volunteers driving to pick up the same batch.
- **0:25 – 1:15 | Live App Walkthrough (`http://localhost:5173`):**
  - Show **Shelter Portal**: update winter item needs & urgency (`HIGH`).
  - Show **Collection Centre**: publish a new blanket/coat batch targeting the shelter.
  - Show **Volunteer Board**: claim a pickup run, mark **Picked Up**, then **Delivered**.
- **1:15 – 1:55 | Core Technical Feature — DynamoDB Conditional Writes:**
  - Show `ConditionExpression` in `backend/src/blanket_run/repositories/pickups.py` (`attribute_exists(pickup_id) AND #status = :available AND attribute_not_exists(volunteer_id)`).
  - Run `scripts/demo_race_condition.py` (or click Claim from two browser tabs) to show `200 OK` vs `409 Conflict`.
- **1:55 – 2:45 | AWS Architecture & SAM CLI Proof:**
  - Show `infra/template.yaml` (DynamoDB tables + `StatusCreatedIndex` / `VolunteerStatusIndex` GSIs, Python 3.12 Lambda, API Gateway HTTP API, `DynamoDBCrudPolicy`, plus `amplify.yml`).
  - Run `sam validate -t infra/template.yaml --lint`, `sam build -t infra/template.yaml`, and `pytest` (`35 passed`).

---

## 4. Short Writeup Template (Copy & Customize)

### Problem
During severe winter weather, local donation collection centres collect blankets, coats, and gloves while emergency shelters run short on specific items. Without real-time coordination, volunteers duplicate trips—or two volunteers claim the same pickup batch at once.

### Solution — Blanket Run
Blanket Run connects **Collection Centres**, **Shelters**, and **Volunteers** through a unified React + Vite web application backed by a serverless Python REST API:
- **Shelters** broadcast needed winter items and urgency levels (`HIGH`, `MEDIUM`, `LOW`).
- **Collection Centres** publish packed donation batches routed to shelters.
- **Volunteers** browse open runs, atomically claim pickups, and update delivery status (`AVAILABLE -> CLAIMED -> PICKED_UP -> DELIVERED`).

### Where AWS Fits
- **AWS SAM CLI (`infra/template.yaml`):** Defines the entire serverless stack as Infrastructure as Code (`sam validate --lint` and `sam build` verified locally).
- **Amazon DynamoDB + Conditional Writes:** Uses `BlanketRunLocations` (`TypeIndex` GSI) and `BlanketRunPickups` (`StatusCreatedIndex`, `VolunteerStatusIndex` GSIs) with `ConditionExpression` (`attribute_exists(pickup_id) AND #status = :available AND attribute_not_exists(volunteer_id)`) so two concurrent volunteers can never claim the same pickup.
- **AWS Lambda (Python 3.12) & Amazon API Gateway (HTTP API v2):** Layered `handlers -> services -> repositories -> domain` backend with strict input validation and HTTP `400/403/404/409` error mapping.
- **AWS Amplify Hosting (`amplify.yml`):** Monorepo build configuration ready to host the React + Vite frontend (`frontend/`).

### AI Coding Tools Used
- **Antigravity (Google Deepmind AI coding assistant):** Used for architecture planning, modular implementation, unit/integration test generation, and verification.
