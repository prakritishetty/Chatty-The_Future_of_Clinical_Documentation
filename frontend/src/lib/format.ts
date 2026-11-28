export const PROCEDURES: Record<string, string> = {
  consult: 'Consultation',
  scaling: 'Scaling & Polishing',
  filling: 'Filling',
  rct: 'Root Canal Treatment',
  pulpectomy: 'Pulpectomy',
  crown: 'Crown',
  bridge: 'Bridge',
  extraction: 'Extraction',
  implant: 'Implant',
  braces: 'Braces',
  aligners: 'Clear Aligners',
  denture: 'Denture',
  whitening: 'Whitening',
  flap: 'Flap Surgery',
  xray: 'X-ray',
};

export const PRICE_HINTS: Record<string, number> = {
  consult: 300,
  scaling: 1500,
  filling: 1200,
  rct: 6000,
  pulpectomy: 2500,
  crown: 8000,
  bridge: 18000,
  extraction: 1500,
  implant: 35000,
  braces: 45000,
  aligners: 150000,
  denture: 15000,
  whitening: 12000,
  flap: 8000,
  xray: 300,
};

export const LANGUAGES: Record<string, { label: string; speech: string }> = {
  en: { label: 'English', speech: 'en-IN' },
  hi: { label: 'हिन्दी Hindi', speech: 'hi-IN' },
  kn: { label: 'ಕನ್ನಡ Kannada', speech: 'kn-IN' },
  ta: { label: 'தமிழ் Tamil', speech: 'ta-IN' },
  te: { label: 'తెలుగు Telugu', speech: 'te-IN' },
  mr: { label: 'मराठी Marathi', speech: 'mr-IN' },
  ml: { label: 'മലയാളം Malayalam', speech: 'ml-IN' },
  bn: { label: 'বাংলা Bengali', speech: 'bn-IN' },
  gu: { label: 'ગુજરાતી Gujarati', speech: 'gu-IN' },
};

export const RADIOGRAPH_TYPES = ['IOPA', 'Bitewing', 'OPG', 'Lateral Ceph', 'CBCT', 'Occlusal', 'Other'];

export const procedureLabel = (code: string) => PROCEDURES[code] ?? code;

export const rupees = (n: number | null | undefined) =>
  `₹${Math.round(n ?? 0).toLocaleString('en-IN')}`;

// Times are always shown in clinic time, whatever timezone the viewing phone or laptop is set to.
export const CLINIC_TZ = 'Asia/Kolkata';
const CLINIC_OFFSET = '+05:30';
const ymd = new Intl.DateTimeFormat('en-CA', { timeZone: CLINIC_TZ, year: 'numeric', month: '2-digit', day: '2-digit' });

export function clinicDay(iso: string) {
  return iso.length === 10 ? iso : ymd.format(new Date(iso));
}

export function clinicToday() {
  return ymd.format(new Date());
}

export function atClinic(date: string, time: string) {
  return `${date}T${time.length === 5 ? `${time}:00` : time}${CLINIC_OFFSET}`;
}

export function day(iso: string | null | undefined, opts: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short', year: 'numeric' }) {
  if (!iso) return '';
  if (iso.length === 10) return new Date(`${iso}T00:00:00`).toLocaleDateString('en-IN', opts);
  return new Date(iso).toLocaleDateString('en-IN', { timeZone: CLINIC_TZ, ...opts });
}

export function clock(iso: string) {
  return new Date(iso).toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit', timeZone: CLINIC_TZ });
}

export function relativeDay(iso: string | null | undefined) {
  if (!iso) return 'never';
  const [y, m, d] = clinicDay(iso).split('-').map(Number);
  const [ty, tm, td] = clinicToday().split('-').map(Number);
  const diff = Math.round((Date.UTC(y, m - 1, d) - Date.UTC(ty, tm - 1, td)) / 86400000);
  if (diff === 0) return 'today';
  if (diff === -1) return 'yesterday';
  if (diff === 1) return 'tomorrow';
  if (diff < 0 && diff > -60) return `${-diff} days ago`;
  if (diff > 0 && diff < 60) return `in ${diff} days`;
  return day(iso);
}

export function isoDate(d: Date) {
  const off = d.getTimezoneOffset();
  return new Date(d.getTime() - off * 60000).toISOString().slice(0, 10);
}

export function greeting(now = new Date()) {
  const h = Number(new Intl.DateTimeFormat('en-GB', { hour: '2-digit', hourCycle: 'h23', timeZone: CLINIC_TZ }).format(now));
  if (h < 5) return 'Working late';
  if (h < 12) return 'Good morning';
  if (h < 17) return 'Good afternoon';
  return 'Good evening';
}

export function initials(name: string) {
  return name
    .replace(/\b(dr|mr|mrs|ms|smt|shri)\.?\s+/gi, '')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase())
    .join('');
}

export function firstName(name: string) {
  return name.replace(/\b(dr|mr|mrs|ms|smt|shri)\.?\s+/gi, '').split(/\s+/)[0] ?? name;
}

export function toothName(fdi: number) {
  const q = Math.floor(fdi / 10);
  const n = fdi % 10;
  const primary = q >= 5;
  const side = { 1: 'upper right', 2: 'upper left', 3: 'lower left', 4: 'lower right', 5: 'upper right', 6: 'upper left', 7: 'lower left', 8: 'lower right' }[q] ?? '';
  const names = primary
    ? ['', 'central incisor', 'lateral incisor', 'canine', 'first molar', 'second molar']
    : ['', 'central incisor', 'lateral incisor', 'canine', 'first premolar', 'second premolar', 'first molar', 'second molar', 'wisdom tooth'];
  return `${side} ${names[n] ?? ''}${primary ? ' (milk tooth)' : ''}`.trim();
}

export function whatsappLink(phone: string | null | undefined, text: string) {
  const digits = (phone ?? '').replace(/\D/g, '');
  const to = digits.length === 10 ? `91${digits}` : digits;
  return `https://wa.me/${to}?text=${encodeURIComponent(text)}`;
}

export function speak(text: string, lang = 'en-IN') {
  if (!('speechSynthesis' in window)) return false;
  window.speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  u.lang = lang;
  const voice = window.speechSynthesis.getVoices().find((v) => v.lang === lang) ?? window.speechSynthesis.getVoices().find((v) => v.lang.startsWith(lang.slice(0, 2)));
  if (voice) u.voice = voice;
  u.rate = 0.95;
  window.speechSynthesis.speak(u);
  return true;
}

export function fileSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
