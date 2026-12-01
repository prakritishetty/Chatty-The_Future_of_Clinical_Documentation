import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, CalendarPlus, CheckCircle2, Plus, Printer, RefreshCw, Send, Sparkles, Trash2, UserPlus, X } from 'lucide-react';
import { api, errorText } from '../../api';
import { useAuth } from '../../auth';
import type { Alert, BillingItem, Draft, LabWork, Med, NextAppointment, Note, Patient, Visit } from '../../types';
import { PROCEDURES, PRICE_HINTS, atClinic, clinicToday, day, firstName, procedureLabel, rupees, whatsappLink } from '../../lib/format';
import { AlertChips, Field, Spinner } from '../../ui/kit';
import { PatientPicker } from '../../ui/PatientPicker';
import { printPrescription } from '../../lib/print';
import { useToast } from '../../ui/Toast';

const NOTE_FIELDS: [keyof Note, string][] = [
  ['chief_complaint', 'Complaint'],
  ['findings', 'Findings'],
  ['diagnosis', 'Diagnosis'],
  ['treatment_done', 'Done today'],
  ['plan', 'Plan'],
];

interface Approved {
  visit: Visit;
  patient_id: string;
  created: Record<string, string | string[]>;
}

function TeethInput({ value, onChange }: { value: number[]; onChange: (v: number[]) => void }) {
  const [text, setText] = useState('');
  const add = () => {
    const nums = text.split(/[ ,]+/).map(Number).filter((n) => n >= 11 && n <= 85 && n % 10 >= 1 && n % 10 <= 8);
    onChange([...new Set([...value, ...nums])]);
    setText('');
  };
  return (
    <div className="chips wrap">
      {value.map((t) => (
        <span key={t} className="chip chip-tooth">
          {t}
          <button className="chip-x" onClick={() => onChange(value.filter((x) => x !== t))} aria-label={`Remove ${t}`}>
            ×
          </button>
        </span>
      ))}
      <input
        className="chip-input"
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => e.key === 'Enter' && (e.preventDefault(), add())}
        onBlur={add}
        placeholder="+ tooth"
        inputMode="numeric"
      />
    </div>
  );
}

function ProcedureToggles({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  return (
    <div className="chips wrap">
      {Object.entries(PROCEDURES).map(([code, label]) => (
        <button
          key={code}
          className="chip chip-btn"
          data-on={value.includes(code)}
          onClick={() => onChange(value.includes(code) ? value.filter((c) => c !== code) : [...value, code])}
        >
          {label}
        </button>
      ))}
    </div>
  );
}

function Success({ result, patient, onNext }: { result: Approved; patient: Patient | null; onNext: () => void }) {
  const { settings } = useAuth();
  const summary = result.visit.summary[patient?.language ?? 'en'] ?? result.visit.summary.en ?? '';
  return (
    <div className="card success-card">
      <div className="confetti" aria-hidden>
        {Array.from({ length: 14 }).map((_, i) => (
          <span key={i} style={{ ['--i' as string]: i }} />
        ))}
      </div>
      <CheckCircle2 size={34} className="success-icon" />
      <h2>Saved to {patient?.name ?? 'the patient'}'s file</h2>
      <p className="muted">
        {[
          result.created.appointment_id && 'next visit booked',
          result.created.bill_id && 'bill created',
          result.created.prescription_id && 'prescription ready',
          result.created.lab_case_ids && 'lab case opened',
        ]
          .filter(Boolean)
          .join(' · ') || 'Visit note saved'}
      </p>
      {summary && <blockquote className="summary-quote">{summary}</blockquote>}
      <div className="row-gap center">
        {patient?.phone && summary && (
          <a
            className="btn btn-gold"
            target="_blank"
            rel="noreferrer"
            href={whatsappLink(patient.phone, `Hello ${firstName(patient.name)}, your visit summary from ${settings?.clinic_name ?? 'the clinic'}:\n\n${summary}`)}
          >
            <Send size={16} /> Send summary on WhatsApp
          </a>
        )}
        {!!result.visit.medications.length && patient && (
          <button className="btn btn-ghost" onClick={() => printPrescription(settings, patient, result.visit.visit_date, result.visit.medications)}>
            <Printer size={16} /> Print prescription
          </button>
        )}
        <Link className="btn btn-ghost" to={`/patients/${result.patient_id}`}>
          Open file
        </Link>
        <button className="btn btn-primary" onClick={onNext}>
          Next patient
        </button>
      </div>
    </div>
  );
}

export function DraftReview({
  draft,
  onDone,
  onReplace,
  contextPatient,
}: {
  draft: Draft;
  onDone: (saved?: Approved, patient?: Patient | null) => void;
  onReplace: (d: Draft) => void;
  contextPatient: Patient | null;
}) {
  const notify = useToast();
  const d = draft.data;
  const [patient, setPatient] = useState<Patient | null>(null);
  const [newName, setNewName] = useState<string | null>(null);
  const [newPhone, setNewPhone] = useState('');
  const [transcript, setTranscript] = useState(draft.transcript);
  const [note, setNote] = useState<Note>(d.note ?? { chief_complaint: '', findings: '', diagnosis: '', treatment_done: '', plan: '' });
  const [teeth, setTeeth] = useState<number[]>(d.teeth ?? []);
  const [procs, setProcs] = useState<string[]>(d.procedures ?? []);
  const [planned, setPlanned] = useState<string[]>(d.planned_procedures ?? []);
  const [meds, setMeds] = useState<Med[]>(d.medications ?? []);
  const [alerts, setAlerts] = useState<Alert[]>(d.alerts ?? []);
  const [next, setNext] = useState<NextAppointment | null>(d.next_appointment ?? null);
  const [billing, setBilling] = useState<BillingItem[]>(d.billing ?? []);
  const [lab, setLab] = useState<LabWork[]>(d.lab_work ?? []);
  const [visitDate, setVisitDate] = useState(clinicToday());
  const [busy, setBusy] = useState(false);
  const [asNote, setAsNote] = useState(false);

  useEffect(() => {
    const id = draft.patient_id;
    if (contextPatient && contextPatient.id === id) setPatient(contextPatient);
    else if (id) api.get<Patient>(`/patients/${id}`).then(setPatient).catch(() => {});
  }, [draft.patient_id, contextPatient]);

  const reread = async () => {
    setBusy(true);
    try {
      onReplace(await api.post<Draft>(`/drafts/${draft.id}/retry`, { text: transcript }));
    } catch (e) {
      notify(errorText(e), 'error');
    } finally {
      setBusy(false);
    }
  };

  const approve = async () => {
    if (!patient && !newName) {
      notify('Pick the patient first', 'error');
      return;
    }
    setBusy(true);
    try {
      const result = await api.post<Approved>(`/drafts/${draft.id}/approve`, {
        patient_id: patient?.id ?? null,
        new_patient: !patient && newName ? { name: newName, phone: newPhone || null } : null,
        visit_date: visitDate,
        transcript,
        note,
        teeth,
        procedures: procs,
        planned_procedures: planned,
        medications: meds.filter((m) => m.drug.trim()),
        alerts,
        next_appointment: next?.date ? next : null,
        billing: billing.filter((b) => b.amount > 0),
        lab_work: lab,
      });
      const saved = patient ?? (await api.get<Patient>(`/patients/${result.patient_id}`));
      onDone(result, saved);
    } catch (e) {
      notify(errorText(e), 'error');
    } finally {
      setBusy(false);
    }
  };

  const discard = async () => {
    await api.del(`/drafts/${draft.id}`).catch(() => {});
    onDone();
  };

  const patientSection = (
    <div className="draft-section">
      <h4>Patient</h4>
      {patient ? (
        <div className="picked">
          <strong>{patient.name}</strong>
          <AlertChips alerts={patient.alerts} />
          <button className="btn btn-ghost btn-sm" onClick={() => setPatient(null)}>
            Change
          </button>
        </div>
      ) : newName !== null ? (
        <div className="inline-form">
          <UserPlus size={16} />
          <input className="input" value={newName} onChange={(e) => setNewName(e.target.value)} placeholder="Full name" />
          <input className="input" value={newPhone} onChange={(e) => setNewPhone(e.target.value)} placeholder="Mobile (optional)" inputMode="tel" />
          <button className="icon-btn" onClick={() => setNewName(null)} aria-label="Cancel new patient">
            <X size={16} />
          </button>
        </div>
      ) : (
        <>
          {draft.heard_name && (
            <p className="muted small">
              Heard “{draft.heard_name}”{draft.candidates.length ? ' — is it one of these?' : ' — no match on file.'}
            </p>
          )}
          <div className="chips wrap">
            {draft.candidates.map((c) => (
              <button key={c.id} className="chip chip-btn" onClick={() => api.get<Patient>(`/patients/${c.id}`).then(setPatient)}>
                {c.name} {c.phone && <span className="muted">· {c.phone.slice(-4)}</span>} <span className="score">{Math.round(c.score * 100)}%</span>
              </button>
            ))}
            {draft.heard_name && (
              <button className="chip chip-btn" onClick={() => setNewName(draft.heard_name ?? '')}>
                <UserPlus size={12} /> New: {draft.heard_name}
              </button>
            )}
          </div>
          <PatientPicker value={null} onChange={setPatient} allowNew onNew={(name) => setNewName(name)} />
        </>
      )}
    </div>
  );

  const book = async () => {
    if (!next?.date || (!patient && !newName)) return;
    setBusy(true);
    try {
      const who = patient ?? (await api.post<Patient>('/patients', { name: newName, phone: newPhone || null }));
      const time = next.time || '10:00';
      await api.post('/appointments', { patient_id: who.id, starts_at: atClinic(next.date, time), reason: next.reason || 'Review' });
      await api.del(`/drafts/${draft.id}`).catch(() => {});
      notify(`Booked ${who.name} for ${day(next.date, { weekday: 'short', day: 'numeric', month: 'short' })} at ${time}`, 'success');
      onDone();
    } catch (e) {
      notify(errorText(e), 'error');
    } finally {
      setBusy(false);
    }
  };

  if (draft.intent === 'question') {
    return (
      <div className="card draft">
        <div className="draft-head">
          <span className="badge badge-gold">Question</span>
          <p className="draft-q">“{draft.transcript}”</p>
        </div>
        <p className="answer">{draft.answer}</p>
        {!!d.sources?.length && (
          <div className="sources">
            {d.sources.map((s) => (
              <Link key={s.visit_id} to={`/patients/${s.patient_id}`} className="source">
                <strong>{s.patient_name}</strong> · {day(s.date)}
                <span>{s.text.slice(0, 160)}</span>
              </Link>
            ))}
          </div>
        )}
        <div className="row-gap">
          <button className="btn btn-primary" onClick={discard}>
            Done
          </button>
        </div>
      </div>
    );
  }

  if (draft.status === 'failed') {
    return (
      <div className="card draft">
        <div className="draft-head">
          <span className="badge badge-red">
            <AlertTriangle size={12} /> Not transcribed
          </span>
          <p className="muted">{draft.error}</p>
        </div>
        {draft.audio_url && <audio controls src={draft.audio_url} className="full" />}
        <Field label="Type what was said (listen above)">
          <textarea className="textarea" value={transcript} onChange={(e) => setTranscript(e.target.value)} />
        </Field>
        <div className="row-gap">
          <button className="btn btn-primary" disabled={busy || !transcript.trim()} onClick={reread}>
            <Sparkles size={15} /> Structure it
          </button>
          <button className="btn btn-ghost" onClick={discard}>
            <Trash2 size={15} /> Discard
          </button>
        </div>
      </div>
    );
  }

  const quoted = billing.filter((b) => b.status === 'quoted').reduce((s, b) => s + b.amount, 0);
  const collected = billing.filter((b) => b.status === 'collected').reduce((s, b) => s + b.amount, 0);

  if (draft.intent === 'appointment' && !asNote) {
    const slot = next ?? { date: '', time: '10:00', reason: 'Review' };
    return (
      <div className="card draft">
        <div className="draft-head">
          <span className="badge badge-blue">
            <CalendarPlus size={12} /> Booking
          </span>
          <p className="draft-q">“{draft.transcript}”</p>
        </div>
        {patientSection}
        <div className="draft-section">
          <h4>When</h4>
          <div className="inline-form">
            <input className="input" type="date" value={slot.date} onChange={(e) => setNext({ ...slot, date: e.target.value })} />
            <input className="input" type="time" value={slot.time ?? '10:00'} onChange={(e) => setNext({ ...slot, time: e.target.value })} />
            <input className="input" value={slot.reason} placeholder="Reason" onChange={(e) => setNext({ ...slot, reason: e.target.value })} />
          </div>
        </div>
        <div className="draft-actions">
          <button className="btn btn-ghost" onClick={discard}>
            <Trash2 size={15} /> Discard
          </button>
          <button className="btn btn-ghost" onClick={() => setAsNote(true)}>
            It is a visit note
          </button>
          <button className="btn btn-primary btn-lg" disabled={busy || !slot.date || (!patient && !newName)} onClick={book}>
            {busy ? <Spinner /> : <CalendarPlus size={18} />} Book it
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="card draft">
      <div className="draft-head">
        <span className={`badge ${d.engine === 'ai+rules' ? 'badge-blue' : 'badge-grey'}`}>
          <Sparkles size={12} /> {d.engine === 'ai+rules' ? 'AI + dental rules' : 'Dental rules (no AI key)'}
        </span>
        <span className="muted small">Check it, fix anything, then save. Nothing is saved until you do.</span>
      </div>

      {patientSection}

      <div className="draft-section">
        <div className="row-between">
          <h4>What you said</h4>
          <button className="btn btn-ghost btn-sm" disabled={busy || transcript === draft.transcript} onClick={reread} title="Re-structure after fixing words">
            <RefreshCw size={13} /> Re-read my corrections
          </button>
        </div>
        <textarea className="textarea transcript" value={transcript} onChange={(e) => setTranscript(e.target.value)} />
        {draft.audio_url && <audio controls preload="none" src={draft.audio_url} className="full" />}
      </div>

      <div className="draft-grid">
        <div className="draft-section">
          <h4>Clinical note</h4>
          {NOTE_FIELDS.map(([k, label]) => (
            <Field key={k} label={label}>
              <textarea className="textarea small" value={String(note[k] ?? '')} onChange={(e) => setNote({ ...note, [k]: e.target.value })} />
            </Field>
          ))}
          <Field label="Visit date">
            <input className="input" type="date" value={visitDate} onChange={(e) => setVisitDate(e.target.value)} />
          </Field>
        </div>

        <div className="draft-section">
          <h4>Teeth</h4>
          <TeethInput value={teeth} onChange={setTeeth} />
          <h4>Done today</h4>
          <ProcedureToggles value={procs} onChange={setProcs} />
          <h4>Planned</h4>
          <ProcedureToggles value={planned} onChange={setPlanned} />
          <h4>
            Medical alerts <span className="muted small">(saved to the patient's file)</span>
          </h4>
          {alerts.length ? (
            <div className="chips wrap">
              {alerts.map((a) => (
                <span key={a.label} className={`chip chip-${a.severity}`}>
                  {a.label}
                  <button className="chip-x" onClick={() => setAlerts(alerts.filter((x) => x.label !== a.label))}>
                    ×
                  </button>
                </span>
              ))}
            </div>
          ) : (
            <p className="muted small">None heard.</p>
          )}
        </div>
      </div>

      <div className="draft-section">
        <div className="row-between">
          <h4>Medicines</h4>
          <button className="btn btn-ghost btn-sm" onClick={() => setMeds([...meds, { drug: '', dose: '', frequency: '', days: null, notes: '' }])}>
            <Plus size={13} /> Add
          </button>
        </div>
        {meds.map((m, i) => (
          <div key={i} className="med-row">
            <input className="input" value={m.drug} placeholder="Medicine" onChange={(e) => setMeds(meds.map((x, j) => (j === i ? { ...x, drug: e.target.value } : x)))} />
            <input className="input" value={m.dose} placeholder="Dose" onChange={(e) => setMeds(meds.map((x, j) => (j === i ? { ...x, dose: e.target.value } : x)))} />
            <input className="input" value={m.frequency} placeholder="How often" onChange={(e) => setMeds(meds.map((x, j) => (j === i ? { ...x, frequency: e.target.value } : x)))} />
            <input
              className="input"
              value={m.days ?? ''}
              placeholder="Days"
              inputMode="numeric"
              onChange={(e) => setMeds(meds.map((x, j) => (j === i ? { ...x, days: e.target.value ? Number(e.target.value.replace(/\D/g, '')) : null } : x)))}
            />
            <button className="icon-btn danger" onClick={() => setMeds(meds.filter((_, j) => j !== i))} aria-label="Remove">
              <Trash2 size={14} />
            </button>
          </div>
        ))}
      </div>

      <div className="draft-grid">
        <div className="draft-section">
          <h4>Next visit</h4>
          {next ? (
            <div className="inline-form">
              <input className="input" type="date" value={next.date} onChange={(e) => setNext({ ...next, date: e.target.value })} />
              <input className="input" type="time" value={next.time ?? '10:00'} onChange={(e) => setNext({ ...next, time: e.target.value })} />
              <input className="input" value={next.reason} onChange={(e) => setNext({ ...next, reason: e.target.value })} />
              <button className="icon-btn" onClick={() => setNext(null)} aria-label="No next visit">
                <X size={16} />
              </button>
            </div>
          ) : (
            <button className="btn btn-ghost btn-sm" onClick={() => setNext({ date: '', time: '10:00', reason: 'Review' })}>
              <Plus size={13} /> Book next visit
            </button>
          )}
        </div>
        <div className="draft-section">
          <div className="row-between">
            <h4>Fees</h4>
            <button className="btn btn-ghost btn-sm" onClick={() => setBilling([...billing, { label: procedureLabel(procs[0] ?? 'consult'), amount: PRICE_HINTS[procs[0] ?? 'consult'] ?? 0, status: 'quoted' }])}>
              <Plus size={13} /> Add
            </button>
          </div>
          {billing.map((b, i) => (
            <div key={i} className="fee-row">
              <input className="input" value={b.label} onChange={(e) => setBilling(billing.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))} />
              <input
                className="input"
                inputMode="numeric"
                value={b.amount}
                onChange={(e) => setBilling(billing.map((x, j) => (j === i ? { ...x, amount: Number(e.target.value.replace(/\D/g, '')) } : x)))}
              />
              <span className="segmented small">
                <button data-active={b.status === 'quoted'} onClick={() => setBilling(billing.map((x, j) => (j === i ? { ...x, status: 'quoted' } : x)))}>
                  Charge
                </button>
                <button data-active={b.status === 'collected'} onClick={() => setBilling(billing.map((x, j) => (j === i ? { ...x, status: 'collected' } : x)))}>
                  Paid
                </button>
              </span>
              <button className="icon-btn danger" onClick={() => setBilling(billing.filter((_, j) => j !== i))} aria-label="Remove">
                <Trash2 size={14} />
              </button>
            </div>
          ))}
          {!!billing.length && (
            <p className="muted small">
              Charge {rupees(quoted || collected)} · paid {rupees(collected)} · due {rupees(Math.max(0, (quoted || collected) - collected))}
            </p>
          )}
          {!!lab.length && (
            <>
              <h4>Lab work</h4>
              {lab.map((l, i) => (
                <div key={i} className="fee-row">
                  <input className="input" value={l.work} onChange={(e) => setLab(lab.map((x, j) => (j === i ? { ...x, work: e.target.value } : x)))} />
                  <input className="input" value={l.shade} placeholder="Shade" onChange={(e) => setLab(lab.map((x, j) => (j === i ? { ...x, shade: e.target.value } : x)))} />
                  <input className="input" value={l.lab_name} placeholder="Lab" onChange={(e) => setLab(lab.map((x, j) => (j === i ? { ...x, lab_name: e.target.value } : x)))} />
                  <button className="icon-btn danger" onClick={() => setLab(lab.filter((_, j) => j !== i))}>
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </>
          )}
        </div>
      </div>

      <div className="draft-actions">
        <button className="btn btn-ghost" onClick={discard}>
          <Trash2 size={15} /> Discard
        </button>
        <button className="btn btn-primary btn-lg" disabled={busy || (!patient && !newName)} onClick={approve}>
          {busy ? <Spinner /> : <CheckCircle2 size={18} />} Save to file
        </button>
      </div>
    </div>
  );
}

export type { Approved };
export { Success };
