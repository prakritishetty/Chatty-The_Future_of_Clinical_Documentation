import { useState } from 'react';
import { Link } from 'react-router-dom';
import { CalendarPlus, Check, ChevronLeft, ChevronRight, MessageCircle, X } from 'lucide-react';
import { api, errorText } from '../../api';
import { useApi } from '../../hooks';
import type { Appointment, Patient } from '../../types';
import { atClinic, clinicDay, clinicToday, clock, day, isoDate } from '../../lib/format';
import { AlertChips, Avatar, Empty, Field, Modal, PageHead, Status } from '../../ui/kit';
import { PatientPicker } from '../../ui/PatientPicker';
import { useToast } from '../../ui/Toast';

export default function Schedule() {
  const notify = useToast();
  const [start, setStart] = useState(() => {
    const d = new Date();
    d.setDate(d.getDate() - ((d.getDay() + 6) % 7));
    return d;
  });
  const [selected, setSelected] = useState(clinicToday());
  const [booking, setBooking] = useState(false);
  const [patient, setPatient] = useState<Patient | null>(null);
  const [form, setForm] = useState({ date: clinicToday(), time: '10:00', duration: '30', reason: '' });
  const { data, reload } = useApi<{ items: Appointment[]; requests: Appointment[] }>(`/appointments?start=${isoDate(start)}&days=7`);

  const days = Array.from({ length: 7 }).map((_, i) => {
    const d = new Date(start);
    d.setDate(d.getDate() + i);
    return isoDate(d);
  });
  const byDay = (iso: string) => (data?.items ?? []).filter((a) => clinicDay(a.starts_at) === iso);
  const shift = (n: number) => {
    const d = new Date(start);
    d.setDate(d.getDate() + n);
    setStart(d);
  };

  const setStatus = async (a: Appointment, status: string) => {
    try {
      await api.patch(`/appointments/${a.id}`, { status });
      reload();
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };
  const remind = async (a: Appointment) => {
    const r = await api.get<{ whatsapp_url: string }>(`/appointments/${a.id}/reminder`).catch(() => null);
    if (r) window.open(r.whatsapp_url, '_blank', 'noopener');
  };
  const book = async () => {
    if (!patient) return;
    try {
      await api.post('/appointments', {
        patient_id: patient.id,
        starts_at: atClinic(form.date, form.time),
        duration_min: Number(form.duration),
        reason: form.reason,
      });
      notify(`Booked ${patient.name}`, 'success');
      setBooking(false);
      setPatient(null);
      setSelected(form.date);
      reload();
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };

  const list = byDay(selected);

  return (
    <div className="page">
      <PageHead
        eyebrow="Schedule"
        title={day(selected, { weekday: 'long', day: 'numeric', month: 'long' })}
        actions={
          <button className="btn btn-primary" onClick={() => { setForm((f) => ({ ...f, date: selected })); setBooking(true); }}>
            <CalendarPlus size={16} /> Book
          </button>
        }
      />

      <div className="week">
        <button className="icon-btn" onClick={() => shift(-7)} aria-label="Previous week">
          <ChevronLeft size={18} />
        </button>
        {days.map((iso) => {
          const count = byDay(iso).filter((a) => a.status !== 'cancelled').length;
          return (
            <button key={iso} className="week-day" data-active={iso === selected} data-today={iso === clinicToday()} onClick={() => setSelected(iso)}>
              <span>{day(iso, { weekday: 'short' })}</span>
              <strong>{day(iso, { day: 'numeric' })}</strong>
              <span className="week-count">{count ? `${count}` : ''}</span>
            </button>
          );
        })}
        <button className="icon-btn" onClick={() => shift(7)} aria-label="Next week">
          <ChevronRight size={18} />
        </button>
      </div>

      {!!data?.requests.length && (
        <section className="card gold-edge">
          <div className="card-head">
            <h2>Requests from the app</h2>
          </div>
          {data.requests.map((a) => (
            <div key={a.id} className="mini-row">
              <Avatar name={a.patient_name ?? '?'} size={28} />
              <span>
                <strong>{a.patient_name}</strong> wants {day(a.starts_at, { weekday: 'short', day: 'numeric', month: 'short' })} around {clock(a.starts_at)}
                {a.reason && ` · ${a.reason}`}
              </span>
              <button className="btn btn-blue btn-sm" onClick={() => setStatus(a, 'booked')}>
                <Check size={14} /> Confirm
              </button>
              <button className="btn btn-ghost btn-sm" onClick={() => setStatus(a, 'cancelled')}>
                <X size={14} /> Decline
              </button>
            </div>
          ))}
        </section>
      )}

      <section className="card">
        {list.length ? (
          <div className="stack">
            {list.map((a) => (
              <div key={a.id} className="appt" data-status={a.status}>
                <div className="appt-time">
                  <strong>{clock(a.starts_at)}</strong>
                  <span className="muted">{a.duration_min}m</span>
                </div>
                <div className="appt-body">
                  <div className="appt-who">
                    <Avatar name={a.patient_name ?? '?'} size={30} />
                    <Link to={`/patients/${a.patient_id}`} className="appt-name">
                      {a.patient_name}
                    </Link>
                    <Status value={a.status} />
                  </div>
                  {a.reason && <p className="appt-reason">{a.reason}</p>}
                  <AlertChips alerts={a.alerts} />
                </div>
                <div className="appt-actions">
                  <select className="input small" value={a.status} onChange={(e) => setStatus(a, e.target.value)}>
                    {['requested', 'booked', 'arrived', 'done', 'no_show', 'cancelled'].map((s) => (
                      <option key={s} value={s}>
                        {s.replace('_', ' ')}
                      </option>
                    ))}
                  </select>
                  <button className="icon-btn" onClick={() => remind(a)} title="WhatsApp reminder">
                    <MessageCircle size={16} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        ) : (
          <Empty icon={<CalendarPlus size={22} />} title="Nothing booked">
            Book from here, or just say “book Meera next Thursday at 5” while dictating.
          </Empty>
        )}
      </section>

      <Modal
        open={booking}
        onClose={() => setBooking(false)}
        title="Book an appointment"
        footer={
          <button className="btn btn-primary" disabled={!patient || !form.date} onClick={book}>
            Book
          </button>
        }
      >
        <Field label="Patient">
          <PatientPicker value={patient} onChange={setPatient} />
        </Field>
        <div className="form-grid">
          <Field label="Date">
            <input className="input" type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} />
          </Field>
          <Field label="Time">
            <input className="input" type="time" value={form.time} onChange={(e) => setForm({ ...form, time: e.target.value })} />
          </Field>
          <Field label="Minutes">
            <select className="input" value={form.duration} onChange={(e) => setForm({ ...form, duration: e.target.value })}>
              {[15, 30, 45, 60, 90].map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          </Field>
          <Field label="Reason">
            <input className="input" value={form.reason} onChange={(e) => setForm({ ...form, reason: e.target.value })} placeholder="RCT second sitting" />
          </Field>
        </div>
      </Modal>
    </div>
  );
}
