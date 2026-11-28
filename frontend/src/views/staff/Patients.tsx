import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Plus, Search, Smartphone, Users } from 'lucide-react';
import { api, errorText } from '../../api';
import { useApi, useDebounced } from '../../hooks';
import type { Patient } from '../../types';
import { LANGUAGES, relativeDay, rupees } from '../../lib/format';
import { AlertChips, Avatar, Empty, Field, Modal, PageHead, Skeleton } from '../../ui/kit';
import { useToast } from '../../ui/Toast';

export function NewPatientModal({
  open,
  onClose,
  onCreated,
  initialName = '',
}: {
  open: boolean;
  onClose: () => void;
  onCreated: (p: Patient) => void;
  initialName?: string;
}) {
  const notify = useToast();
  const [form, setForm] = useState({ name: initialName, phone: '', age: '', sex: '', language: 'en', file_no: '' });
  const [busy, setBusy] = useState(false);
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const save = async () => {
    setBusy(true);
    try {
      const p = await api.post<Patient>('/patients', {
        ...form,
        age: form.age ? Number(form.age) : null,
        sex: form.sex || null,
        phone: form.phone || null,
        file_no: form.file_no || null,
      });
      notify(`${p.name} added`, 'success');
      onCreated(p);
      setForm({ name: '', phone: '', age: '', sex: '', language: 'en', file_no: '' });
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
      title="New patient"
      footer={
        <>
          <button className="btn btn-ghost" onClick={onClose}>
            Cancel
          </button>
          <button className="btn btn-primary" disabled={!form.name.trim() || busy} onClick={save}>
            Add patient
          </button>
        </>
      }
    >
      <div className="form-grid">
        <Field label="Full name">
          <input className="input" value={form.name} onChange={set('name')} autoFocus />
        </Field>
        <Field label="Mobile" hint="Used for WhatsApp and their app login">
          <input className="input" inputMode="tel" value={form.phone} onChange={set('phone')} />
        </Field>
        <Field label="Age">
          <input className="input" inputMode="numeric" value={form.age} onChange={set('age')} />
        </Field>
        <Field label="Sex">
          <select className="input" value={form.sex} onChange={set('sex')}>
            <option value="">–</option>
            <option value="F">Female</option>
            <option value="M">Male</option>
            <option value="O">Other</option>
          </select>
        </Field>
        <Field label="Preferred language" hint="Visit summaries are written in this language">
          <select className="input" value={form.language} onChange={set('language')}>
            {Object.entries(LANGUAGES).map(([k, v]) => (
              <option key={k} value={k}>
                {v.label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Old file / card number">
          <input className="input" value={form.file_no} onChange={set('file_no')} />
        </Field>
      </div>
    </Modal>
  );
}

export default function Patients() {
  const navigate = useNavigate();
  const [q, setQ] = useState('');
  const [adding, setAdding] = useState(false);
  const term = useDebounced(q, 200);
  const { data, loading } = useApi<{ total: number; items: Patient[] }>(`/patients?limit=100&q=${encodeURIComponent(term)}`);

  return (
    <div className="page">
      <PageHead
        eyebrow={data ? `${data.total} on file` : 'Patients'}
        title="Patients"
        actions={
          <button className="btn btn-primary" onClick={() => setAdding(true)}>
            <Plus size={16} /> New patient
          </button>
        }
      />
      <div className="search-field big">
        <Search size={18} />
        <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search by name, phone or old file number" autoFocus />
      </div>
      {loading && !data ? (
        <Skeleton lines={6} />
      ) : data?.items.length ? (
        <div className="patient-list stagger">
          {data.items.map((p) => (
            <Link key={p.id} to={`/patients/${p.id}`} className="patient-row">
              <Avatar name={p.name} />
              <div className="patient-main">
                <strong>{p.name}</strong>
                <span className="muted">
                  {[p.age ? `${p.age}y` : null, p.sex, p.phone, p.file_no ? `#${p.file_no}` : null].filter(Boolean).join(' · ')}
                </span>
              </div>
              <AlertChips alerts={p.alerts} max={2} />
              <span className="patient-last muted">last visit {relativeDay(p.last_visit)}</span>
              {!!p.balance && <span className="badge badge-red">{rupees(p.balance)}</span>}
              {p.has_app && (
                <span className="badge badge-blue" title="Uses the patient app">
                  <Smartphone size={12} />
                </span>
              )}
            </Link>
          ))}
        </div>
      ) : (
        <Empty icon={<Users size={22} />} title={q ? 'No one matches that' : 'No patients yet'}>
          {q ? 'Try part of the name or the phone number.' : 'Add one, dictate a note, or digitise old case sheets.'}
        </Empty>
      )}
      <NewPatientModal open={adding} onClose={() => setAdding(false)} onCreated={(p) => navigate(`/patients/${p.id}`)} />
    </div>
  );
}
