# Chatty — clinic notes you say, not type

A clinic system built first for one real dental clinic (Dr. Sandhya's, in India) and designed to grow into a product.
The doctor talks; Chatty writes the note, finds the patient, books the follow-up, raises the bill, prints the
prescription and sends the patient a summary in their own language. The paper files from the last twenty years get
photographed and filed. Patients get their records, X-rays, bills and appointments on their phone.

Everything lives on the clinic's own computer. Files are encrypted. Phones keep almost nothing.

## What each person can do

| Doctor | Receptionist | Patient (phone app) |
| --- | --- | --- |
| Dictate a visit by voice (or type); review a structured draft; save | Book, confirm app requests, send WhatsApp reminders | See next visit, request a visit |
| Tooth chart: every tooth's history, planned work and X-rays | Billing, record cash/UPI, confirm patients' UPI payments | Read visit summaries in their language, tap "Read it to me" |
| X-ray viewer: zoom, brightness, contrast, invert, side-by-side compare | Upload X-rays and reports | Upload reports the clinic asked for |
| Ask questions of the notes ("what did we do for Anil's 46?") | Digitise old paper case sheets (batch photos, review, file) | Fill a medical history form (feeds the red alert chips) |
| Shade matching from a photo; 3D scan from a video | Lab cases: sent, back, fitted, overdue | Pay by UPI QR or one-tap UPI link, then "I have paid" |
| Morning huddle that can read the day aloud | Patient app invites over WhatsApp | Download their prescriptions |

Small things that matter: medical alerts (blood thinners, allergies, diabetes…) are pulled out of what the doctor says and
shown in red everywhere; quotes and payments said aloud become bills ("quoted 6000, collected 1500" means 4500 due);
recordings made with no internet wait on the phone and upload by themselves; all times are shown in clinic time.

## How it is built

```
phone / tablet / laptop browser  ──https──►  clinic computer (FastAPI + Postgres + encrypted file store)
 React app (PWA-style)                         ├─ rules engine (dental.py): teeth, procedures, drugs, fees, dates, alerts
 keeps only offline recordings                 ├─ optional AI (Groq): Whisper speech-to-text, note structuring,
                                               │   handwriting reading, patient summaries in 9 Indian languages
                                               ├─ scan3d/: phone-video 3D reconstruction + synthetic accuracy bench
                                               └─ shade.py: gray-card colour correction + CIEDE2000 shade match
```

* **Privacy by design.** One server at the clinic. Every uploaded file (X-rays, scans, recordings, case-sheet photos) is
  encrypted with AES-256-GCM using a key that only that machine has (`CHATTY_MASTER_KEY` in `backend/.env` — back it up
  separately). Logins are per person with roles; patients can only ever reach their own file and only what the clinic
  shares. Sessions are HTTP-only cookies; every write needs a custom header (CSRF defence); file types are checked by
  their bytes, not their names; wrong passwords lock out after 5 tries.
* **Works without AI.** With no `GROQ_API_KEY` the deterministic dental rules still structure typed notes, find the
  patient, extract teeth/drugs/fees/alerts and write an English summary. With a key you also get speech-to-text,
  handwriting reading and translated summaries. AI output is always checked against the rules (invalid tooth numbers,
  unknown procedures and impossible amounts are dropped) and nothing is saved until a person approves it.
* **Small phones stay fast.** Lists use server-made thumbnails; full images load only when opened; the phone stores
  nothing but not-yet-uploaded recordings.

## Run it locally

Prerequisites: Python 3.12, Node 20+, PostgreSQL 16 with pgvector (this repo's dev setup uses the `pgserver` wheel).

```bash
# backend
cd backend
python -m venv venv && venv\Scripts\activate        # or: source venv/bin/activate
pip install -r requirements.txt
# backend/.env needs DATABASE_URL (app role) and ADMIN_DATABASE_URL (superuser, for schema + grants)
python init_db.py            # creates tables, grants the app role, generates CHATTY_MASTER_KEY
python seed_demo.py --password "choose-one"   # optional demo clinic: logins sandhya / asha / 9000000101
uvicorn main:app --port 8888

# frontend (second terminal)
cd frontend
npm install
npm run dev                  # http://localhost:5173  (proxies /api to :8888)
```

On a fresh database the login screen offers "Set up your clinic" instead of the demo seed. For production, run
`npm run build`; FastAPI then serves `frontend/dist` itself, so one process and one origin serve everything. Put it
behind HTTPS (for example Caddy, or a Tailscale/Cloudflare tunnel for remote access): browsers only allow the
microphone and camera on HTTPS or localhost.

## Tests

```bash
cd backend
pytest -m "not slow"     # 26 tests: rules engine, colour science, full API flows, permissions, CSRF, lockout
pytest -m slow           # 2 blind 3D reconstructions of a synthetic arch (about 80 s)
ruff check --select F .
cd ../frontend && npx tsc -b && npx eslint src
```

The API tests run a whole clinic day against a separate `chatty_test` database: dictation to draft to approved visit,
bill and appointment; patient invite and activation; the patient seeing only shared files (and getting 404 on the
rest); UPI claim and staff confirmation; handwritten pages with AI off; shade calibration and matching.

## 3D scanning from a phone video (research preview)

**Idea.** Intraoral scanners cost lakhs. A phone camera has enough pixels; what it lacks is (1) knowing exactly where it
is in every frame and (2) true millimetre scale. A printed ChArUco marker that stays fixed to the teeth gives both:
each frame's pose comes straight from the marker (no drift, scale built in). Depth then comes from multi-view stereo.

**Pipeline** (`backend/scan3d/`): frame selection by sharpness → marker detection → camera self-calibration (Zhang's
method) → per-frame pose (IPPE + Levenberg–Marquardt) → plane sweep in jaw-frame heights with centre-weighted NCC on
band-passed images → sub-step parabola refinement → edge and cross-view consistency filtering → voxel fusion → mesh.

**The maths, as an error budget** (`scan3d/budget.py`). Two-view depth noise is σZ = Z²·σd / (f·B); fusing n views
divides it by about √(n−1); scale error is the print error divided by the marker size, times the arch span. At 10 cm
with a 1280-px frame, that predicts about 63 µm; the benchmark measured 62.6 µm median.

**How it is tested.** A synthetic arch (14 teeth with cusps on the marker board) is rendered by exact ray casting with
known cameras, then reconstructed blind and scored against the analytic surface:

| Synthetic benchmark | 640×480 (quick) | 1280×960 (standard) |
| --- | --- | --- |
| Median surface error | 95 µm | 63 µm |
| 95th percentile | 440 µm | 286 µm |
| Surface captured within 0.2 mm | 31 % | 56 % |
| Camera position error | 33 µm | 27 µm |
| Runtime on a laptop CPU | ~50 s | ~5 min |

The bench also caught real physics: a **phone flash** (light moving with the camera) biases depth by 0.4–0.9 mm
because shading on curved enamel triangulates inside the tooth, so the protocol is *flash off, fixed chair light on*.
A marker printed 1 % too big shows up as a 1 % scale error, as it should (tested).

**What it is not yet.** Synthetic results are a ceiling, not a clinical claim. Next: (1) scan a typodont glued on the
printed marker and compare with a lab scanner (ISO 20896-style trueness and precision, repeated scans); (2) design a
bite-tray marker that stays rigid to the jaw in the mouth; (3) slanted-plane (PatchMatch-style) matching to fix steep
tooth walls; (4) cross-polarised capture for wet enamel. Until (1) passes, use it for monitoring and demos, not crowns.

## Shade matching

Photograph the tooth next to an 18 % gray card under the chair light. The card removes the colour cast and exposure
(per-channel gains in linear RGB), the tooth is measured in CIELAB, and matched against the clinic's own shade guide
photographed the same way, using CIEDE2000 (checked against Sharma et al.'s published test pairs). ΔE00 ≤ 0.8 is
treated as invisible and ≤ 1.8 as clinically acceptable.

## Layout

```
backend/
  main.py            app, CSRF + security headers, serves the built frontend
  routers/           auth, patients, clinical (voice, drafts, visits, ask), documents, desk (appointments, tasks,
                     bills, UPI, lab, huddle, settings, team), imports (handwritten), scans (3D + shade), portal
  dental.py          deterministic dental extraction; matching.py fuzzy patient matching
  ai_adapter.py      Groq calls, always merged with and checked by the rules
  storage.py         AES-GCM file store, byte-level type checks, thumbnails
  scan3d/            board, camera, synth, recon, metrics, budget, benchmark, ply
  tests/
frontend/src/
  views/staff/       Today, Patients, PatientPage, Record + DraftReview, Schedule, Billing, Lab, ImportNotes,
                     Scan3D, Shade, SettingsPage
  views/patient/     Home, Visits, Files, Bills, History
  ui/                Shell, Recorder (live waveform + offline queue), ToothChart, ImageViewer, ModelViewer, …
```
