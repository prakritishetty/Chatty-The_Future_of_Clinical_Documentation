import { useState } from 'react';
import { DatabaseBackup, KeyRound, Printer, Save, ShieldCheck, Sparkles, UserPlus } from 'lucide-react';
import { api, errorText } from '../../api';
import { useAuth } from '../../auth';
import { useApi } from '../../hooks';
import type { DataStatus, RecoveryKit, Settings } from '../../types';
import { relativeDay } from '../../lib/format';
import { Field, Modal, PageHead, Skeleton } from '../../ui/kit';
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
          <p className="muted small">Receptionists can book, bill, upload X-rays and file old diary pages. Only doctors dictate and edit clinical notes.</p>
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

      {isDoctor ? (
        <DataPanel />
      ) : (
        <section className="card">
          <h2>
            <ShieldCheck size={18} /> Privacy
          </h2>
          <ul className="plain-list">
            <li>Files (X-rays, scans, recordings) are encrypted before they are stored. The doctor's settings show where the records and backups are kept.</li>
            <li>Phones and tablets keep nothing except recordings made with no internet, until they upload. Lose a phone, lose no records.</li>
            <li>Each person sees only what their role allows; patients see only their own file and only what the doctor shares.</li>
            <li>AI help: {health.data?.ai === 'nvidia' ? 'on (NVIDIA)' : 'off'}.</li>
          </ul>
        </section>
      )}
    </div>
  );
}

function DataPanel() {
  const notify = useToast();
  const status = useApi<DataStatus>('/admin/data');
  const [busy, setBusy] = useState(false);
  const [password, setPassword] = useState('');
  const [kit, setKit] = useState<RecoveryKit | null>(null);
  const d = status.data;

  const backupNow = async () => {
    setBusy(true);
    try {
      const r = await api.post<{ bytes: number; files_copied: number }>('/admin/backup');
      notify(`Backed up · ${Math.max(1, Math.round(r.bytes / 1024))} KB · ${r.files_copied} new files copied`, 'success');
    } catch (e) {
      notify(errorText(e), 'error');
    } finally {
      setBusy(false);
      status.reload();
    }
  };
  const openKit = async () => {
    try {
      setKit(await api.post<RecoveryKit>('/admin/recovery-kit', { password }));
      setPassword('');
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };

  if (!d) {
    return (
      <section className="card">
        <Skeleton lines={4} />
      </section>
    );
  }
  const last = d.backup.last_ok;
  return (
    <>
      <section className="card">
        <h2>
          <ShieldCheck size={18} /> Where the data lives
        </h2>
        <dl className="facts">
          <div>
            <dt>Records</dt>
            <dd>The clinic database on {d.database}</dd>
          </div>
          <div>
            <dt>Files</dt>
            <dd>X-rays, photos, recordings and scans are encrypted with the clinic's key, then kept in {d.storage.where}</dd>
          </div>
          <div>
            <dt>Backups</dt>
            <dd>
              {d.backup.places.length ? (
                `Every ${d.backup.every_hours} hours to ${d.backup.places.join(' and ')}; the last ${d.backup.keep} are kept`
              ) : (
                <span className="warn-text">Not set up: today everything depends on this one computer.</span>
              )}
            </dd>
          </div>
          <div>
            <dt>Last backup</dt>
            <dd>
              {last ? `${relativeDay(last.at)} · ${Math.max(1, Math.round(last.bytes / 1024))} KB` : 'never'}
              {d.backup.last_error && <span className="warn-text"> · last try failed: {d.backup.last_error.error}</span>}
            </dd>
          </div>
        </dl>
        {!d.backup.places.length && (
          <p className="note-box">
            Set <code>BACKUP_DIR</code> in <code>backend/.env</code> to a Google Drive or OneDrive folder (or a USB drive) and restart: a daily
            encrypted copy then leaves this computer. To depend on no single computer at all, run the app on a small cloud server with its files in
            an S3-compatible bucket (README, “Running without one computer”).
          </p>
        )}
        <button className="btn btn-blue" disabled={busy || !d.backup.places.length} onClick={backupNow}>
          <DatabaseBackup size={16} /> {busy ? 'Backing up…' : 'Back up now'}
        </button>

        <h3>Recovery kit</h3>
        <p className="muted small">
          Backups are locked with the clinic's key, which is the one thing a backup cannot contain. Print this once and keep it somewhere safe:
          with it and a backup, the clinic can be restored on any computer.
        </p>
        <div className="form-grid tight">
          <input className="input" type="password" placeholder="Your password" value={password} onChange={(e) => setPassword(e.target.value)} />
          <button className="btn btn-ghost" disabled={!password} onClick={openKit}>
            <KeyRound size={15} /> Show recovery kit
          </button>
        </div>
      </section>

      <section className="card">
        <h2>
          <Sparkles size={18} /> AI help
        </h2>
        {d.ai.provider === 'nvidia' ? (
          <ul className="plain-list">
            <li>On, using NVIDIA {d.ai.hosted_by_nvidia ? 'cloud models (build.nvidia.com)' : 'models on your own server'}.</li>
            <li>
              Speech: {d.ai.speech_model} · notes and translations: {d.ai.text_model} · diary pages: {d.ai.vision_model}
            </li>
            {d.ai.hosted_by_nvidia && (
              <li className="warn-text">
                NVIDIA's free tier is a trial service that asks for no personal data. Recordings and photos are sent to NVIDIA, so use demo patients
                until the clinic moves to a paid or self-hosted NVIDIA setup.
              </li>
            )}
            <li>Everything the AI suggests is checked by the built-in dental rules and waits for your approval.</li>
          </ul>
        ) : (
          <p className="muted">
            Off. Paste a free key from build.nvidia.com into <code>NVIDIA_API_KEY</code> in <code>backend/.env</code> and restart to turn on
            speech-to-text, diary reading and translated summaries. Typed notes work without it.
          </p>
        )}
      </section>

      <Modal
        open={!!kit}
        onClose={() => setKit(null)}
        title="Recovery kit"
        footer={
          <button className="btn btn-primary" onClick={() => window.print()}>
            <Printer size={16} /> Print
          </button>
        }
      >
        {kit && (
          <div className="print-area kit">
            <h2>{kit.clinic} · recovery kit</h2>
            <p>
              Printed {new Date().toLocaleDateString('en-IN')}. Keep it locked away: anyone holding this sheet and your backups can read the records.
            </p>
            <div className="kit-key">
              <div className="kit-qr" dangerouslySetInnerHTML={{ __html: kit.qr_svg }} />
              <code>
                {kit.env_name}={kit.key}
              </code>
            </div>
            <h4>To bring the clinic back on another computer</h4>
            <ol>
              <li>Install Chatty on the new computer or server (README, “Running it”).</li>
              <li>
                Put the line above into <code>backend/.env</code>, and set <code>BACKUP_DIR</code> to the backup folder (now:{' '}
                {kit.backup_places.join(', ') || 'not set'}).
              </li>
              <li>
                Run <code>python backup.py restore latest</code> in the backend folder.
              </li>
              <li>Start the app and sign in as before.</li>
            </ol>
          </div>
        )}
      </Modal>
    </>
  );
}
