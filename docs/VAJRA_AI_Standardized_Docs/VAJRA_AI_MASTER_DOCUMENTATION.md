# VAJRA AI — Master Product & Architecture Specification

**Project Name:** VAJRA AI  
**Organization / Footer Branding:** Powered by Vajra Tech  
**Document ID:** VAJRA-AI-SPEC-2026  
**Codebase Reference:** `Customer_Churn_Predection_NLP`  
**Audit Basis:** Verified directly against repository source files, frontend bundles, configuration templates, and automated test suites.

---

## 1. Executive Summary & Project Identity

**VAJRA AI** is a multi-tenant B2B software platform built around **two distinct, independently deliverable products** powered by one shared Python (`FastAPI`) and `SQLite` backend:

1. **Product A — Vajra Review Studio (`review_manager`):** A customer review-suggestion and feedback-management web application for physical businesses across multiple service industries.
2. **Product B — Digital Business Card & Document Hub (`digital_card`):** A mobile-first digital business profile, contact-sharing (`vCard 3.0`), and PDF resource hub (`menus`, `brochures`, `catalogs`).

> **Important Technical Scope Clarification:**  
> Product A generates customer review suggestions using a **rule-based review suggestion generation system built on predefined phrases, templates, multilingual dictionaries, and deterministic composition logic** (`backend/app/core/dictionary/engine.py` and `backend/app/core/dictionary/phrases.py`). Product A does **not** use an external AI API in its default runtime, and does **not** train or fine-tune YOLO, RoBERTa, or any machine learning model for review generation.

---

## 2. Product Separation Overview

```mermaid
flowchart TB
    SharedBackend["Shared FastAPI Backend + SQLite (WAL) + Tenant & Entitlement Gate"]

    subgraph ProductA["Product A: Vajra Review Studio (review_manager)"]
        PA_Cust["Customer Mobile Flow (/review, /b/:tenant/review)"]
        PA_Portal["Owner Portal (Fixed 5-Section UI)"]
        PA_Admin["Internal Admin Template Studio (/admin)"]
    end

    subgraph ProductB["Product B: Digital Business Card & Document Hub (digital_card)"]
        PB_Cust["Public Digital Card (/b/:tenant/card)"]
        PB_Edit["Owner Card Editor (/owner)"]
        PB_Docs["PDF Menu & Document Hub"]
    end

    SharedBackend --> ProductA
    SharedBackend --> ProductB
```

| Attribute | Product A: Vajra Review Studio | Product B: Digital Business Card & Document Hub |
| :--- | :--- | :--- |
| **Entitlement Key** | `review_manager` | `digital_card` |
| **Frontend Application** | `NastaGhar/frontend` (`React 19`, `Vite 8`) | `Digital_Card/frontend` (`React 19`, `Vite 8`) |
| **Primary Routes** | `/review`, `/b/:tenant/review`, `/owner`, `/admin` | `/card`, `/b/:tenant/card`, `/owner` |
| **Core Purpose** | Multilingual customer review assistance, Google review redirection, and private management feedback | Mobile digital business identity, contact export, social/map links, and PDF menu/document sharing |
| **Footer Branding** | `Powered by Vajra Tech` | Managed business profile view |

---

## 3. Product A: Vajra Review Studio

### 3.1 Verified End-to-End Customer Workflow

1. **Business Review Page Entry:** A customer opens a business-specific QR or direct URL (such as `/b/:tenant/review` or `/review?business_id=...`). Optional query parameters (e.g., `?table=...`) are used only for background session/analytics attribution and are **not displayed** as table or counter badges on customer screens.
2. **Initial Screen Composition (`DynamicStudioTemplate.jsx`):**
   - On restaurant Studio themes (*Premium Dining*, *Traditional*, *Modern & Bold*), the initial mobile view renders an upper **full-bleed business cover photograph** (`~67%–71%` of viewport height across `320×720` through `430×932`) paired with a **light frosted-glass bottom panel** (`~30%` overlap composition) containing the business logo, business name, optional tagline, rating prompt, five interactive rating stars, rating label, `Continue` button, and `Powered by Vajra Tech` footer.
3. **Star Rating Selection (`1★` to `5★`):** The customer chooses a star rating. For lower ratings, the UI may offer an **optional** prompt to share private feedback directly with management, which the customer may dismiss (`No, continue`) without blocking Google review access.
4. **Category / Aspect Selection (`1` to `20` items):** The customer selects one or multiple review aspects configured for the business (canonical industry defaults plus owner-configured aspects and catalog offerings). Duplicate selections are normalized and up to `20` distinct categories are supported per request (`max_items=20`).
5. **Optional Personal Note:** The customer may enter free-text remarks (bounded at `1000` characters) or skip this field.
6. **Rule-Based Suggestion Generation (`POST /api/reviews/ideas`):** The backend executes `compose_dictionary_ideas` (`backend/app/core/dictionary/engine.py`) to return **three distinct suggestion styles**:
   - **Short & Natural**
   - **Medium & Expressive**
   - **Detailed & Personal**
7. **Review Editing & Clipboard Copy:** The customer can select any suggested style, customize the text inline (`Edit` / `Write own`), or copy the review text to the system clipboard (with a manual copy modal fallback if browser clipboard permissions are restricted).
8. **Google Review Redirection:** Clicking `Copy & Open Google Review` copies the prepared text and opens the business's validated Google review URL (`https://search.google.com/...` or Google Maps link). **Product A assists customers in preparing reviews; it does not directly publish reviews to Google via a Google Business Profile write API.**
9. **Optional Private Feedback Inbox:** Regardless of whether a customer visits Google Maps, any customer may optionally submit a direct private message to the business (`POST /api/reviews/private-feedback`), stored as an internal support ticket (`OPEN` → `ESCALATED` → `RESOLVED`).

### 3.2 Verified Review Suggestion Generation Architecture

Product A's review suggestion engine is implemented cleanly in [backend/app/core/dictionary/engine.py](file:///Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP/backend/app/core/dictionary/engine.py) and [backend/app/core/dictionary/phrases.py](file:///Volumes/D-Drive/Developer/Customer_Churn_Predection_NLP/backend/app/core/dictionary/phrases.py):

- **How Ideas Are Built (`compose_dictionary_ideas` & `compose_dictionary_review`):**
  - Uses curated, immutable dictionaries (`INDUSTRY_CONTEXT`, `SUBCATEGORY_CONTEXT`, `RATING_OPENINGS`, `TOPIC_CLAUSES`, `ADDITIONAL_TOPIC_CLAUSES`, `RATING_CLOSINGS`, `TOPIC_LOCALIZATIONS`, and `TOPIC_TOKEN_TRANSLATIONS`).
  - Incorporates the resolved business name, star rating (`1..5`), industry/subcategory context across **11 canonical industries**, **all deduplicated customer-selected aspects**, and optional personal note cleanly without inventing dishes, prices, staff names, or events.
  - Verifies that every selected category appears in the composed output via `evaluate_category_coverage()`.
- **Exact Role of `llm_provider.py` and `backend/app/models/`:**
  - `get_llm_provider()` defaults `LLM_PROVIDER` to `"local"` (`LocalLLMProvider`), which routes both `generate_review_ideas` and `generate_review` directly into `prompts.py` -> `compose_dictionary_ideas` / `compose_dictionary_review`.
  - Even if `LLM_PROVIDER` is configured to `"cloud"`, `CloudLLMProvider.generate_review_ideas` explicitly bypasses external APIs and calls `compose_dictionary_ideas` directly. `CloudLLMProvider.generate_review` is an **optional, inactive-by-default adapter** supporting `GEMINI_API_KEY` / `OPENAI_API_KEY` for `/api/reviews/generate` that falls back deterministically to the rule-based engine.
  - Inside `service.py`, `GlobalHybridModeController` (`AI_MODE` vs `DICTIONARY_MODE`) simply tracks host CPU/RAM pressure (`<= 70%` vs `> 70%`). When host resources are normal (`<= 70%`) and local `LLM_PROVIDER=local`, `POST /api/reviews/generate` still composes the review draft deterministically via `LocalLLMProvider` (`compose_dictionary_review`), and then runs optional **post-draft rating/tone consistency validation (`ReviewValidator`)** using pre-trained Hugging Face checkpoints (`cardiffnlp/twitter-roberta-base-sentiment-latest` and `cardiffnlp/twitter-roberta-base-irony`), falling back cleanly to `validate_dictionary_composition()` if models fail or are unavailable. **No YOLO or ML model training pipeline exists in Product A.**
  - When `AHRE` switches to `DICTIONARY_MODE` (`CPU > 70%`, `RAM > 70%`, `available RAM < 256.0 MB`, or unknown/stale metrics), both drafting and `validate_dictionary_composition()` run pure deterministic Python checks with zero PyTorch execution. In `CRITICAL_MODE` (`>= 95%` CPU/RAM or `< 128.0 MB` available RAM), `/api/reviews/ideas` and `/api/reviews/generate` fail closed with HTTP `503` (`RESOURCE_PRESSURE_CRITICAL`).

### 3.3 Language Support

Verified across `CustomerReview.jsx`, `phrases.py`, and `engine.py`:
- **Supported Languages:** **English** (`en`), **Romanized Hindi** (`hi`), and **Romanized Gujarati** (`gu`).
- **Detection Mechanism:** Detected automatically in the client browser from `navigator.languages` (with no manual language dropdown friction in the customer UI). Unsupported browser language codes fall back safely to English (`language_fallback: true`).
- **Script Policy:** Romanized Hindi and Romanized Gujarati suggestions are explicitly generated in natural **Latin script (`a-z`)** (verified by `validate_dictionary_composition` checking Unicode Devanagari `0x0900–0x097F` and Gujarati `0x0A80–0x0AFF` absence) for comfortable readability and editing on customer phones.

### 3.4 Multi-Role Governance & Access Boundaries

| Interface | Allowed Role | Implemented Capabilities | Access Restrictions |
| :--- | :--- | :--- | :--- |
| **Internal Admin Studio** (`VrajaAdmin.jsx`, `AdminTemplateStudio.jsx`) | Platform Super Administrator (`is_platform_admin=1`) | Tenant onboarding & suspension, entitlement toggling, **15 template categories / 45 visual templates**, logo (`<= 5 MiB`) & cover photo (`<= 20 MiB`, client-side resize optimization + focal position/zoom) upload, draft/publish lifecycle, default reset, Security Shield console | Strictly rejects business owners & customers (HTTP `403`) |
| **Client Owner Portal** (`OwnerPortal.jsx`, `UnifiedClientPortal.jsx`) | Authenticated Business Owner / Member | Fixed **5-section Product A layout**: (1) Home KPIs & insights, (2) Review Content/Aspects/Offerings & Google URL config, (3) Local-timezone Analytics & seasonal/festival comparisons, (4) Private Feedback Inbox triage, (5) Account Settings | **No** template/theme/color/font design editing and **no** internal QR code generator |
| **Customer Review View** (`CustomerReview.jsx`) | Anonymous Customer with session token (`X-Customer-Session`) | Views only the active **published** business configuration; selects rating, highlights, note, copies review, opens Google Review, optional private note | Never sees drafts, admin studio controls, theme pickers, or private tickets |

---

## 4. Product B: Digital Business Card & Document Hub

Product B is a standalone mobile digital presence application located under `Digital_Card/` and gated by the `digital_card` entitlement.

### 4.1 Verified Implemented Capabilities (`DigitalCard.jsx` & `DigitalCardEditor.jsx`)

- **Public Business Profile (`/b/:tenant/card`, `/card` — `DigitalCard.jsx`):**
  - Renders business display name, category badge, welcome tagline (`welcome_message` / `tagline`), operating hours, uploaded brand logo, optional cover image (`cover_image_path` layered with configurable `overlay_opacity`), curated `background_preset` (`VAJRA Midnight`, `Electric Cyber`, `Cyan Horizon`, `Bistro & Gourmet`, `Pulse Fitness & Power`, `Executive & Legal`, `Champagne Luxury`, `Solid Midnight`), and `primary_accent` CSS variables (`--vcard-accent`).
  - **One-Tap Contact Export:** Generates and downloads an **RFC 2426 vCard 3.0** (`.vcf`) containing business name, category, phone number, email, sanitized website URL, formatted street address, and welcome note.
  - **Social, Contact, Custom Links & Review CTA:** Conditionally renders social tiles (`Instagram`, `Facebook`, `YouTube` — hidden when absent), `Documents & Menu` PDF modal, `Save Contact`, `Call Us` (`tel:`), `WhatsApp`, `WhatsApp Group` (`whatsapp_group_url`), `Website` (`website_url`), `Featured Links` (`custom_links`), optional `"Review us on Google Maps"` banner (strictly gated on `show_review_button !== false` and valid `google_review_url`), `Find Us` address + Google Maps directions link, and the **`Powered by Vajra Tech`** footer.
  - **Client-Side URL & Color Validation:** Validates external `http(s)` links (`sanitizeExternalUrl`), asset URLs (`sanitizeAssetUrl`), and hex accent colors (`sanitizeHexColor`) before rendering to block unsafe schemes (`javascript:`, `data:`, `vbscript:`) and hides optional controls when unset or disabled.
- **PDF Document & Menu Hub:** Owners can upload, categorize (`Food Menu`, `Drinks & Bar Menu`, `Dessert Menu`, `Brochure / Flyer`, `Product Catalogue`, `Other PDF Document`), rename, and delete PDF files (up to `10 MiB`, validated by `%PDF-` signature & tenant isolation), which customers browse and open inside the `Documents & Menu` modal.
- **Owner Management UI (`DigitalCardEditor.jsx`):** Authenticated split editor separated into Identity Details, Appearance Studio, Contact Info, Social & Links, PDF Documents, and Publish Preview sections.

### 4.2 Implemented vs. Planned Roadmap Items (Product B)

- **Currently Implemented:** Public digital card rendering (`DigitalCard.jsx` + `appearancePresets.js`), RFC 2426 vCard export, conditional social/WhatsApp/WhatsApp Group/Website/map/phone/email/Featured Custom Links, `background_preset` / `overlay_opacity` / `primary_accent` theming, `show_review_button` gating, external URL sanitization, **`Powered by Vajra Tech`** footer attribution, PDF document upload & viewer (`<= 10 MiB`), owner card editor & API persistence, and `digital_card` entitlement enforcement.
- **Planned / Proposed (Not Yet Implemented in Product B UI):** Native interactive item-by-item dish menu builder, multi-staff sub-cards, card click telemetry charts, custom CNAME domain UI automation, and physical NFC card provisioning tool.

---

## 5. Verified Technology Stack & Implementation Status

| Layer | Technology | Verification Status | Evidence / Notes |
| :--- | :--- | :--- | :--- |
| **Frontend Framework** | **React `^19.2.7` + Vite `^8.1.1`** | **1. Currently Implemented** | `NastaGhar/frontend/package.json`, `Digital_Card/frontend/package.json` |
| **Frontend Linter** | **oxlint `^1.71.0`** | **1. Currently Implemented** | `package.json` lint scripts in both frontends |
| **Backend Framework & Runtime** | **Python (`3.12` local `.venv`; `3.11-slim` in `Dockerfile`) + FastAPI + Pydantic + Uvicorn** | **1. Currently Implemented** | `backend/app/main.py`, `requirements.txt`, `Dockerfile` (`--workers 1` default) |
| **Database** | **SQLite 3 (`WAL` mode)** | **1. Currently Implemented** | `backend/app/core/database/storage.py` (`reviews.sqlite3`, tenant-indexed tables) |
| **Product A Suggestion Engine** | **Rule-based dictionary & templates (`AHRE` dictionary engine)** | **1. Currently Implemented** | `backend/app/core/dictionary/engine.py` & `phrases.py` |
| **In-Process Admission & Queue** | **`AQRM` + `AHRE` (`ThreadPoolExecutor` + `TenantFairQueue`)** | **1. Currently Implemented** | `backend/app/core/inference/resource_guard.py`, `scheduler.py` |
| **Post-Draft Tone Validator (Optional/Background)** | **Hugging Face `cardiffnlp/twitter-roberta-*` via `torch`** | **1. Currently Implemented (Configurable Startup & Runtime Disable)** | Controlled by **`ENABLE_NLP_MODELS`** (default `true`) in `backend/app/config/settings.py` + `model_loader.py`, and **`ENABLE_STARTUP_MODEL_PRIMING`** (default `true`) in `backend/app/main.py`. Setting **`ENABLE_NLP_MODELS=false`** blocks PyTorch/Transformers/RoBERTa imports at boot and across all endpoints while routing review ideas, generation, validation, and manager replies to deterministic dictionary mode; `/api/predict` and `/api/debug` return safe `503 NLP_MODELS_DISABLED`. |
| **File Storage** | **Local tenant-isolated filesystem (`DOCUMENTS_PATH`)** | **1. Currently Implemented** | `backend/app/api/document_storage.py`, `studio_routes.py`, `routes.py` |
| **Authentication & Security** | **`scrypt` (RFC 7914), `nasta_owner_session` HTTP-only cookie (`8h` TTL), SHA-256 session tokens, `CSTO` (`240s`), Turnstile verification, Security Shield SQLite store** | **1. Currently Implemented** | `backend/app/core/auth/auth.py`, `customer_session.py`, `security_shield.py` |
| **Hot Backup Utility** | **`Project_Files/Scripts/backup_restore.py`** | **1. Currently Implemented (Manual CLI; no automated cron deployed)** | SQLite online backup + SHA-256 verification utility |
| **External Cloud LLM (`CloudLLMProvider`)** | **Optional Gemini / OpenAI HTTP adapter** | **2. Configured (Code-level option, off by default)** | `LLM_PROVIDER=local` default; inactive unless `LLM_PROVIDER=cloud` + API keys set |
| **Redis / Valkey** | **Valkey (`docker-compose.valkey.yml`, `security_store.py`)** | **2. Configured but Not Deployed to Production** | Local dev container configured; single-worker dev/test runs with in-memory fallback |
| **Container Image (`Dockerfile`)** | **Multi-stage Node 20 + Python 3.11 Docker build** | **2. Configured / Not Actively Deployed** | `Dockerfile` at repo root |
| **Reverse Proxy / HTTPS Termination** | **Caddy / Nginx + Cloudflare Proxy** | **3. Planned or Proposed** | No `nginx.conf` or `Caddyfile` exists in repo; Vite dev proxy used locally |
| **Cloud Infrastructure (Oracle OCI)** | **Oracle Cloud `VM.Standard.E2.1.Micro` / `A1.Flex`** | **3. Planned or Proposed** | Not provisioned or running in this repository |
| **Distributed Task Queues / Brokers** | **Celery / RabbitMQ / Kafka** | **4. Not Implemented** | Zero implementation anywhere in codebase |
| **YOLO / Object Detection / ML Model Training** | **YOLO, Model Training / Fine-Tuning Pipeline** | **4. Not Implemented** | Legacy offline churn/distilbert checkpoints on disk are unused in VAJRA AI runtime |
