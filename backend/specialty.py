# backend/specialty.py
"""
Specialty packs keep the clinical engine vertical-agnostic.

The STT -> intent -> RAG -> financial-extraction pipeline is identical for every
healthcare vertical in India. Only the clinician noun, the procedure vocabulary
and the note structure change. Set SPECIALTY in .env to retarget the backend.
"""
import os

SPECIALTY_PACKS = {
    "dentistry": {
        "label": "Dental Practice",
        "clinician": "dentist",
        "encounter_noun": "visit",
        "procedures": [
            "Consultation", "Scaling & Polishing", "Composite Filling",
            "Root Canal Treatment", "Crown", "Bridge", "Extraction",
            "Implant", "Clear Aligners", "Fixed Orthodontics", "Whitening",
            "Denture", "Pulpectomy", "Flap Surgery",
        ],
        "note_sections": ["Chief Complaint", "Findings", "Procedure Done", "Plan"],
        "domain_terms": (
            "tooth numbering (FDI/Universal), quadrant, occlusion, caries, "
            "periodontitis, pulpitis, IOPA, OPG"
        ),
    },
    "dermatology": {
        "label": "Skin & Aesthetics",
        "clinician": "dermatologist",
        "encounter_noun": "session",
        "procedures": [
            "Consultation", "Acne Management", "Chemical Peel",
            "Laser Hair Reduction", "PRP (Hair)", "Botulinum Toxin",
            "Dermal Filler", "Cryotherapy", "Microneedling",
        ],
        "note_sections": ["Presenting Concern", "Examination", "Procedure Done", "Plan"],
        "domain_terms": "Fitzpatrick type, lesion morphology, comedones, alopecia grade",
    },
    "physiotherapy": {
        "label": "Physiotherapy & Rehab",
        "clinician": "physiotherapist",
        "encounter_noun": "session",
        "procedures": [
            "Initial Assessment", "Manual Therapy", "Dry Needling",
            "Post-Operative Rehab", "Sports Rehab", "Home Visit",
            "Electrotherapy", "Gait Training",
        ],
        "note_sections": ["Subjective", "Objective", "Assessment", "Plan"],
        "domain_terms": "range of motion, VAS pain score, MMT grade, gait deviation",
    },
    "ophthalmology": {
        "label": "Eye Care",
        "clinician": "ophthalmologist",
        "encounter_noun": "visit",
        "procedures": [
            "Consultation", "Refraction Test", "Cataract Surgery",
            "LASIK", "Glaucoma Workup", "Fundus Examination",
        ],
        "note_sections": ["Complaint", "Vision & IOP", "Examination", "Plan"],
        "domain_terms": "visual acuity, IOP, refraction, fundus, OD/OS",
    },
    "general": {
        "label": "General Practice",
        "clinician": "physician",
        "encounter_noun": "consultation",
        "procedures": [
            "Consultation", "Follow-up", "Dressing", "Injection",
            "Health Check Package", "Nebulisation",
        ],
        "note_sections": ["Complaint", "Vitals", "Examination", "Prescription & Plan"],
        "domain_terms": "vitals, BP, SpO2, HbA1c, drug name with strength and frequency",
    },
}

ACTIVE_SPECIALTY = os.getenv("SPECIALTY", "dentistry").lower()


def get_pack(specialty: str | None = None) -> dict:
    """Returns the active pack, falling back to dentistry."""
    key = (specialty or ACTIVE_SPECIALTY).lower()
    return SPECIALTY_PACKS.get(key, SPECIALTY_PACKS["dentistry"])


def clinician(specialty: str | None = None) -> str:
    return get_pack(specialty)["clinician"]


def procedure_vocabulary(specialty: str | None = None) -> str:
    """Comma-separated procedure names, injected into extraction prompts so the
    LLM snaps free-text to a stable catalogue instead of inventing labels."""
    return ", ".join(get_pack(specialty)["procedures"])


def domain_terms(specialty: str | None = None) -> str:
    return get_pack(specialty)["domain_terms"]
