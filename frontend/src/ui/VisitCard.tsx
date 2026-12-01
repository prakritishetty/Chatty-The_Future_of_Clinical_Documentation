import { useState } from 'react';
import { BookOpen, FileText, Languages, Mic, PenLine, Printer, RefreshCw, ScanText, Send, Trash2, Volume2 } from 'lucide-react';
import { api, errorText } from '../api';
import type { Patient, Settings, Visit } from '../types';
import { LANGUAGES, day, firstName, procedureLabel, speak, whatsappLink } from '../lib/format';
import { printPrescription } from '../lib/print';
import { useToast } from './Toast';

const SECTIONS: [keyof NonNullable<Visit['note']>, string][] = [
  ['chief_complaint', 'Complaint'],
  ['findings', 'Findings'],
  ['diagnosis', 'Diagnosis'],
  ['treatment_done', 'Done today'],
  ['plan', 'Plan'],
];

export function VisitCard({
  visit,
  patient,
  settings,
  canEdit,
  onChange,
}: {
  visit: Visit;
  patient: Patient;
  settings: Settings | null;
  canEdit: boolean;
  onChange: () => void;
}) {
  const notify = useToast();
  const langs = Object.keys(visit.summary ?? {});
  const [lang, setLang] = useState(langs.includes(patient.language) ? patient.language : langs[0] ?? 'en');
  const [busy, setBusy] = useState(false);
  const summary = visit.summary?.[lang] ?? '';
  const isDiary = visit.source === 'diary';
  const SourceIcon = visit.source === 'voice' ? Mic : isDiary ? BookOpen : visit.source === 'handwritten' ? ScanText : PenLine;

  const regenerate = async () => {
    setBusy(true);
    try {
      await api.post(`/visits/${visit.id}/summary`);
      onChange();
    } catch (e) {
      notify(errorText(e), 'error');
    } finally {
      setBusy(false);
    }
  };
  const remove = async () => {
    if (!window.confirm('Delete this visit note? This cannot be undone.')) return;
    await api.del(`/visits/${visit.id}`).catch((e) => notify(errorText(e), 'error'));
    onChange();
  };
  const share = whatsappLink(
    patient.phone,
    `Hello ${firstName(patient.name)}, your visit summary from ${settings?.clinic_name ?? 'the clinic'} (${day(visit.visit_date)}):\n\n${summary}`,
  );

  return (
    <article className="visit">
      <div className="visit-head">
        <span className="visit-date">{day(visit.visit_date, { day: 'numeric', month: 'short', year: 'numeric' })}</span>
        <span className="visit-source" title={`From ${visit.source}`}>
          <SourceIcon size={13} /> {visit.source}
        </span>
        <span className="chips">
          {visit.procedures.map((p) => (
            <span key={p} className="chip chip-proc">
              {procedureLabel(p)}
            </span>
          ))}
          {visit.teeth.map((t) => (
            <span key={t} className="chip chip-tooth">
              {t}
            </span>
          ))}
        </span>
      </div>
      {isDiary && visit.note?.diary && (
        <blockquote className="diary-text">
          <span className="eyebrow">From the diary, as written</span>
          <p>{visit.note.diary}</p>
          {!!(visit.note.charged || visit.note.paid) && (
            <p className="muted small">
              {visit.note.charged ? `Charged ₹${visit.note.charged.toLocaleString('en-IN')}` : ''}
              {visit.note.charged && visit.note.paid ? ' · ' : ''}
              {visit.note.paid ? `Paid ₹${visit.note.paid.toLocaleString('en-IN')}` : ''}
            </p>
          )}
        </blockquote>
      )}
      {visit.note && !isDiary && (
        <dl className="note">
          {SECTIONS.filter(([k]) => visit.note?.[k]).map(([k, label]) => (
            <div key={k}>
              <dt>{label}</dt>
              <dd>{String(visit.note?.[k] ?? '')}</dd>
            </div>
          ))}
          {!!visit.note.planned?.length && (
            <div>
              <dt>Planned</dt>
              <dd>{visit.note.planned.map(procedureLabel).join(', ')}</dd>
            </div>
          )}
        </dl>
      )}
      {!!visit.medications.length && (
        <div className="meds">
          {visit.medications.map((m, i) => (
            <span key={i} className="med">
              <strong>{m.drug}</strong> {m.dose} {m.frequency && `· ${m.frequency}`} {m.days ? `· ${m.days}d` : ''}
            </span>
          ))}
        </div>
      )}
      {summary && (
        <div className="summary">
          <div className="summary-head">
            <span className="eyebrow">What the patient sees</span>
            {langs.length > 1 && (
              <span className="segmented small">
                {langs.map((l) => (
                  <button key={l} data-active={l === lang} onClick={() => setLang(l)}>
                    {LANGUAGES[l]?.label.split(' ')[0] ?? l}
                  </button>
                ))}
              </span>
            )}
          </div>
          <p>{summary}</p>
        </div>
      )}
      <div className="visit-actions">
        {summary && (
          <a className="btn btn-ghost btn-sm" href={share} target="_blank" rel="noreferrer">
            <Send size={14} /> WhatsApp
          </a>
        )}
        {summary && (
          <button className="btn btn-ghost btn-sm" onClick={() => speak(summary, LANGUAGES[lang]?.speech)}>
            <Volume2 size={14} /> Listen
          </button>
        )}
        {!!visit.medications.length && (
          <button className="btn btn-ghost btn-sm" onClick={() => printPrescription(settings, patient, visit.visit_date, visit.medications)}>
            <Printer size={14} /> Prescription
          </button>
        )}
        {visit.document_id && (
          <a className="btn btn-ghost btn-sm" href={`/api/documents/${visit.document_id}/file`} target="_blank" rel="noreferrer">
            <FileText size={14} /> {isDiary ? 'Diary page' : 'Original page'}
          </a>
        )}
        {visit.audio_document_id && <audio className="visit-audio" controls preload="none" src={`/api/documents/${visit.audio_document_id}/file`} />}
        {canEdit && (
          <>
            {!isDiary && (
              <button className="btn btn-ghost btn-sm" disabled={busy} onClick={regenerate} title="Rewrite the patient summary">
                {busy ? <RefreshCw size={14} className="spin" /> : <Languages size={14} />} Rewrite summary
              </button>
            )}
            <button className="icon-btn danger" onClick={remove} title="Delete visit">
              <Trash2 size={15} />
            </button>
          </>
        )}
      </div>
    </article>
  );
}
