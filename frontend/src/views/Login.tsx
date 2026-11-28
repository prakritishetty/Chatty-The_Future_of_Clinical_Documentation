import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { Lock, Sparkles } from 'lucide-react';
import { api, errorText } from '../api';
import { useAuth } from '../auth';
import type { Me } from '../types';
import { Field, ToothGlyph } from '../ui/kit';

export default function Login() {
  const { setMe } = useAuth();
  const [setup, setSetup] = useState<boolean | null>(null);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('');
  const [clinic, setClinic] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.get<{ needs_setup: boolean }>('/auth/setup-status').then((r) => setSetup(r.needs_setup)).catch(() => setSetup(false));
  }, []);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const me = setup
        ? await api.post<Me>('/auth/setup', { name, username, password, clinic_name: clinic })
        : await api.post<Me>('/auth/login', { username, password });
      setMe(me);
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-page">
      <div className="auth-art" aria-hidden>
        <div className="auth-art-inner">
          <span className="brand-mark big">
            <ToothGlyph size={34} />
          </span>
          <h2>Say it once. It is written, filed and remembered.</h2>
          <p>Voice notes, old case sheets, X-rays, bills and lab work for your clinic, kept on your own server.</p>
        </div>
      </div>
      <form className="auth-card" onSubmit={submit}>
        <span className="brand-mark">
          <ToothGlyph size={22} />
        </span>
        {setup ? (
          <>
            <h1>Set up your clinic</h1>
            <p className="muted">
              <Sparkles size={14} /> First time here. Create the doctor's account; you can add the receptionist later.
            </p>
            <Field label="Your name">
              <input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Dr. Sandhya" required />
            </Field>
            <Field label="Clinic name">
              <input className="input" value={clinic} onChange={(e) => setClinic(e.target.value)} placeholder="Total Dental Care" />
            </Field>
          </>
        ) : (
          <>
            <h1>Welcome back</h1>
            <p className="muted">Doctors and staff use their username. Patients use their mobile number.</p>
          </>
        )}
        <Field label={setup ? 'Choose a username' : 'Username or mobile number'}>
          <input className="input" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" required autoFocus />
        </Field>
        <Field label="Password" hint={setup ? 'At least 6 characters' : undefined}>
          <input
            className="input"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={setup ? 'new-password' : 'current-password'}
            required
          />
        </Field>
        {error && <p className="form-error">{error}</p>}
        <button className="btn btn-primary btn-block btn-lg" disabled={busy || setup === null}>
          <Lock size={16} /> {setup ? 'Create clinic' : 'Sign in'}
        </button>
        <p className="fine-print">Patient records stay on the clinic's own computer, encrypted. Nobody else can browse them.</p>
      </form>
    </div>
  );
}
