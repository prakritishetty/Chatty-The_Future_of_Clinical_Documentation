import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { AlertTriangle, Inbox, MessageSquareText } from 'lucide-react';
import { api } from '../../api';
import { useApi } from '../../hooks';
import type { Draft, Patient } from '../../types';
import { LANGUAGES, relativeDay } from '../../lib/format';
import { AlertChips, Empty, PageHead } from '../../ui/kit';
import { PatientPicker } from '../../ui/PatientPicker';
import { Recorder } from '../../ui/Recorder';
import { DraftReview, Success } from './DraftReview';
import type { Approved } from './DraftReview';

export default function Record() {
  const [params, setParams] = useSearchParams();
  const [patient, setPatient] = useState<Patient | null>(null);
  const [language, setLanguage] = useState(() => localStorage.getItem('chatty.dictation.lang') ?? 'en');
  const [current, setCurrent] = useState<Draft | null>(null);
  const [saved, setSaved] = useState<{ result: Approved; patient: Patient | null } | null>(null);
  const draftList = useApi<Draft[]>('/drafts');
  const drafts = draftList.data ?? [];
  const reload = draftList.reload;
  const patientParam = params.get('patient');

  useEffect(() => {
    if (patientParam && patientParam !== patient?.id) api.get<Patient>(`/patients/${patientParam}`).then(setPatient).catch(() => {});
  }, [patientParam, patient?.id]);

  useEffect(() => {
    localStorage.setItem('chatty.dictation.lang', language);
  }, [language]);

  const choosePatient = (p: Patient | null) => {
    setPatient(p);
    if (p) setParams({ patient: p.id });
    else setParams({});
  };

  const others = drafts.filter((d) => d.id !== current?.id);

  return (
    <div className="page narrow">
      <PageHead eyebrow="Dictate" title="Talk. It writes the note." />

      {saved ? (
        <Success
          result={saved.result}
          patient={saved.patient}
          onNext={() => {
            setSaved(null);
            choosePatient(null);
          }}
        />
      ) : current ? (
        <DraftReview
          key={`${current.id}-${current.transcript.length}`}
          draft={current}
          contextPatient={patient}
          onReplace={setCurrent}
          onDone={(result, p) => {
            setCurrent(null);
            reload();
            if (result) setSaved({ result, patient: p ?? null });
          }}
        />
      ) : (
        <section className="card record-card">
          <div className="record-context">
            <div className="grow">
              <span className="field-label">Patient (optional — say the name and it will find them)</span>
              <PatientPicker value={patient} onChange={choosePatient} />
              {patient && <AlertChips alerts={patient.alerts} />}
            </div>
            <label className="field narrow-field">
              <span className="field-label">Spoken language</span>
              <select className="input" value={language} onChange={(e) => setLanguage(e.target.value)}>
                <option value="auto">Detect</option>
                {Object.entries(LANGUAGES).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <Recorder
            patientId={patient?.id ?? null}
            language={language}
            onDraft={(d) => {
              setCurrent(d);
              reload();
            }}
          />
          <div className="examples">
            <p className="eyebrow">You can also ask or book</p>
            <p>
              <MessageSquareText size={14} /> “What did we do for Anil's 46 last time?”
            </p>
            <p>
              <MessageSquareText size={14} /> “Book Meera for crown cementation next Thursday at 5.”
            </p>
          </div>
        </section>
      )}

      <section className="card">
        <div className="card-head">
          <h2>
            <Inbox size={18} /> Waiting for review
          </h2>
          <span className="badge badge-grey">{others.length}</span>
        </div>
        {others.length ? (
          <div className="stack">
            {others.map((d) => (
              <button key={d.id} className="draft-row" onClick={() => { setSaved(null); setCurrent(d); }}>
                {d.status === 'failed' ? <AlertTriangle size={16} className="danger-text" /> : <span className={`dot dot-${d.intent}`} />}
                <span className="draft-row-text">
                  <strong>{d.heard_name || d.candidates[0]?.name || (d.status === 'failed' ? 'Not transcribed yet' : 'Unknown patient')}</strong>
                  <span className="muted">{d.transcript ? d.transcript.slice(0, 110) : d.error}</span>
                </span>
                <span className="muted small">{relativeDay(d.created_at)}</span>
              </button>
            ))}
          </div>
        ) : (
          <Empty title="All caught up">Every dictation has been reviewed.</Empty>
        )}
      </section>
    </div>
  );
}
