import { useState } from 'react';
import { Link } from 'react-router-dom';
import { CalendarClock, CalendarPlus, ClipboardCheck, HeartPulse, Languages, Phone, Upload, Volume2, Wallet } from 'lucide-react';
import { api, errorText, formData } from '../../api';
import { useApi } from '../../hooks';
import type { Task, Visit } from '../../types';
import { LANGUAGES, clock, day, firstName, greeting, rupees, speak } from '../../lib/format';
import { Field, Modal, Skeleton } from '../../ui/kit';
import { useToast } from '../../ui/Toast';

interface Home {
  patient: { id: string; name: string; language: string };
  clinic: { name: string; phone: string; address: string; doctor: string };
  upcoming: { id: string; starts_at: string; reason: string; status: string }[];
  tasks: Task[];
  latest_visit: Visit | null;
  due: number;
  history_done: boolean;
}

function TaskCard({ task, onDone }: { task: Task; onDone: () => void }) {
  const notify = useToast();
  const [busy, setBusy] = useState(false);
  if (task.kind === 'history') {
    return (
      <Link to="/history" className="ptask">
        <HeartPulse size={20} />
        <span>
          <strong>{task.title}</strong>
          <span className="muted">Two minutes. It keeps your treatment safe.</span>
        </span>
      </Link>
    );
  }
  const upload = async (file: File) => {
    setBusy(true);
    try {
      await api.post('/portal/documents', formData({ file, kind: 'report', task_id: task.id }));
      notify('Sent to the clinic. Thank you!', 'success');
      onDone();
    } catch (e) {
      notify(errorText(e), 'error');
    } finally {
      setBusy(false);
    }
  };
  return (
    <label className="ptask">
      <Upload size={20} />
      <span>
        <strong>{task.title}</strong>
        <span className="muted">{busy ? 'Sending…' : 'Tap to take a photo or choose a file'}</span>
      </span>
      <input type="file" hidden accept="image/*,application/pdf" onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
    </label>
  );
}

export default function PatientHome() {
  const notify = useToast();
  const { data, reload } = useApi<Home>('/portal/home');
  const [requesting, setRequesting] = useState(false);
  const [req, setReq] = useState({ preferred_date: '', preferred_time: '10:00', reason: '' });
  const [langOpen, setLangOpen] = useState(false);

  if (!data) return <Skeleton lines={6} />;
  const lang = data.patient.language;
  const visit = data.latest_visit;
  const summary = visit ? visit.summary[lang] ?? visit.summary.en : '';

  const request = async () => {
    try {
      await api.post('/portal/appointments', req);
      notify('Request sent. The clinic will confirm on WhatsApp or call you.', 'success');
      setRequesting(false);
      reload();
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };
  const setLanguage = async (l: string) => {
    await api.patch('/portal/profile', { language: l }).catch(() => {});
    setLangOpen(false);
    reload();
  };

  return (
    <div className="pstack">
      <div className="phello">
        <p className="eyebrow">{data.clinic.name}</p>
        <h1>
          {greeting()}, {firstName(data.patient.name)}
        </h1>
      </div>

      {data.upcoming.map((a) => (
        <div key={a.id} className="pcard pcard-navy">
          <CalendarClock size={22} />
          <div>
            <p className="eyebrow">{a.status === 'requested' ? 'Requested — waiting for confirmation' : 'Your next visit'}</p>
            <h2>{day(a.starts_at, { weekday: 'long', day: 'numeric', month: 'long' })}</h2>
            <p>
              {clock(a.starts_at)}
              {a.reason && ` · ${a.reason}`}
            </p>
          </div>
        </div>
      ))}
      {!data.upcoming.some((a) => a.status === 'requested') && (
        <button className="pcard pcard-action" onClick={() => setRequesting(true)}>
          <CalendarPlus size={22} />
          <span>
            <strong>{data.upcoming.length ? 'Book another visit' : 'Book a visit'}</strong>
            <span className="muted">Pick a day; the clinic confirms.</span>
          </span>
        </button>
      )}

      {!!data.tasks.length && (
        <section className="pcard">
          <h3>
            <ClipboardCheck size={18} /> The clinic asked you for
          </h3>
          <div className="pstack tight">
            {data.tasks.map((t) => (
              <TaskCard key={t.id} task={t} onDone={reload} />
            ))}
          </div>
        </section>
      )}

      {visit && (
        <section className="pcard">
          <div className="row-between">
            <h3>Your last visit · {day(visit.visit_date, { day: 'numeric', month: 'short' })}</h3>
            <button className="icon-btn" onClick={() => setLangOpen(true)} title="Language">
              <Languages size={18} />
            </button>
          </div>
          <p className="psummary">{summary}</p>
          <button className="btn btn-gold" onClick={() => speak(summary, LANGUAGES[visit.summary[lang] ? lang : 'en']?.speech)}>
            <Volume2 size={16} /> Read it to me
          </button>
          <Link className="btn btn-ghost" to="/visits">
            All visits
          </Link>
        </section>
      )}

      {data.due > 0 && (
        <Link to="/bills" className="pcard pcard-action">
          <Wallet size={22} />
          <span>
            <strong>{rupees(data.due)} to pay</strong>
            <span className="muted">Pay by UPI in one tap</span>
          </span>
        </Link>
      )}

      {!data.history_done && !data.tasks.some((t) => t.kind === 'history') && (
        <Link to="/history" className="pcard pcard-action">
          <HeartPulse size={22} />
          <span>
            <strong>Tell us about your health</strong>
            <span className="muted">Medicines, allergies, sugar, BP — so treatment is safe</span>
          </span>
        </Link>
      )}

      {data.clinic.phone && (
        <a className="pcard pcard-action" href={`tel:${data.clinic.phone}`}>
          <Phone size={22} />
          <span>
            <strong>Call the clinic</strong>
            <span className="muted">{data.clinic.phone}</span>
          </span>
        </a>
      )}

      <Modal open={requesting} onClose={() => setRequesting(false)} title="Request a visit" footer={<button className="btn btn-primary" disabled={!req.preferred_date} onClick={request}>Send request</button>}>
        <Field label="Day">
          <input className="input" type="date" value={req.preferred_date} onChange={(e) => setReq({ ...req, preferred_date: e.target.value })} />
        </Field>
        <Field label="Time that suits you">
          <input className="input" type="time" value={req.preferred_time} onChange={(e) => setReq({ ...req, preferred_time: e.target.value })} />
        </Field>
        <Field label="What for">
          <input className="input" value={req.reason} onChange={(e) => setReq({ ...req, reason: e.target.value })} placeholder="Cleaning, pain, follow-up…" />
        </Field>
      </Modal>
      <Modal open={langOpen} onClose={() => setLangOpen(false)} title="Read my summaries in">
        <div className="stack">
          {Object.entries(LANGUAGES).map(([k, v]) => (
            <button key={k} className="btn btn-ghost btn-block" data-active={k === lang} onClick={() => setLanguage(k)}>
              {v.label}
            </button>
          ))}
        </div>
        <p className="muted small">New visit summaries will be written in this language.</p>
      </Modal>
    </div>
  );
}
