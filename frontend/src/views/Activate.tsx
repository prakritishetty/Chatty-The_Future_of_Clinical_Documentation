import { useState } from 'react';
import type { FormEvent } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { HeartHandshake } from 'lucide-react';
import { api, errorText } from '../api';
import { useAuth } from '../auth';
import type { Me } from '../types';
import { Field, ToothGlyph } from '../ui/kit';

export default function Activate() {
  const [params] = useSearchParams();
  const { setMe } = useAuth();
  const navigate = useNavigate();
  const [username, setUsername] = useState(params.get('u') ?? '');
  const [code, setCode] = useState(params.get('c') ?? '');
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (password !== confirm) {
      setError('The two passwords do not match');
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setMe(await api.post<Me>('/auth/activate', { username, code, password }));
      navigate('/', { replace: true });
    } catch (err) {
      setError(errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-page single">
      <form className="auth-card" onSubmit={submit}>
        <span className="brand-mark">
          <ToothGlyph size={22} />
        </span>
        <h1>Your dental records, in your pocket</h1>
        <p className="muted">
          <HeartHandshake size={14} /> Your clinic invited you. Set a password to see your visit notes, X-rays, bills and
          next appointment.
        </p>
        <Field label="Mobile number">
          <input className="input" inputMode="tel" value={username} onChange={(e) => setUsername(e.target.value)} required />
        </Field>
        <Field label="Invite code" hint="It came in the clinic's WhatsApp message">
          <input className="input mono" value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} required />
        </Field>
        <Field label="New password" hint="At least 6 characters">
          <input className="input" type="password" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="new-password" required />
        </Field>
        <Field label="Type it again">
          <input className="input" type="password" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="new-password" required />
        </Field>
        {error && <p className="form-error">{error}</p>}
        <button className="btn btn-primary btn-block btn-lg" disabled={busy}>
          Open my records
        </button>
      </form>
    </div>
  );
}
