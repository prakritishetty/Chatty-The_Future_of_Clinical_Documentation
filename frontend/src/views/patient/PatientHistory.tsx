import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { HeartPulse } from 'lucide-react';
import { api, errorText } from '../../api';
import { Field, Skeleton } from '../../ui/kit';
import { useToast } from '../../ui/Toast';

interface History {
  history: { flags?: Record<string, boolean>; allergies?: string; medicines?: string; other?: string };
  flags: Record<string, string>;
}

export default function PatientHistory() {
  const notify = useToast();
  const navigate = useNavigate();
  const [data, setData] = useState<History | null>(null);
  const [flags, setFlags] = useState<Record<string, boolean>>({});
  const [allergies, setAllergies] = useState('');
  const [medicines, setMedicines] = useState('');
  const [other, setOther] = useState('');

  useEffect(() => {
    api.get<History>('/portal/history').then((d) => {
      setData(d);
      setFlags(d.history.flags ?? {});
      setAllergies(d.history.allergies ?? '');
      setMedicines(d.history.medicines ?? '');
      setOther(d.history.other ?? '');
    });
  }, []);

  const save = async () => {
    try {
      await api.put('/portal/history', { flags, allergies, medicines, other });
      notify('Thank you. Your doctor will see this before treatment.', 'success');
      navigate('/');
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };

  if (!data) return <Skeleton lines={6} />;
  return (
    <div className="pstack">
      <h1>
        <HeartPulse size={22} /> Your health
      </h1>
      <p className="muted">Some conditions and medicines change how dental treatment is done. Tick anything that applies to you.</p>
      <section className="pcard">
        <div className="check-grid">
          {Object.entries(data.flags).map(([k, label]) => (
            <label key={k} className="check big">
              <input type="checkbox" checked={!!flags[k]} onChange={(e) => setFlags({ ...flags, [k]: e.target.checked })} /> {label}
            </label>
          ))}
        </div>
        <Field label="Allergies (medicines, latex, food…)" hint="Write “none” if you have none">
          <input className="input" value={allergies} onChange={(e) => setAllergies(e.target.value)} />
        </Field>
        <Field label="Medicines you take regularly">
          <textarea className="textarea small" value={medicines} onChange={(e) => setMedicines(e.target.value)} />
        </Field>
        <Field label="Anything else the doctor should know">
          <textarea className="textarea small" value={other} onChange={(e) => setOther(e.target.value)} />
        </Field>
        <button className="btn btn-primary btn-block btn-lg" onClick={save}>
          Save
        </button>
      </section>
    </div>
  );
}
