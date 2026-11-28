import { Suspense, lazy, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  Box,
  CalendarPlus,
  ClipboardList,
  Eye,
  EyeOff,
  FileText,
  FlaskConical,
  ImagePlus,
  MessageCircle,
  Mic,
  Pencil,
  Phone,
  Plus,
  Send,
  Smartphone,
  Trash2,
  Wallet,
} from 'lucide-react';
import { api, errorText, formData } from '../../api';
import { useAuth } from '../../auth';
import { useApi } from '../../hooks';
import type { Alert, Bill, Doc, LabCase, Med, Patient, Task, ToothInfo, Visit } from '../../types';
import {
  LANGUAGES,
  RADIOGRAPH_TYPES,
  atClinic,
  clock,
  day,
  fileSize,
  firstName,
  relativeDay,
  rupees,
  toothName,
  whatsappLink,
} from '../../lib/format';
import { DropZone } from '../../ui/DropZone';
import { ImageViewer } from '../../ui/ImageViewer';
import { AlertChips, Avatar, Empty, Field, Modal, Skeleton, Spinner, Status, Tabs } from '../../ui/kit';
import { ToothChart } from '../../ui/ToothChart';
import { UpiCard } from '../../ui/UpiCard';
import { VisitCard } from '../../ui/VisitCard';
import { printPrescription } from '../../lib/print';
import { useToast } from '../../ui/Toast';

const ModelViewer = lazy(() => import('../../ui/ModelViewer'));

interface Related {
  tasks: Task[];
  bills: Bill[];
  lab_cases: LabCase[];
  appointments: { id: string; starts_at: string; duration_min: number; reason: string; status: string }[];
  prescriptions: { id: string; visit_id: string | null; items: Med[]; advice: string | null; created_at: string }[];
  scans: { id: string; status: string; arch: string | null; kind: string; model_document_id: string | null; created_at: string; error: string | null }[];
  shades: { id: string; tooth: number | null; lab: { L: number; a: number; b: number }; matches: { shade: string; de00: number }[]; created_at: string }[];
}

type TabId = 'notes' | 'teeth' | 'images' | 'money' | 'care' | 'scans';

function UploadModal({ patient, open, onClose, onDone, defaultKind = 'radiograph' }: { patient: Patient; open: boolean; onClose: () => void; onDone: () => void; defaultKind?: string }) {
  const notify = useToast();
  const [files, setFiles] = useState<File[]>([]);
  const [kind, setKind] = useState(defaultKind);
  const [subtype, setSubtype] = useState('IOPA');
  const [teeth, setTeeth] = useState('');
  const [takenOn, setTakenOn] = useState('');
  const [visible, setVisible] = useState(true);
  const [busy, setBusy] = useState(false);

  const save = async () => {
    setBusy(true);
    try {
      for (const f of files) {
        await api.post(
          '/documents',
          formData({
            file: f,
            patient_id: patient.id,
            kind,
            subtype: kind === 'radiograph' ? subtype : null,
            teeth,
            taken_on: takenOn,
            visible_to_patient: visible,
            title: f.name,
          }),
        );
      }
      notify(`${files.length} file${files.length > 1 ? 's' : ''} saved`, 'success');
      setFiles([]);
      onDone();
      onClose();
    } catch (e) {
      notify(errorText(e), 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={`Add to ${firstName(patient.name)}'s file`}
      footer={
        <>
          <button className="btn btn-ghost" onClick={onClose}>
            Cancel
          </button>
          <button className="btn btn-primary" disabled={!files.length || busy} onClick={save}>
            {busy ? <Spinner /> : `Save ${files.length || ''}`}
          </button>
        </>
      }
    >
      {files.length ? (
        <div className="file-chips">
          {files.map((f) => (
            <span key={f.name} className="chip">
              {f.name} · {fileSize(f.size)}
            </span>
          ))}
          <button className="btn btn-ghost btn-sm" onClick={() => setFiles([])}>
            Clear
          </button>
        </div>
      ) : (
        <DropZone onFiles={setFiles} multiple capture accept="image/*,application/pdf,.dcm,.stl,.ply" title="Drop X-rays, reports or photos" hint="JPG, PNG, PDF, DICOM, STL or PLY" />
      )}
      <div className="form-grid">
        <Field label="Type">
          <select className="input" value={kind} onChange={(e) => setKind(e.target.value)}>
            <option value="radiograph">X-ray / radiograph</option>
            <option value="report">Report (blood test, referral…)</option>
            <option value="photo">Clinical photo</option>
            <option value="prescription">Prescription</option>
            <option value="other">Other</option>
          </select>
        </Field>
        {kind === 'radiograph' && (
          <Field label="X-ray type">
            <select className="input" value={subtype} onChange={(e) => setSubtype(e.target.value)}>
              {RADIOGRAPH_TYPES.map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
          </Field>
        )}
        <Field label="Teeth" hint="FDI numbers, e.g. 36, 37">
          <input className="input" value={teeth} onChange={(e) => setTeeth(e.target.value)} />
        </Field>
        <Field label="Taken on">
          <input className="input" type="date" value={takenOn} onChange={(e) => setTakenOn(e.target.value)} />
        </Field>
      </div>
      <label className="check">
        <input type="checkbox" checked={visible} onChange={(e) => setVisible(e.target.checked)} /> Show in the patient's app
      </label>
    </Modal>
  );
}

function AlertsModal({ patient, open, onClose, onSaved }: { patient: Patient; open: boolean; onClose: () => void; onSaved: () => void }) {
  const notify = useToast();
  const [alerts, setAlerts] = useState<Alert[]>(patient.alerts);
  const [label, setLabel] = useState('');
  const [severity, setSeverity] = useState<Alert['severity']>('high');
  const save = async () => {
    try {
      await api.patch(`/patients/${patient.id}`, { alerts });
      onSaved();
      onClose();
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };
  return (
    <Modal open={open} onClose={onClose} title="Medical alerts" footer={<button className="btn btn-primary" onClick={save}>Save</button>}>
      <p className="muted">Shown in red on every screen and in the morning huddle, so nobody misses a blood thinner or an allergy.</p>
      <div className="chips wrap">
        {alerts.map((a) => (
          <span key={a.label} className={`chip chip-${a.severity}`}>
            {a.label}
            <button className="chip-x" onClick={() => setAlerts(alerts.filter((x) => x.label !== a.label))} aria-label="Remove">
              ×
            </button>
          </span>
        ))}
      </div>
      <div className="inline-form">
        <input className="input" value={label} onChange={(e) => setLabel(e.target.value)} placeholder="e.g. Allergic to penicillin" />
        <select className="input" value={severity} onChange={(e) => setSeverity(e.target.value as Alert['severity'])}>
          <option value="high">High</option>
          <option value="medium">Medium</option>
          <option value="low">Low</option>
        </select>
        <button
          className="btn btn-ghost"
          disabled={!label.trim()}
          onClick={() => {
            setAlerts([...alerts, { label: label.trim(), severity }]);
            setLabel('');
          }}
        >
          <Plus size={14} /> Add
        </button>
      </div>
    </Modal>
  );
}

function InviteModal({ patient, clinic, open, onClose }: { patient: Patient; clinic: string; open: boolean; onClose: () => void }) {
  const notify = useToast();
  const [invite, setInvite] = useState<{ username: string; code: string; expires_at: string } | null>(null);
  const create = async () => {
    try {
      setInvite(await api.post(`/patients/${patient.id}/invite`, {}));
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };
  const link = invite ? `${window.location.origin}/activate?u=${invite.username}&c=${invite.code}` : '';
  const message = `Namaste ${firstName(patient.name)}! ${clinic} now keeps your dental records, X-rays, bills and appointments in one place. Open this link to set your password: ${link}`;
  return (
    <Modal open={open} onClose={onClose} title="Give the patient their app">
      {!invite ? (
        <>
          <p>
            {firstName(patient.name)} will log in with <strong>{patient.phone ?? 'their mobile number'}</strong>. They can see visit summaries in their
            language, X-rays you share, bills (and pay by UPI), and send you reports you ask for.
          </p>
          <button className="btn btn-primary" onClick={create} disabled={!patient.phone}>
            <Smartphone size={16} /> Create invite link
          </button>
          {!patient.phone && <p className="form-error">Add a mobile number first.</p>}
        </>
      ) : (
        <>
          <p>Send this on WhatsApp. The link works once and expires {day(invite.expires_at)}.</p>
          <div className="copy-box mono">{link}</div>
          <div className="row-gap">
            <a className="btn btn-gold" href={whatsappLink(patient.phone, message)} target="_blank" rel="noreferrer">
              <Send size={16} /> Send on WhatsApp
            </a>
            <button className="btn btn-ghost" onClick={() => navigator.clipboard.writeText(link).then(() => notify('Link copied', 'success'))}>
              Copy link
            </button>
          </div>
        </>
      )}
    </Modal>
  );
}

function Money({ patient, bills, onChange }: { patient: Patient; bills: Bill[]; onChange: () => void }) {
  const notify = useToast();
  const [adding, setAdding] = useState(false);
  const [label, setLabel] = useState('');
  const [amount, setAmount] = useState('');
  const [paidNow, setPaidNow] = useState('');
  const [method, setMethod] = useState('cash');
  const [qrFor, setQrFor] = useState<string | null>(null);

  const create = async () => {
    try {
      await api.post('/bills', {
        patient_id: patient.id,
        items: [{ label, amount: Number(amount) }],
        payment: paidNow ? { amount: Number(paidNow), method } : null,
      });
      setAdding(false);
      setLabel('');
      setAmount('');
      setPaidNow('');
      onChange();
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };
  const pay = async (bill: Bill) => {
    const value = window.prompt(`Amount received for this bill (due ${rupees(bill.due)})`, String(bill.due));
    if (!value) return;
    try {
      await api.post(`/bills/${bill.id}/payments`, { amount: Number(value), method: 'cash' });
      onChange();
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };
  const verify = async (paymentId: string, status: string) => {
    await api.patch(`/payments/${paymentId}`, { status }).catch((e) => notify(errorText(e), 'error'));
    onChange();
  };

  return (
    <div className="stack">
      <div className="row-between">
        <h3>Bills</h3>
        <button className="btn btn-primary btn-sm" onClick={() => setAdding(true)}>
          <Plus size={14} /> New bill
        </button>
      </div>
      {bills.length ? (
        bills.map((b) => (
          <div key={b.id} className="bill">
            <div className="bill-head">
              <span>{day(b.created_at)}</span>
              <Status value={b.status} />
              <strong className="bill-total">{rupees(b.total)}</strong>
            </div>
            <ul className="bill-items">
              {b.items.map((i, k) => (
                <li key={k}>
                  <span>{i.label}</span>
                  <span>{rupees(i.amount)}</span>
                </li>
              ))}
            </ul>
            {b.payments.map((p) => (
              <div key={p.id} className="bill-pay">
                <span>
                  {p.method.toUpperCase()} {p.reference && <span className="mono">{p.reference}</span>} · {day(p.received_at)}
                </span>
                <span>{rupees(p.amount)}</span>
                <Status value={p.status} />
                {p.status === 'claimed' && (
                  <>
                    <button className="btn btn-blue btn-sm" onClick={() => verify(p.id, 'confirmed')}>
                      Confirm
                    </button>
                    <button className="btn btn-ghost btn-sm" onClick={() => verify(p.id, 'rejected')}>
                      Reject
                    </button>
                  </>
                )}
              </div>
            ))}
            {b.due > 0 && (
              <div className="bill-actions">
                <span className="bill-due">{rupees(b.due)} due</span>
                <button className="btn btn-ghost btn-sm" onClick={() => pay(b)}>
                  <Wallet size={14} /> Record payment
                </button>
                <button className="btn btn-gold btn-sm" onClick={() => setQrFor(qrFor === b.id ? null : b.id)}>
                  UPI QR
                </button>
              </div>
            )}
            {qrFor === b.id && <UpiCard billId={b.id} />}
          </div>
        ))
      ) : (
        <Empty icon={<Wallet size={20} />} title="No bills yet">Fees you mention while dictating appear here automatically.</Empty>
      )}
      <Modal open={adding} onClose={() => setAdding(false)} title="New bill" footer={<button className="btn btn-primary" disabled={!label || !amount} onClick={create}>Create bill</button>}>
        <div className="form-grid">
          <Field label="For">
            <input className="input" value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Root canal treatment" />
          </Field>
          <Field label="Amount (₹)">
            <input className="input" inputMode="numeric" value={amount} onChange={(e) => setAmount(e.target.value.replace(/\D/g, ''))} />
          </Field>
          <Field label="Paid now (₹)">
            <input className="input" inputMode="numeric" value={paidNow} onChange={(e) => setPaidNow(e.target.value.replace(/\D/g, ''))} />
          </Field>
          <Field label="How">
            <select className="input" value={method} onChange={(e) => setMethod(e.target.value)}>
              <option value="cash">Cash</option>
              <option value="upi">UPI</option>
              <option value="card">Card</option>
            </select>
          </Field>
        </div>
      </Modal>
    </div>
  );
}

function Care({ patient, related, onChange }: { patient: Patient; related: Related; onChange: () => void }) {
  const notify = useToast();
  const { settings } = useAuth();
  const [taskTitle, setTaskTitle] = useState('');
  const [taskKind, setTaskKind] = useState('upload');
  const [appt, setAppt] = useState({ date: '', time: '10:00', reason: '' });
  const [lab, setLab] = useState({ work: 'Crown', teeth: '', shade: '', lab_name: '', due_on: '' });

  const addTask = async () => {
    try {
      await api.post('/tasks', { patient_id: patient.id, title: taskTitle, kind: taskKind });
      setTaskTitle('');
      onChange();
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };
  const book = async () => {
    try {
      await api.post('/appointments', { patient_id: patient.id, starts_at: atClinic(appt.date, appt.time), reason: appt.reason });
      setAppt({ date: '', time: '10:00', reason: '' });
      notify('Booked', 'success');
      onChange();
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };
  const addLab = async () => {
    try {
      await api.post('/lab', {
        patient_id: patient.id,
        work: lab.work,
        teeth: lab.teeth.split(/[ ,]+/).filter(Boolean).map(Number),
        shade: lab.shade || null,
        lab_name: lab.lab_name,
        due_on: lab.due_on || null,
      });
      setLab({ work: 'Crown', teeth: '', shade: '', lab_name: '', due_on: '' });
      onChange();
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };

  return (
    <div className="grid-2">
      <section className="card">
        <div className="card-head">
          <h3>
            <ClipboardList size={16} /> Asked of the patient
          </h3>
        </div>
        <div className="inline-form">
          <input className="input" value={taskTitle} onChange={(e) => setTaskTitle(e.target.value)} placeholder="Upload your blood sugar report" />
          <select className="input" value={taskKind} onChange={(e) => setTaskKind(e.target.value)}>
            <option value="upload">Upload</option>
            <option value="history">Fill medical history</option>
            <option value="todo">To do</option>
          </select>
          <button className="btn btn-blue" disabled={!taskTitle.trim()} onClick={addTask}>
            Ask
          </button>
        </div>
        <div className="quick-asks">
          {['Upload your OPG / X-ray', 'Upload blood sugar (HbA1c) report', 'Send a photo of the swelling'].map((t) => (
            <button key={t} className="chip chip-btn" onClick={() => setTaskTitle(t)}>
              {t}
            </button>
          ))}
          <button className="chip chip-btn" onClick={() => { setTaskTitle('Fill your medical history'); setTaskKind('history'); }}>
            Fill your medical history
          </button>
        </div>
        {related.tasks.map((t) => (
          <div key={t.id} className="mini-row">
            <Status value={t.status} />
            <span>{t.title}</span>
            {t.document_id && (
              <a href={`/api/documents/${t.document_id}/file`} target="_blank" rel="noreferrer" className="btn btn-ghost btn-sm">
                View upload
              </a>
            )}
          </div>
        ))}
        {!patient.has_app && <p className="muted small">Tip: invite them to the app so they can do these from home.</p>}
      </section>

      <section className="card">
        <div className="card-head">
          <h3>
            <CalendarPlus size={16} /> Appointments
          </h3>
        </div>
        <div className="inline-form">
          <input className="input" type="date" value={appt.date} onChange={(e) => setAppt({ ...appt, date: e.target.value })} />
          <input className="input" type="time" value={appt.time} onChange={(e) => setAppt({ ...appt, time: e.target.value })} />
          <input className="input" value={appt.reason} onChange={(e) => setAppt({ ...appt, reason: e.target.value })} placeholder="Reason" />
          <button className="btn btn-blue" disabled={!appt.date} onClick={book}>
            Book
          </button>
        </div>
        {related.appointments.map((a) => (
          <div key={a.id} className="mini-row">
            <Status value={a.status} />
            <span>
              {day(a.starts_at, { weekday: 'short', day: 'numeric', month: 'short' })} · {clock(a.starts_at)} {a.reason && `· ${a.reason}`}
            </span>
          </div>
        ))}
      </section>

      <section className="card">
        <div className="card-head">
          <h3>
            <FlaskConical size={16} /> Lab work
          </h3>
        </div>
        <div className="form-grid tight">
          <input className="input" value={lab.work} onChange={(e) => setLab({ ...lab, work: e.target.value })} placeholder="Crown" />
          <input className="input" value={lab.teeth} onChange={(e) => setLab({ ...lab, teeth: e.target.value })} placeholder="Teeth e.g. 36" />
          <input className="input" value={lab.shade} onChange={(e) => setLab({ ...lab, shade: e.target.value })} placeholder="Shade e.g. A2" />
          <input className="input" value={lab.lab_name} onChange={(e) => setLab({ ...lab, lab_name: e.target.value })} placeholder="Lab name" />
          <input className="input" type="date" value={lab.due_on} onChange={(e) => setLab({ ...lab, due_on: e.target.value })} />
          <button className="btn btn-blue" disabled={!lab.work} onClick={addLab}>
            Send to lab
          </button>
        </div>
        {related.lab_cases.map((c) => (
          <div key={c.id} className="mini-row">
            <Status value={c.status} />
            <span>
              {c.work} {c.teeth.join(', ')} {c.shade && `· ${c.shade}`} {c.lab_name && `· ${c.lab_name}`}
            </span>
            {c.due_on && <span className={`badge ${c.overdue ? 'badge-red' : 'badge-grey'}`}>due {day(c.due_on, { day: 'numeric', month: 'short' })}</span>}
          </div>
        ))}
      </section>

      <section className="card">
        <div className="card-head">
          <h3>
            <FileText size={16} /> Prescriptions
          </h3>
        </div>
        {related.prescriptions.length ? (
          related.prescriptions.map((r) => (
            <div key={r.id} className="mini-row">
              <span>
                {day(r.created_at)} · {r.items.map((m) => m.drug).join(', ') || r.advice}
              </span>
              <button className="btn btn-ghost btn-sm" onClick={() => printPrescription(settings, patient, r.created_at, r.items, r.advice)}>
                Print
              </button>
            </div>
          ))
        ) : (
          <p className="muted">Medicines you dictate become printable prescriptions here.</p>
        )}
      </section>
    </div>
  );
}

export default function PatientPage() {
  const { id } = useParams();
  const { me, settings } = useAuth();
  const notify = useToast();
  const [tab, setTab] = useState<TabId>('notes');
  const [selectedTooth, setSelectedTooth] = useState<number | null>(null);
  const [milk, setMilk] = useState(false);
  const [viewer, setViewer] = useState<Doc | null>(null);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [alertsOpen, setAlertsOpen] = useState(false);
  const [inviteOpen, setInviteOpen] = useState(false);
  const patient = useApi<Patient>(`/patients/${id}`);
  const visits = useApi<Visit[]>(`/patients/${id}/visits`);
  const docs = useApi<Doc[]>(`/patients/${id}/documents`);
  const teeth = useApi<{ teeth: ToothInfo[] }>(`/patients/${id}/teeth`);
  const related = useApi<Related>(`/patients/${id}/related`);

  const reloadAll = () => {
    patient.reload();
    visits.reload();
    docs.reload();
    teeth.reload();
    related.reload();
  };

  if (patient.error) return <div className="page"><Empty title="Patient not found">{patient.error}</Empty></div>;
  if (!patient.data) return <div className="page"><Skeleton lines={8} /></div>;
  const p = patient.data;
  const radiographs = (docs.data ?? []).filter((d) => d.kind === 'radiograph');
  const otherDocs = (docs.data ?? []).filter((d) => !['radiograph', 'scan_model'].includes(d.kind));
  const toothInfo = teeth.data?.teeth.find((t) => t.tooth === selectedTooth);
  const visibleToggle = async (d: Doc) => {
    await api.patch(`/documents/${d.id}`, { visible_to_patient: !d.visible_to_patient }).catch((e) => notify(errorText(e), 'error'));
    docs.reload();
  };
  const removeDoc = async (d: Doc) => {
    if (!window.confirm(`Delete ${d.title}?`)) return;
    await api.del(`/documents/${d.id}`).catch((e) => notify(errorText(e), 'error'));
    docs.reload();
  };
  const r = related.data;

  return (
    <div className="page">
      <section className="patient-hero card">
        <Avatar name={p.name} size={64} />
        <div className="hero-main">
          <h1>{p.name}</h1>
          <p className="muted">
            {[p.age ? `${p.age} years` : null, p.sex, p.file_no ? `file #${p.file_no}` : null, `prefers ${LANGUAGES[p.language]?.label ?? 'English'}`]
              .filter(Boolean)
              .join(' · ')}
          </p>
          <div className="hero-alerts">
            <AlertChips alerts={p.alerts} max={6} />
            <button className="btn btn-ghost btn-sm" onClick={() => setAlertsOpen(true)}>
              <Pencil size={13} /> {p.alerts.length ? 'Edit alerts' : 'Add medical alert'}
            </button>
          </div>
        </div>
        <div className="hero-side">
          <div className="hero-money">
            <span className="muted">Balance</span>
            <strong className={p.balance ? 'danger-text' : ''}>{rupees(p.balance)}</strong>
            <span className="muted small">last visit {relativeDay(p.last_visit)}</span>
          </div>
          <div className="hero-actions">
            {p.phone && (
              <>
                <a className="icon-btn" href={`tel:${p.phone}`} title="Call">
                  <Phone size={16} />
                </a>
                <a className="icon-btn" href={whatsappLink(p.phone, `Hello ${firstName(p.name)}, `)} target="_blank" rel="noreferrer" title="WhatsApp">
                  <MessageCircle size={16} />
                </a>
              </>
            )}
            <button className="btn btn-ghost btn-sm" onClick={() => setInviteOpen(true)}>
              <Smartphone size={14} /> {p.has_app ? 'Has the app' : p.invited ? 'Re-send invite' : 'Invite to app'}
            </button>
          </div>
        </div>
      </section>

      <div className="action-strip">
        {me?.role === 'doctor' && (
          <Link to={`/record?patient=${p.id}`} className="btn btn-primary">
            <Mic size={16} /> Dictate a note
          </Link>
        )}
        <button className="btn btn-ghost" onClick={() => setUploadOpen(true)}>
          <ImagePlus size={16} /> Add X-ray or report
        </button>
        <button className="btn btn-ghost" onClick={() => setTab('care')}>
          <CalendarPlus size={16} /> Book / ask / lab
        </button>
        <button className="btn btn-ghost" onClick={() => setTab('money')}>
          <Wallet size={16} /> Bill
        </button>
      </div>

      <Tabs<TabId>
        value={tab}
        onChange={setTab}
        tabs={[
          { id: 'notes', label: 'Visits', count: visits.data?.length },
          { id: 'teeth', label: 'Tooth chart' },
          { id: 'images', label: 'X-rays & files', count: (docs.data ?? []).length },
          { id: 'money', label: 'Billing', count: r?.bills.filter((b) => b.due > 0).length },
          { id: 'care', label: 'Care plan', count: r?.tasks.filter((t) => t.status === 'open').length },
          { id: 'scans', label: '3D & shade', count: (r?.scans.length ?? 0) + (r?.shades.length ?? 0) },
        ]}
      />

      {tab === 'notes' && (
        <div className="stack">
          {visits.data?.length ? (
            visits.data.map((v) => (
              <VisitCard key={v.id} visit={v} patient={p} settings={settings} canEdit={me?.role === 'doctor'} onChange={reloadAll} />
            ))
          ) : (
            <Empty icon={<Mic size={22} />} title="No visits yet">
              {me?.role === 'doctor' ? 'Tap Dictate and talk through the visit. It becomes a neat note in seconds.' : 'The doctor can dictate the first note.'}
            </Empty>
          )}
        </div>
      )}

      {tab === 'teeth' && (
        <div className="grid-2 wide-left">
          <section className="card">
            <div className="card-head">
              <h3>Tooth chart</h3>
              <span className="segmented small">
                <button data-active={!milk} onClick={() => setMilk(false)}>Adult</button>
                <button data-active={milk} onClick={() => setMilk(true)}>Milk teeth</button>
              </span>
            </div>
            <ToothChart teeth={teeth.data?.teeth ?? []} selected={selectedTooth} onSelect={setSelectedTooth} milk={milk} />
          </section>
          <section className="card">
            {selectedTooth ? (
              <>
                <div className="card-head">
                  <h3>
                    Tooth {selectedTooth} <span className="muted small">{toothName(selectedTooth)}</span>
                  </h3>
                </div>
                {toothInfo?.events.length ? (
                  <div className="stack">
                    {toothInfo.events.map((e) => (
                      <div key={`${e.kind}-${e.id}`} className="tooth-event">
                        <span className="muted small">{day(e.date)}</span>
                        {e.kind === 'visit' && (
                          <p>
                            {e.procedures?.length ? <strong>{e.procedures.join(', ')}. </strong> : null}
                            {e.planned?.length ? <em>Planned: {e.planned.join(', ')}. </em> : null}
                            {e.text}
                          </p>
                        )}
                        {e.kind === 'document' && (
                          <button className="thumb inline" onClick={() => setViewer((docs.data ?? []).find((d) => d.id === e.id) ?? null)}>
                            {e.thumb_url && <img src={e.thumb_url} alt="" />}
                            <span>{e.subtype || e.doc_kind}</span>
                          </button>
                        )}
                        {e.kind === 'lab' && <p>Lab: {e.text}</p>}
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="muted">Nothing recorded for this tooth yet.</p>
                )}
              </>
            ) : (
              <Empty title="Tap a tooth">See everything ever done, planned or imaged for it.</Empty>
            )}
          </section>
        </div>
      )}

      {tab === 'images' && (
        <div className="stack">
          <div className="row-between">
            <h3>X-rays</h3>
            <button className="btn btn-primary btn-sm" onClick={() => setUploadOpen(true)}>
              <ImagePlus size={14} /> Add
            </button>
          </div>
          {radiographs.length ? (
            <div className="thumb-grid">
              {radiographs.map((d) => (
                <div key={d.id} className="doc-card">
                  <button className="doc-thumb" onClick={() => (d.mime.startsWith('image/') ? setViewer(d) : window.open(d.url, '_blank'))}>
                    {d.thumb_url ? <img src={d.thumb_url} alt="" loading="lazy" /> : <FileText size={26} />}
                  </button>
                  <div className="doc-meta">
                    <strong>{d.subtype ?? 'X-ray'}</strong>
                    <span className="muted small">
                      {d.teeth.length ? `${d.teeth.join(', ')} · ` : ''}
                      {day(d.taken_on || d.created_at, { day: 'numeric', month: 'short', year: '2-digit' })}
                    </span>
                  </div>
                  <div className="doc-tools">
                    <button className="icon-btn" title={d.visible_to_patient ? 'Visible to patient' : 'Hidden from patient'} onClick={() => visibleToggle(d)}>
                      {d.visible_to_patient ? <Eye size={14} /> : <EyeOff size={14} />}
                    </button>
                    <button className="icon-btn danger" onClick={() => removeDoc(d)} title="Delete">
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <Empty icon={<ImagePlus size={22} />} title="No X-rays yet">Add RVG/IOPA exports, OPGs from the diagnostic centre, or photos of old films.</Empty>
          )}
          <h3>Reports, photos and old pages</h3>
          {otherDocs.length ? (
            <div className="thumb-grid">
              {otherDocs.map((d) => (
                <div key={d.id} className="doc-card">
                  <a className="doc-thumb" href={d.url} target="_blank" rel="noreferrer" onClick={(e) => { if (d.mime.startsWith('image/')) { e.preventDefault(); setViewer(d); } }}>
                    {d.thumb_url ? <img src={d.thumb_url} alt="" loading="lazy" /> : <FileText size={26} />}
                  </a>
                  <div className="doc-meta">
                    <strong>{d.title}</strong>
                    <span className="muted small">
                      {d.kind} {d.uploaded_via === 'patient' ? '· from patient' : ''} · {day(d.created_at, { day: 'numeric', month: 'short' })}
                    </span>
                  </div>
                  <div className="doc-tools">
                    <button className="icon-btn" title={d.visible_to_patient ? 'Visible to patient' : 'Hidden from patient'} onClick={() => visibleToggle(d)}>
                      {d.visible_to_patient ? <Eye size={14} /> : <EyeOff size={14} />}
                    </button>
                    <button className="icon-btn danger" onClick={() => removeDoc(d)} title="Delete">
                      <Trash2 size={14} />
                    </button>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="muted">Nothing else on file.</p>
          )}
        </div>
      )}

      {tab === 'money' && r && <Money patient={p} bills={r.bills} onChange={reloadAll} />}
      {tab === 'care' && r && <Care patient={p} related={r} onChange={reloadAll} />}

      {tab === 'scans' && r && (
        <div className="stack">
          <div className="row-between">
            <h3>3D models</h3>
            <Link className="btn btn-ghost btn-sm" to={`/scan?patient=${p.id}`}>
              <Box size={14} /> New scan
            </Link>
          </div>
          {r.scans.filter((s) => s.model_document_id).length ? (
            r.scans
              .filter((s) => s.model_document_id)
              .map((s) => (
                <div key={s.id} className="card">
                  <p className="muted small">
                    {s.arch} arch · {day(s.created_at)}
                  </p>
                  <Suspense fallback={<Spinner label="Loading viewer…" />}>
                    <ModelViewer url={`/api/documents/${s.model_document_id}/file`} height={360} />
                  </Suspense>
                </div>
              ))
          ) : (
            <p className="muted">No 3D scans yet.</p>
          )}
          <h3>Shade readings</h3>
          {r.shades.length ? (
            r.shades.map((s) => (
              <div key={s.id} className="mini-row">
                <span>{day(s.created_at)}</span>
                <span>Tooth {s.tooth ?? '–'}</span>
                <strong>{s.matches[0]?.shade ?? 'uncalibrated'}</strong>
                <span className="mono muted">
                  L {s.lab.L.toFixed(1)} a {s.lab.a.toFixed(1)} b {s.lab.b.toFixed(1)}
                </span>
              </div>
            ))
          ) : (
            <p className="muted">
              No shade readings. <Link to={`/shade?patient=${p.id}`}>Measure one</Link>.
            </p>
          )}
        </div>
      )}

      <UploadModal patient={p} open={uploadOpen} onClose={() => setUploadOpen(false)} onDone={reloadAll} />
      {alertsOpen && <AlertsModal patient={p} open onClose={() => setAlertsOpen(false)} onSaved={patient.reload} />}
      <InviteModal patient={p} clinic={settings?.clinic_name ?? 'Our clinic'} open={inviteOpen} onClose={() => { setInviteOpen(false); patient.reload(); }} />
      {viewer && <ImageViewer doc={viewer} others={radiographs} onClose={() => setViewer(null)} />}
    </div>
  );
}
