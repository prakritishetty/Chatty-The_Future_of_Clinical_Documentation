import { useState } from 'react';
import { KeyRound, Save, ShieldCheck, UserPlus } from 'lucide-react';
import { api, errorText } from '../../api';
import { useAuth } from '../../auth';
import { useApi } from '../../hooks';
import type { Settings } from '../../types';
import { relativeDay } from '../../lib/format';
import { Field, PageHead } from '../../ui/kit';
import { useToast } from '../../ui/Toast';

interface StaffUser {
  id: string;
  role: string;
  name: string;
  username: string;
  is_active: boolean;
  last_login_at: string | null;
}

export default function SettingsPage() {
  const notify = useToast();
  const { me, settings, refreshSettings } = useAuth();
  const isDoctor = me?.role === 'doctor';
  const [draft, setDraft] = useState<Settings | null>(null);
  const form = draft ?? settings;
  const staff = useApi<StaffUser[]>(isDoctor ? '/admin/users' : null);
  const [newUser, setNewUser] = useState({ role: 'receptionist', name: '', username: '', password: '' });
  const [pw, setPw] = useState({ current: '', next: '' });
  const health = useApi<{ ai: string; speech: boolean }>('/health');

  const save = async () => {
    try {
      await api.put('/settings', form ?? {});
      refreshSettings();
      setDraft(null);
      notify('Saved', 'success');
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };
  const addUser = async () => {
    try {
      await api.post('/admin/users', newUser);
      setNewUser({ role: 'receptionist', name: '', username: '', password: '' });
      staff.reload();
      notify('Account created', 'success');
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };
  const toggle = async (u: StaffUser) => {
    await api.patch(`/admin/users/${u.id}`, { is_active: !u.is_active }).catch((e) => notify(errorText(e), 'error'));
    staff.reload();
  };
  const changePassword = async () => {
    try {
      await api.post('/auth/password', { current: pw.current, new: pw.next });
      setPw({ current: '', next: '' });
      notify('Password changed', 'success');
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };
  const set = (k: keyof Settings) => (e: { target: { value: string } }) => form && setDraft({ ...form, [k]: e.target.value });

  return (
    <div className="page narrow">
      <PageHead eyebrow="Settings" title="Clinic, team and privacy" />

      {isDoctor && form && (
        <section className="card">
          <h2>Clinic</h2>
          <div className="form-grid">
            <Field label="Clinic name">
              <input className="input" value={form.clinic_name} onChange={set('clinic_name')} />
            </Field>
            <Field label="Doctor's name (on prescriptions)">
              <input className="input" value={form.doctor_name} onChange={set('doctor_name')} />
            </Field>
            <Field label="Clinic phone">
              <input className="input" value={form.clinic_phone} onChange={set('clinic_phone')} />
            </Field>
            <Field label="Address">
              <input className="input" value={form.clinic_address} onChange={set('clinic_address')} />
            </Field>
            <Field label="UPI ID" hint="e.g. totaldental@okaxis — makes QR codes on every bill">
              <input className="input" value={form.upi_vpa} onChange={set('upi_vpa')} />
            </Field>
            <Field label="Name shown in UPI apps">
              <input className="input" value={form.upi_name} onChange={set('upi_name')} />
            </Field>
          </div>
          <button className="btn btn-primary" onClick={save}>
            <Save size={16} /> Save
          </button>
        </section>
      )}

      {isDoctor && (
        <section className="card">
          <h2>Team</h2>
          <div className="stack">
            {staff.data?.map((u) => (
              <div key={u.id} className="mini-row">
                <strong>{u.name}</strong>
                <span className="muted">
                  {u.role} · {u.username} · last in {relativeDay(u.last_login_at)}
                </span>
                {u.id !== me?.id && (
                  <button className="btn btn-ghost btn-sm" onClick={() => toggle(u)}>
                    {u.is_active ? 'Disable' : 'Enable'}
                  </button>
                )}
              </div>
            ))}
          </div>
          <div className="form-grid tight">
            <select className="input" value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value })}>
              <option value="receptionist">Receptionist</option>
              <option value="doctor">Doctor</option>
            </select>
            <input className="input" placeholder="Name" value={newUser.name} onChange={(e) => setNewUser({ ...newUser, name: e.target.value })} />
            <input className="input" placeholder="Username" value={newUser.username} onChange={(e) => setNewUser({ ...newUser, username: e.target.value })} />
            <input
              className="input"
              type="password"
              placeholder="Temporary password"
              value={newUser.password}
              onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
            />
            <button className="btn btn-blue" disabled={!newUser.name || !newUser.username || newUser.password.length < 6} onClick={addUser}>
              <UserPlus size={15} /> Add
            </button>
          </div>
          <p className="muted small">Receptionists can book, bill, upload X-rays and digitise old notes. Only doctors dictate and edit clinical notes.</p>
        </section>
      )}

      <section className="card">
        <h2>Your password</h2>
        <div className="form-grid tight">
          <input className="input" type="password" placeholder="Current password" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} />
          <input className="input" type="password" placeholder="New password" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} />
          <button className="btn btn-ghost" disabled={!pw.current || pw.next.length < 6} onClick={changePassword}>
            <KeyRound size={15} /> Change
          </button>
        </div>
      </section>

      <section className="card">
        <h2>
          <ShieldCheck size={18} /> Where the data lives
        </h2>
        <ul className="plain-list">
          <li>Everything is stored on the clinic's own computer: the database and every file (X-rays, scans, recordings) — files are encrypted with a key only this computer has.</li>
          <li>Phones and tablets keep nothing except recordings made with no internet, until they upload. Lose a phone, lose no records.</li>
          <li>Each person sees only what their role allows; patients see only their own file and only what you share.</li>
          <li>
            AI help: {health.data?.ai === 'groq' ? 'on' : 'off'}. When on, audio and handwriting are sent for transcription only; when off, the
            built-in dental rules still structure typed notes.
          </li>
        </ul>
      </section>
    </div>
  );
}
