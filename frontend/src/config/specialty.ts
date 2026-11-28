/**
 * Specialty packs make the clinical engine vertical-agnostic.
 *
 * The voice pipeline, edge cache, sync and analytics are identical for every
 * healthcare vertical. Only the vocabulary, the procedure catalogue and a few
 * labels change. Swap `VITE_SPECIALTY` to retarget the whole product.
 */

export type SpecialtyId =
  | 'dentistry'
  | 'dermatology'
  | 'physiotherapy'
  | 'ophthalmology'
  | 'general';

export interface ProcedureDef {
  /** Stable key used by analytics and the financial extractor. */
  code: string;
  label: string;
  /** Typical private-practice price in INR, used for quote suggestions. */
  typicalPrice?: number;
}

export interface SpecialtyPack {
  id: SpecialtyId;
  /** Shown under the clinic name in the header. */
  label: string;
  glyph: string;
  /** What one clinical encounter is called in this vertical. */
  encounterNoun: string;
  encounterNounPlural: string;
  /** The anatomical map this vertical charts against. */
  chartLabel: string;
  procedures: ProcedureDef[];
  /** Example utterances surfaced as hints in the command dock. */
  sampleCommands: string[];
}

export const SPECIALTY_PACKS: Record<SpecialtyId, SpecialtyPack> = {
  dentistry: {
    id: 'dentistry',
    label: 'Dental Practice',
    glyph: '🦷',
    encounterNoun: 'Visit',
    encounterNounPlural: 'Visits',
    chartLabel: 'Tooth Chart',
    procedures: [
      { code: 'consult', label: 'Consultation', typicalPrice: 300 },
      { code: 'scaling', label: 'Scaling & Polishing', typicalPrice: 1500 },
      { code: 'filling', label: 'Composite Filling', typicalPrice: 1200 },
      { code: 'rct', label: 'Root Canal Treatment', typicalPrice: 6000 },
      { code: 'crown', label: 'Crown', typicalPrice: 8000 },
      { code: 'extraction', label: 'Extraction', typicalPrice: 1500 },
      { code: 'implant', label: 'Implant', typicalPrice: 35000 },
      { code: 'aligners', label: 'Clear Aligners', typicalPrice: 150000 },
      { code: 'braces', label: 'Fixed Orthodontics', typicalPrice: 45000 },
      { code: 'whitening', label: 'Whitening', typicalPrice: 12000 },
    ],
    sampleCommands: [
      'Rohan came in with pain in the lower right molar, started RCT, quoted 6000',
      'Book Meera for a crown fitting next Thursday',
      'What did I do for Anil last time?',
    ],
  },

  dermatology: {
    id: 'dermatology',
    label: 'Skin & Aesthetics',
    glyph: '✨',
    encounterNoun: 'Session',
    encounterNounPlural: 'Sessions',
    chartLabel: 'Body Map',
    procedures: [
      { code: 'consult', label: 'Consultation', typicalPrice: 800 },
      { code: 'acne', label: 'Acne Management', typicalPrice: 2500 },
      { code: 'peel', label: 'Chemical Peel', typicalPrice: 4000 },
      { code: 'laser_hair', label: 'Laser Hair Reduction', typicalPrice: 6000 },
      { code: 'prp', label: 'PRP (Hair)', typicalPrice: 7000 },
      { code: 'botox', label: 'Botulinum Toxin', typicalPrice: 20000 },
      { code: 'filler', label: 'Dermal Filler', typicalPrice: 30000 },
    ],
    sampleCommands: [
      'Priya, session three of laser hair reduction, collected 6000',
      'Book Kavya for a peel in three weeks',
      'How many PRP sessions has Sameer completed?',
    ],
  },

  physiotherapy: {
    id: 'physiotherapy',
    label: 'Physiotherapy & Rehab',
    glyph: '🦵',
    encounterNoun: 'Session',
    encounterNounPlural: 'Sessions',
    chartLabel: 'Movement Chart',
    procedures: [
      { code: 'assessment', label: 'Initial Assessment', typicalPrice: 800 },
      { code: 'manual', label: 'Manual Therapy', typicalPrice: 700 },
      { code: 'dry_needling', label: 'Dry Needling', typicalPrice: 1200 },
      { code: 'post_op', label: 'Post-Operative Rehab', typicalPrice: 1000 },
      { code: 'sports', label: 'Sports Rehab', typicalPrice: 1200 },
      { code: 'home_visit', label: 'Home Visit', typicalPrice: 1500 },
    ],
    sampleCommands: [
      'Arjun, session five, ROM improved to 110 degrees, collected 700',
      'Remind me to review Fatima’s knee protocol on Monday',
      'What was Arjun’s pain score last week?',
    ],
  },

  ophthalmology: {
    id: 'ophthalmology',
    label: 'Eye Care',
    glyph: '👁️',
    encounterNoun: 'Visit',
    encounterNounPlural: 'Visits',
    chartLabel: 'Refraction Chart',
    procedures: [
      { code: 'consult', label: 'Consultation', typicalPrice: 500 },
      { code: 'refraction', label: 'Refraction Test', typicalPrice: 300 },
      { code: 'cataract', label: 'Cataract Surgery', typicalPrice: 40000 },
      { code: 'lasik', label: 'LASIK', typicalPrice: 60000 },
      { code: 'glaucoma', label: 'Glaucoma Workup', typicalPrice: 2500 },
    ],
    sampleCommands: [
      'Suresh, IOP 18 both eyes, continue timolol, review in one month',
      'Book Latha for cataract counselling next Tuesday',
      'What was Suresh’s last IOP reading?',
    ],
  },

  general: {
    id: 'general',
    label: 'General Practice',
    glyph: '🩺',
    encounterNoun: 'Consultation',
    encounterNounPlural: 'Consultations',
    chartLabel: 'Vitals Chart',
    procedures: [
      { code: 'consult', label: 'Consultation', typicalPrice: 400 },
      { code: 'follow_up', label: 'Follow-up', typicalPrice: 200 },
      { code: 'dressing', label: 'Dressing', typicalPrice: 300 },
      { code: 'injection', label: 'Injection', typicalPrice: 250 },
      { code: 'health_check', label: 'Health Check Package', typicalPrice: 2500 },
    ],
    sampleCommands: [
      'Ramesh, BP 140 over 90, started amlodipine 5mg, review in two weeks',
      'Remind me to call the lab about Ramesh’s reports tomorrow',
      'What medication is Ramesh currently on?',
    ],
  },
};

const configured = import.meta.env.VITE_SPECIALTY as SpecialtyId | undefined;

export const specialty: SpecialtyPack =
  (configured && SPECIALTY_PACKS[configured]) || SPECIALTY_PACKS.dentistry;

export const clinic = {
  name: import.meta.env.VITE_CLINIC_NAME || "Dr. Sandhya's Total Dental Care",
  apiBase: import.meta.env.VITE_API_BASE || 'http://localhost:8888',
};
