# Chatty — clinic notes you say, not type

A clinic system built first for one real dental clinic (Dr. Sandhya's, in India) and designed to grow into a product.
The doctor talks; Chatty writes the note, finds the patient, books the follow-up, raises the bill, prints the
prescription and sends the patient a summary in their own language. The old appointment diaries get photographed page
by page, and every entry on a page becomes a dated visit in the right patient's history. Patients get their records,
X-rays, bills and appointments on their phone.

Files are encrypted before they are stored, phones keep almost nothing, and the records never depend on a single
computer: either the app runs on a server with its files in a cloud bucket, or the clinic computer sends an encrypted
backup to a second place every day (see [Where the data lives](#where-the-data-lives)).

## What each person can do

| Doctor | Receptionist | Patient (phone app) |
| --- | --- | --- |
| Dictate a visit by voice (or type); review a structured draft; save | Book, confirm app requests, send WhatsApp reminders | See next visit, request a visit |
| Tooth chart: every tooth's history, planned work and X-rays | Billing, record cash/UPI, confirm patients' UPI payments | Read visit summaries in their language, tap "Read it to me" |
| X-ray viewer: zoom, brightness, contrast, invert, side-by-side compare | Upload X-rays and reports | Upload reports the clinic asked for |
| Ask questions of the notes ("what did we do for Anil's 46?") | Digitise the old diaries (photograph pages; each entry is filed to its patient with its date) | Fill a medical history form (feeds the red alert chips) |
| Shade matching from a photo; 3D scan from a video | Lab cases: sent, back, fitted, overdue | Pay by UPI QR or one-tap UPI link, then "I have paid" |
| Morning huddle that can read the day aloud | Patient app invites over WhatsApp | Download their prescriptions |
| See where the data lives, back up now, print the recovery kit | | |

Small things that matter: medical alerts (blood thinners, allergies, diabetes…) are pulled out of what the doctor says and
shown in red everywhere; quotes and payments said aloud become bills ("quoted 6000, collected 1500" means 4500 due);
recordings made with no internet wait on the phone and upload by themselves; all times are shown in clinic time.

## How it is built

```
phone / tablet / laptop browser  ──https──►  Chatty server (FastAPI) ── Postgres (on the server or a managed service)
 React app (PWA-style)                         ├─ encrypted file store: a local folder or an S3-compatible bucket
 keeps only offline recordings                 ├─ daily encrypted backup to a second place (sync folder, USB, bucket)
                                               ├─ rules engine (dental.py): teeth, procedures, drugs, fees, dates, alerts
                                               ├─ optional AI (NVIDIA NIM): Whisper speech-to-text, note structuring,
                                               │   diary-page reading, patient summaries in 9 Indian languages
                                               ├─ scan3d/: phone-video 3D reconstruction + synthetic accuracy bench
                                               └─ shade.py: gray-card colour correction + CIEDE2000 shade match
```

* **Privacy by design.** Every uploaded file (X-rays, scans, recordings, diary pages) is encrypted with AES-256-GCM
  before it is stored, using the clinic's key (`CHATTY_MASTER_KEY`). A bucket or a backup folder only ever holds
  ciphertext, so a cloud provider or a lost USB drive cannot read it. Logins are per person with roles; patients can
  only ever reach their own file and only what the clinic shares. Sessions are HTTP-only cookies; every write needs a
  custom header (CSRF defence); file types are checked by their bytes, not their names; wrong passwords lock out after
  5 tries.
* **Works without AI.** With no `NVIDIA_API_KEY` the deterministic dental rules still structure typed notes, find the
  patient, extract teeth/drugs/fees/alerts and write an English summary, and diary pages can be typed in by hand. With
  a key you also get speech-to-text, diary reading and translated summaries. AI output is always checked against the
  rules (invalid tooth numbers, unknown procedures and impossible amounts are dropped) and nothing is saved until a
  person approves it.
* **Small phones stay fast.** Lists use server-made thumbnails; full images load only when opened; the phone stores
  nothing but not-yet-uploaded recordings.

## Run it locally

Prerequisites: Python 3.12, Node 20+, PostgreSQL 16 with pgvector (this repo's dev setup uses the `pgserver` wheel).

```bash
# backend
cd backend
python -m venv venv && venv\Scripts\activate        # or: source venv/bin/activate
pip install -r requirements.txt
# backend/.env needs DATABASE_URL (app role) and ADMIN_DATABASE_URL (superuser, for schema + grants);
# optional: NVIDIA_API_KEY (AI help) and BACKUP_DIR or S3 settings (see "Where the data lives")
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

## Where the data lives

Three things make up a clinic: the **database** (patients, visits, bills), the **files** (X-rays, recordings, diary
pages, scans — always encrypted) and the **clinic key** (`CHATTY_MASTER_KEY`, which unlocks the files and backups).
Phones and tablets keep none of them, only recordings still waiting to upload. Pick one of two set-ups; the doctor's
Settings page shows which one is running.

**A. No single computer (recommended once the clinic relies on it).** Run the backend on a small cloud server, keep the
database in a managed Postgres with pgvector (Neon, Supabase, AWS RDS, Azure Database for PostgreSQL) and the files in
an S3-compatible bucket (AWS S3, Cloudflare R2, Backblaze B2, MinIO). The clinic's laptops and phones just open the web
address. A dead laptop loses nothing. The bucket and the database provider only ever see encrypted files.

```bash
DATABASE_URL=postgresql://chatty_app:...@your-db-host/chatty?sslmode=require   # postgres:// and sslmode are accepted
ADMIN_DATABASE_URL=postgresql://admin:...@your-db-host/chatty?sslmode=require
STORAGE_BACKEND=s3
S3_BUCKET=chatty-clinic
S3_ENDPOINT_URL=https://<account>.r2.cloudflarestorage.com   # leave empty for AWS S3
S3_REGION=auto                                               # R2: auto; AWS: your region, e.g. ap-south-1
S3_ACCESS_KEY_ID=...
S3_SECRET_ACCESS_KEY=...
COOKIE_SECURE=1
CHATTY_MASTER_KEY=...    # set as a server secret and keep the printed recovery kit
CHATTY_REQUIRE_KEY=1     # init_db.py then stops instead of writing a new key into a .env that may not survive
```

With `STORAGE_BACKEND=s3`, the daily database backup also goes into the bucket (under `chatty/backups/`).

**B. One clinic computer, with a daily copy somewhere else.** Keep everything on the clinic computer and set
`BACKUP_DIR` to a folder that leaves it — a Google Drive or OneDrive folder that syncs, or a USB drive.

```bash
BACKUP_DIR='G:\My Drive\Chatty backups'
BACKUP_KEEP=30             # how many daily snapshots to keep
BACKUP_EVERY_HOURS=24      # checked every half hour, so a computer switched off at night catches up in the morning
```

Each backup is one encrypted file of the database (everything except sign-in sessions). When files are kept on the
clinic computer, every new file is copied too; they are already encrypted, so the copy is as well.

```bash
python backup.py now                       # back up immediately (also: Settings → Back up now)
python backup.py list                      # what is in each backup place
python backup.py verify latest             # open the newest backup and count its rows, without restoring
python backup.py restore latest            # on a new computer: rebuild the database and files from the backup
python backup.py restore latest --dir E:\chatty-backups --force   # from a USB drive, replacing existing data
```

**The recovery kit.** A backup is useless without the clinic key, and the key must never sit inside the backup. The
doctor opens Settings → Recovery kit, types their password, and prints one page with the key (and a QR code) and the
four restore steps. Keep it locked away: the sheet plus a backup is the whole clinic.

## AI with NVIDIA NIM

Get a free key at [build.nvidia.com](https://build.nvidia.com) ("Get API Key") and put it in `backend/.env` as
`NVIDIA_API_KEY=nvapi-...`, then restart. That turns on:

| What | Model (changeable in `.env`) | How |
| --- | --- | --- |Understand
| Speech to text | `whisper-large-v3` (`NVIDIA_ASR_FUNCTION`) | Riva gRPC; audio is decoded on the server (PyAV), cut at pauses into pieces of at most 28 s, silent pieces skipped. Speaks English, Hindi, Kannada and other Indian languages |
| English fallback | `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` (`NVIDIA_SPEECH_MODEL`) | Used only if Whisper fails and the recording is English |
| Note structuring, summaries, questions | `nvidia/nemotron-3.5-super-vl-120b-a12b` (`NVIDIA_TEXT_MODEL`) | JSON output, always merged with and checked by the rules |
| Reading diary pages | the same model (`NVIDIA_VISION_MODEL`) | Page photo resized to at most 2048 px |

**Before real patients.** NVIDIA's free hosted endpoints are a trial service: the model pages ask you not to upload
confidential or personal data, and use is logged. Use the free key with the demo clinic. For real recordings and diary
pages, either use a paid NVIDIA plan or run the same NIM containers on a GPU server the clinic controls, and point
Chatty at it (self-hosted NIM ignores the key, but `NVIDIA_API_KEY` must still be set to something):

```bash
NVIDIA_BASE_URL=http://your-gpu-server:8000/v1
NVIDIA_ASR_SERVER=your-gpu-server:50051
NVIDIA_API_KEY=self-hosted
```

## Old diaries

The clinic's history lives in appointment diaries: one page per day, several patients per page, written as
"Ramesh — RCT 36 started, 4500/- pd 1500". **Old diaries** (in the staff menu; under More on a phone) turns those pages
into history:

1. Photograph the pages **in diary order** (up to 60 at a time).
2. Each page is read into separate entries: date, name, phone if written, what was done, amounts.
3. Dates carry forward: an entry with no date takes the date above it, and a page with no date continues the previous
   page. Each entry says where its date came from ("written 14/3", "carried over from the previous page").
4. Each entry is matched to an existing patient (by name and phone), or offered as a new patient, or ticked
   "Not a patient" (supplier notes, reminders).
5. The receptionist or doctor checks the page next to its photo and presses **File**. Every entry becomes a visit on
   its own date, with the diary wording kept exactly as written, teeth and procedures picked out, and allergies or
   blood thinners raised as alerts.

What it deliberately does not do: it does not create bills from old amounts (they are shown on the visit, not added to
the balance), it never shows the diary page to patients (it has other people's names on it), and the patient's app
only says "From the clinic's records: Root Canal Treatment (tooth 36)". Without an AI key, pages wait for the entries
to be typed in, with the same matching and date carry-over.

## Tests

```bash
cd backend
pytest -m "not slow"     # 47 tests: rules engine, diary dates, NVIDIA calls (mocked), audio, storage + backups, API flows
pytest -m slow           # 2 blind 3D reconstructions of a synthetic arch (about 80 s)
ruff check --select F,E9 .
cd ../frontend && npx tsc -b && npx eslint src
```

The API tests run a whole clinic day against a separate `chatty_test` database: dictation to draft to approved visit,
bill and appointment; patient invite and activation; the patient seeing only shared files (and getting 404 on the
rest); UPI claim and staff confirmation; diary pages with several patients each, dates carried across pages, a new
patient created once, no bills, and the patient never seeing the page; shade calibration and matching. The storage
tests use a fake S3 bucket (moto) and check it only ever holds ciphertext; the backup test restores into a second
database and a fresh file folder, and checks that the wrong key is refused. The NVIDIA tests check requests and replies
against NVIDIA's documented API (queued 202 replies, rate limits, bad keys, the English-only fallback) without a
network; they have not yet been run against the live service with a real key.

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
                     bills, UPI, lab, huddle, settings, team), imports (old diaries), scans (3D + shade), portal,
                     system (where the data lives, backup now, recovery kit)
  dental.py          deterministic dental extraction; matching.py fuzzy patient matching
  diary.py           diary pages: written dates, carrying dates across entries and pages, amounts
  ai_adapter.py      NVIDIA NIM calls (Whisper over Riva, Nemotron for text and pages), checked by the rules
  audio_tools.py     decode any recording to 16 kHz mono, cut at pauses, skip silence
  storage.py         AES-GCM file store (local folder or S3 bucket), byte-level type checks, thumbnails
  backup.py          encrypted backups, scheduler, `python backup.py now|list|verify|restore`
  config.py          every setting, read from backend/.env
  scan3d/            board, camera, synth, recon, metrics, budget, benchmark, ply
  tests/
frontend/src/
  views/staff/       Today, Patients, PatientPage, Record + DraftReview, Schedule, Billing, Lab, ImportNotes,
                     Scan3D, Shade, SettingsPage
  views/patient/     Home, Visits, Files, Bills, History
  ui/                Shell, Recorder (live waveform + offline queue), ToothChart, ImageViewer, ModelViewer, …
```
