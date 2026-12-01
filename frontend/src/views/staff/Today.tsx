import { Link } from 'react-router-dom';
import {
  ArrowRight,
  CalendarPlus,
  CheckCircle2,
  Clock,
  FileImage,
  FlaskConical,
  Inbox,
  MessageCircle,
  ScanText,
  Volume2,
  Wallet,
} from 'lucide-react';
import { api, errorText } from '../../api';
import { useAuth } from '../../auth';
import { useApi } from '../../hooks';
import type { Appointment, Huddle } from '../../types';
import { clock, day, firstName, greeting, rupees, speak } from '../../lib/format';
import { AlertChips, Avatar, Empty, PageHead, Skeleton, Stat, Status } from '../../ui/kit';
import { useToast } from '../../ui/Toast';

function huddleScript(h: Huddle, who: string) {
  const parts = [`${greeting()}, ${who}.`];
  const open = h.appointments.filter((a) => a.status !== 'cancelled');
  if (!open.length) parts.push('No appointments today.');
  else {
    parts.push(`You have ${open.length} appointment${open.length > 1 ? 's' : ''} today.`);
    for (const a of open.slice(0, 4)) {
      const risk = a.alerts.filter((x) => x.severity === 'high').map((x) => x.label);
      parts.push(`${clock(a.starts_at)}, ${a.patient_name}${a.reason ? `, ${a.reason}` : ''}.${risk.length ? ` Careful: ${risk.join(', ')}.` : ''}`);
    }
  }
  if (h.lab_due.length) parts.push(`${h.lab_due.length} lab case${h.lab_due.length > 1 ? 's are' : ' is'} due.`);
  if (h.stats.collected_today) parts.push(`${rupees(h.stats.collected_today).replace('₹', '')} rupees collected so far.`);
  return parts.join(' ');
}

function ApptRow({ a, onChange }: { a: Appointment; onChange: () => void }) {
  const notify = useToast();
  const setStatus = async (status: string) => {
    try {
      await api.patch(`/appointments/${a.id}`, { status });
      onChange();
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };
  const remind = async () => {
    try {
      const r = await api.get<{ whatsapp_url: string }>(`/appointments/${a.id}/reminder`);
      window.open(r.whatsapp_url, '_blank', 'noopener');
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };
  return (
    <div className="appt" data-status={a.status}>
      <div className="appt-time">
        <strong>{clock(a.starts_at)}</strong>
        <span className="muted">{a.duration_min}m</span>
      </div>
      <div className="appt-body">
        <div className="appt-who">
          <Avatar name={a.patient_name ?? '?'} size={32} />
          <Link to={`/patients/${a.patient_id}`} className="appt-name">
            {a.patient_name}
          </Link>
          <Status value={a.status} />
          {!!a.balance && <span className="badge badge-red">{rupees(a.balance)} due</span>}
        </div>
        {a.reason && <p className="appt-reason">{a.reason}</p>}
        <AlertChips alerts={a.alerts} />
        {a.last_visit && (
          <p className="appt-last">
            <Clock size={12} /> Last visit {day(a.last_visit.date, { day: 'numeric', month: 'short' })}: {a.last_visit.text}
          </p>
        )}
      </div>
      <div className="appt-actions">
        {a.status === 'booked' && (
          <button className="btn btn-ghost btn-sm" onClick={() => setStatus('arrived')}>
            Arrived
          </button>
        )}
        {(a.status === 'booked' || a.status === 'arrived') && (
          <button className="btn btn-blue btn-sm" onClick={() => setStatus('done')}>
            <CheckCircle2 size={14} /> Done
          </button>
        )}
        {a.status === 'booked' && (
          <button className="icon-btn" title="WhatsApp reminder" onClick={remind}>
            <MessageCircle size={16} />
          </button>
        )}
      </div>
    </div>
  );
}

export default function Today() {
  const { me } = useAuth();
  const { data, loading, reload } = useApi<Huddle>('/huddle');
  const who = me?.role === 'doctor' ? `Doctor ${firstName(me.name.replace(/^dr\.?\s*/i, ''))}` : firstName(me?.name ?? '');
  const s = data?.stats;
  const review = (s?.drafts ?? 0) + (s?.imports_to_review ?? 0);

  return (
    <div className="page">
      <PageHead
        eyebrow={day(new Date().toISOString(), { weekday: 'long', day: 'numeric', month: 'long' })}
        title={`${greeting()}, ${who}`}
        actions={
          data && (
            <button className="btn btn-ghost" onClick={() => speak(huddleScript(data, who))}>
              <Volume2 size={16} /> Read my day
            </button>
          )
        }
      />

      <div className="stat-row">
        <Stat label="Appointments" value={s ? `${s.done}/${s.appointments}` : '–'} note="seen today" />
        <Stat label="Collected" value={rupees(s?.collected_today)} note="confirmed today" tone="gold" />
        <Stat label="To review" value={review} note={<Link to={s?.drafts ? '/record' : '/import'}>notes & scans</Link>} />
        <Stat label="Payments to check" value={s?.payments_to_verify ?? 0} note={<Link to="/billing">UPI claims</Link>} />
      </div>

      <div className="grid-2">
        <section className="card">
          <div className="card-head">
            <h2>Today's chair</h2>
            <Link to="/schedule" className="btn btn-ghost btn-sm">
              <CalendarPlus size={14} /> Book
            </Link>
          </div>
          {loading && !data ? (
            <Skeleton lines={4} />
          ) : data?.appointments.length ? (
            <div className="stack stagger">
              {data.appointments.map((a) => (
                <ApptRow key={a.id} a={a} onChange={reload} />
              ))}
            </div>
          ) : (
            <Empty icon={<Clock size={22} />} title="No appointments today">
              A quiet day is a good day to <Link to="/import">file a few old diary pages</Link>.
            </Empty>
          )}
        </section>

        <div className="stack">
          <section className="card">
            <div className="card-head">
              <h2>Needs you</h2>
            </div>
            <div className="todo-list">
              <Link to="/record" className="todo" data-empty={!s?.drafts}>
                <Inbox size={18} /> <span>Dictations to approve</span> <strong>{s?.drafts ?? 0}</strong> <ArrowRight size={14} />
              </Link>
              <Link to="/import" className="todo" data-empty={!s?.imports_to_review}>
                <ScanText size={18} /> <span>Old pages to check</span> <strong>{s?.imports_to_review ?? 0}</strong> <ArrowRight size={14} />
              </Link>
              <Link to="/billing" className="todo" data-empty={!s?.payments_to_verify}>
                <Wallet size={18} /> <span>UPI payments to confirm</span> <strong>{s?.payments_to_verify ?? 0}</strong> <ArrowRight size={14} />
              </Link>
              <Link to="/schedule" className="todo" data-empty={!s?.appointment_requests}>
                <CalendarPlus size={18} /> <span>Appointment requests</span> <strong>{s?.appointment_requests ?? 0}</strong> <ArrowRight size={14} />
              </Link>
            </div>
          </section>

          <section className="card">
            <div className="card-head">
              <h2>Lab work due</h2>
              <Link to="/lab" className="btn btn-ghost btn-sm">
                All <ArrowRight size={14} />
              </Link>
            </div>
            {data?.lab_due.length ? (
              <div className="stack">
                {data.lab_due.map((c) => (
                  <Link key={c.id} to={`/patients/${c.patient_id}`} className="mini-row">
                    <FlaskConical size={16} />
                    <span>
                      <strong>{c.work}</strong> · {c.patient_name}
                      {c.teeth.length ? ` · ${c.teeth.join(', ')}` : ''}
                    </span>
                    <span className={`badge ${c.overdue ? 'badge-red' : 'badge-gold'}`}>{c.overdue ? 'overdue' : day(c.due_on, { day: 'numeric', month: 'short' })}</span>
                  </Link>
                ))}
              </div>
            ) : (
              <p className="muted">Nothing due from the lab.</p>
            )}
          </section>

          <section className="card">
            <div className="card-head">
              <h2>Sent by patients</h2>
            </div>
            {data?.patient_uploads.length ? (
              <div className="thumb-grid small">
                {data.patient_uploads.map((d) => (
                  <Link key={d.id} to={`/patients/${d.patient_id}`} className="thumb" title={d.title}>
                    {d.thumb_url ? <img src={d.thumb_url} alt="" loading="lazy" /> : <FileImage size={22} />}
                    <span>{d.patient_name}</span>
                  </Link>
                ))}
              </div>
            ) : (
              <p className="muted">No new reports from patients in the last 3 days.</p>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
