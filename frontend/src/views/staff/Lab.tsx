import { useState } from 'react';
import { Link } from 'react-router-dom';
import { FlaskConical, Plus, Send } from 'lucide-react';
import { api, errorText } from '../../api';
import { useApi } from '../../hooks';
import type { LabCase, Patient } from '../../types';
import { day } from '../../lib/format';
import { Empty, Field, Modal, PageHead } from '../../ui/kit';
import { PatientPicker } from '../../ui/PatientPicker';
import { useToast } from '../../ui/Toast';

const COLUMNS: { id: string; label: string; next?: string; nextLabel?: string }[] = [
  { id: 'sent', label: 'At the lab', next: 'received', nextLabel: 'Received' },
  { id: 'received', label: 'Back, not fitted', next: 'fitted', nextLabel: 'Fitted' },
  { id: 'fitted', label: 'Fitted' },
  { id: 'redo', label: 'Redo', next: 'sent', nextLabel: 'Re-sent' },
];

export default function Lab() {
  const notify = useToast();
  const { data, reload } = useApi<LabCase[]>('/lab');
  const [open, setOpen] = useState(false);
  const [patient, setPatient] = useState<Patient | null>(null);
  const [form, setForm] = useState({ work: 'Crown', teeth: '', shade: '', lab_name: '', due_on: '', notes: '' });

  const move = async (c: LabCase, status: string) => {
    await api.patch(`/lab/${c.id}`, { status }).catch((e) => notify(errorText(e), 'error'));
    reload();
  };
  const message = async (c: LabCase) => {
    const r = await api.get<{ whatsapp_url: string }>(`/lab/${c.id}/message`).catch(() => null);
    if (r) window.open(r.whatsapp_url, '_blank', 'noopener');
  };
  const create = async () => {
    if (!patient) return;
    try {
      await api.post('/lab', {
        patient_id: patient.id,
        work: form.work,
        teeth: form.teeth.split(/[ ,]+/).filter(Boolean).map(Number),
        shade: form.shade || null,
        lab_name: form.lab_name,
        due_on: form.due_on || null,
        notes: form.notes || null,
      });
      setOpen(false);
      setPatient(null);
      setForm({ work: 'Crown', teeth: '', shade: '', lab_name: '', due_on: '', notes: '' });
      reload();
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };

  return (
    <div className="page wide">
      <PageHead
        eyebrow="Lab work"
        title="Crowns, bridges and dentures in flight"
        actions={
          <button className="btn btn-primary" onClick={() => setOpen(true)}>
            <Plus size={16} /> Send a case
          </button>
        }
      />
      {data && !data.length ? (
        <Empty icon={<FlaskConical size={22} />} title="No lab cases">
          Say “impression taken for crown on 36, shade A2” while dictating and it appears here with a due date.
        </Empty>
      ) : (
        <div className="kanban">
          {COLUMNS.map((col) => {
            const cases = (data ?? []).filter((c) => c.status === col.id);
            return (
              <section key={col.id} className="kanban-col">
                <h3>
                  {col.label} <span className="badge badge-grey">{cases.length}</span>
                </h3>
                {cases.map((c) => (
                  <div key={c.id} className="lab-card" data-overdue={c.overdue}>
                    <div className="row-between">
                      <strong>{c.work}</strong>
                      {c.due_on && <span className={`badge ${c.overdue ? 'badge-red' : 'badge-grey'}`}>{c.overdue ? 'overdue' : `due ${day(c.due_on, { day: 'numeric', month: 'short' })}`}</span>}
                    </div>
                    <Link to={`/patients/${c.patient_id}`}>{c.patient_name}</Link>
                    <p className="muted small">
                      {[c.teeth.length ? `teeth ${c.teeth.join(', ')}` : null, c.shade ? `shade ${c.shade}` : null, c.lab_name || null].filter(Boolean).join(' · ')}
                    </p>
                    <div className="row-gap">
                      {col.next && (
                        <button className="btn btn-blue btn-sm" onClick={() => move(c, col.next!)}>
                          {col.nextLabel}
                        </button>
                      )}
                      {col.id !== 'redo' && col.id !== 'fitted' && (
                        <button className="btn btn-ghost btn-sm" onClick={() => move(c, 'redo')}>
                          Redo
                        </button>
                      )}
                      <button className="icon-btn" onClick={() => message(c)} title="Send details to the lab on WhatsApp">
                        <Send size={14} />
                      </button>
                    </div>
                  </div>
                ))}
              </section>
            );
          })}
        </div>
      )}
      <Modal open={open} onClose={() => setOpen(false)} title="Send a case to the lab" footer={<button className="btn btn-primary" disabled={!patient || !form.work} onClick={create}>Save</button>}>
        <Field label="Patient">
          <PatientPicker value={patient} onChange={setPatient} />
        </Field>
        <div className="form-grid">
          <Field label="Work">
            <input className="input" value={form.work} onChange={(e) => setForm({ ...form, work: e.target.value })} list="lab-works" />
            <datalist id="lab-works">
              {['Crown', 'PFM crown', 'Zirconia crown', 'Bridge', 'Complete denture', 'Partial denture', 'Night guard', 'Aligner', 'Veneer'].map((w) => (
                <option key={w} value={w} />
              ))}
            </datalist>
          </Field>
          <Field label="Teeth">
            <input className="input" value={form.teeth} onChange={(e) => setForm({ ...form, teeth: e.target.value })} placeholder="36, 37" />
          </Field>
          <Field label="Shade" hint="Use Shade match for an objective reading">
            <input className="input" value={form.shade} onChange={(e) => setForm({ ...form, shade: e.target.value })} placeholder="A2" />
          </Field>
          <Field label="Lab">
            <input className="input" value={form.lab_name} onChange={(e) => setForm({ ...form, lab_name: e.target.value })} />
          </Field>
          <Field label="Needed by">
            <input className="input" type="date" value={form.due_on} onChange={(e) => setForm({ ...form, due_on: e.target.value })} />
          </Field>
          <Field label="Notes">
            <input className="input" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
          </Field>
        </div>
      </Modal>
    </div>
  );
}
