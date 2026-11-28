import type { Med, Patient, Settings } from '../types';
import { day } from './format';

const esc = (s: unknown) =>
  String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]!);

export function printPrescription(
  settings: Settings | null,
  patient: Pick<Patient, 'name' | 'age' | 'sex'>,
  date: string,
  meds: Med[],
  advice?: string | null,
) {
  const w = window.open('', '_blank', 'width=820,height=900');
  if (!w) return;
  const rows = meds
    .map(
      (m, i) =>
        `<tr><td>${i + 1}</td><td><b>${esc(m.drug)}</b> ${esc(m.dose)}</td><td>${esc(m.frequency)}</td><td>${m.days ? `${Number(m.days)} days` : ''}</td><td>${esc(m.notes)}</td></tr>`,
    )
    .join('');
  w.document.write(`<!doctype html><html><head><title>Prescription</title><style>
    body{font-family:Inter,system-ui,sans-serif;color:#0a1a2f;margin:40px}
    header{border-bottom:3px solid #0f2e52;padding-bottom:12px;margin-bottom:20px;display:flex;justify-content:space-between}
    h1{font-family:Georgia,serif;margin:0;font-size:24px}.muted{color:#4a6485;font-size:13px}
    table{width:100%;border-collapse:collapse;margin-top:16px}td,th{border-bottom:1px solid #e3ebf4;padding:10px;text-align:left;font-size:14px}
    .rx{font-family:Georgia,serif;font-size:34px;color:#c6a15b}.sign{margin-top:80px;text-align:right}
  </style></head><body>
  <header><div><h1>${esc(settings?.clinic_name)}</h1><div class="muted">${esc(settings?.clinic_address)} ${esc(settings?.clinic_phone)}</div></div>
  <div class="muted">${esc(day(date))}</div></header>
  <div><b>${esc(patient.name)}</b> <span class="muted">${patient.age ? `${Number(patient.age)} years` : ''} ${esc(patient.sex)}</span></div>
  <div class="rx">&#8478;</div>
  <table><thead><tr><th>#</th><th>Medicine</th><th>When</th><th>For</th><th>Notes</th></tr></thead><tbody>${rows}</tbody></table>
  ${advice ? `<p><b>Advice:</b> ${esc(advice)}</p>` : ''}
  <div class="sign">${esc(settings?.doctor_name)}</div>
  <script>window.onload=()=>window.print()</script></body></html>`);
  w.document.close();
}
