import { useState } from 'react';
import { Link } from 'react-router-dom';
import { IndianRupee, Plus, QrCode, Wallet } from 'lucide-react';
import { api, errorText } from '../../api';
import { useApi } from '../../hooks';
import type { Bill, Patient } from '../../types';
import { PROCEDURES, PRICE_HINTS, day, rupees } from '../../lib/format';
import { Empty, Field, Modal, PageHead, Stat, Status } from '../../ui/kit';
import { PatientPicker } from '../../ui/PatientPicker';
import { UpiCard } from '../../ui/UpiCard';
import { useToast } from '../../ui/Toast';

type Filter = 'all' | 'due' | 'claimed';

export default function Billing() {
  const notify = useToast();
  const [filter, setFilter] = useState<Filter>('due');
  const [qr, setQr] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [patient, setPatient] = useState<Patient | null>(null);
  const [lines, setLines] = useState([{ label: 'Consultation', amount: 300 }]);
  const [paid, setPaid] = useState('');
  const [method, setMethod] = useState('cash');
  const { data, reload } = useApi<{ items: Bill[]; collected_today: number; outstanding: number }>(`/bills${filter === 'all' ? '' : `?status=${filter}`}`);

  const create = async () => {
    if (!patient) return;
    try {
      await api.post('/bills', {
        patient_id: patient.id,
        items: lines.filter((l) => l.label && l.amount > 0),
        payment: paid ? { amount: Number(paid), method } : null,
      });
      setCreating(false);
      setPatient(null);
      setLines([{ label: 'Consultation', amount: 300 }]);
      setPaid('');
      reload();
    } catch (e) {
      notify(errorText(e), 'error');
    }
  };
  const verify = async (paymentId: string, status: string) => {
    await api.patch(`/payments/${paymentId}`, { status }).catch((e) => notify(errorText(e), 'error'));
    reload();
  };
  const receive = async (b: Bill) => {
    const value = window.prompt(`Amount received from ${b.patient_name} (due ${rupees(b.due)})`, String(b.due));
    if (!value) return;
    await api.post(`/bills/${b.id}/payments`, { amount: Number(value.replace(/\D/g, '')), method: 'cash' }).catch((e) => notify(errorText(e), 'error'));
    reload();
  };

  return (
    <div className="page">
      <PageHead
        eyebrow="Billing"
        title="Money in, money due"
        actions={
          <button className="btn btn-primary" onClick={() => setCreating(true)}>
            <Plus size={16} /> New bill
          </button>
        }
      />
      <div className="stat-row">
        <Stat label="Collected today" value={rupees(data?.collected_today)} tone="gold" />
        <Stat label={filter === 'all' ? 'Outstanding (all)' : 'Outstanding (shown)'} value={rupees(data?.outstanding)} />
      </div>
      <div className="segmented">
        {(['due', 'claimed', 'all'] as Filter[]).map((f) => (
          <button key={f} data-active={filter === f} onClick={() => setFilter(f)}>
            {f === 'due' ? 'Due' : f === 'claimed' ? 'UPI to confirm' : 'All'}
          </button>
        ))}
      </div>
      {data?.items.length ? (
        <div className="stack">
          {data.items.map((b) => (
            <div key={b.id} className="bill">
              <div className="bill-head">
                <Link to={`/patients/${b.patient_id}`}>
                  <strong>{b.patient_name}</strong>
                </Link>
                <span className="muted">{day(b.created_at)}</span>
                <Status value={b.status} />
                <strong className="bill-total">{rupees(b.total)}</strong>
              </div>
              <p className="muted small">{b.items.map((i) => `${i.label} ${rupees(i.amount)}`).join(' · ')}</p>
              {b.payments
                .filter((p) => p.status === 'claimed')
                .map((p) => (
                  <div key={p.id} className="bill-pay claim">
                    <span>
                      Patient says paid {rupees(p.amount)} by UPI · ref <span className="mono">{p.reference}</span>
                    </span>
                    <button className="btn btn-blue btn-sm" onClick={() => verify(p.id, 'confirmed')}>
                      Confirm
                    </button>
                    <button className="btn btn-ghost btn-sm" onClick={() => verify(p.id, 'rejected')}>
                      Reject
                    </button>
                  </div>
                ))}
              {b.due > 0 && (
                <div className="bill-actions">
                  <span className="bill-due">{rupees(b.due)} due</span>
                  <button className="btn btn-ghost btn-sm" onClick={() => receive(b)}>
                    <Wallet size={14} /> Received
                  </button>
                  <button className="btn btn-gold btn-sm" onClick={() => setQr(qr === b.id ? null : b.id)}>
                    <QrCode size={14} /> UPI QR
                  </button>
                </div>
              )}
              {qr === b.id && <UpiCard billId={b.id} />}
            </div>
          ))}
        </div>
      ) : (
        <Empty icon={<IndianRupee size={22} />} title={filter === 'due' ? 'Nobody owes anything' : 'Nothing here'}>
          Fees you say while dictating (“quoted 6000, collected 1500”) turn into bills by themselves.
        </Empty>
      )}

      <Modal
        open={creating}
        onClose={() => setCreating(false)}
        title="New bill"
        footer={
          <button className="btn btn-primary" disabled={!patient || !lines.some((l) => l.amount > 0)} onClick={create}>
            Create bill · {rupees(lines.reduce((s, l) => s + (l.amount || 0), 0))}
          </button>
        }
      >
        <Field label="Patient">
          <PatientPicker value={patient} onChange={setPatient} />
        </Field>
        {lines.map((l, i) => (
          <div key={i} className="fee-row">
            <select
              className="input"
              value={Object.values(PROCEDURES).includes(l.label) ? l.label : ''}
              onChange={(e) => {
                const code = Object.entries(PROCEDURES).find(([, v]) => v === e.target.value)?.[0];
                setLines(lines.map((x, j) => (j === i ? { label: e.target.value, amount: code ? PRICE_HINTS[code] ?? x.amount : x.amount } : x)));
              }}
            >
              <option value="">Other…</option>
              {Object.values(PROCEDURES).map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
            <input className="input" value={l.label} onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))} />
            <input
              className="input"
              inputMode="numeric"
              value={l.amount}
              onChange={(e) => setLines(lines.map((x, j) => (j === i ? { ...x, amount: Number(e.target.value.replace(/\D/g, '')) } : x)))}
            />
          </div>
        ))}
        <button className="btn btn-ghost btn-sm" onClick={() => setLines([...lines, { label: '', amount: 0 }])}>
          <Plus size={13} /> Add line
        </button>
        <div className="form-grid">
          <Field label="Paid now (₹)">
            <input className="input" inputMode="numeric" value={paid} onChange={(e) => setPaid(e.target.value.replace(/\D/g, ''))} />
          </Field>
          <Field label="How">
            <select className="input" value={method} onChange={(e) => setMethod(e.target.value)}>
              <option value="cash">Cash</option>
              <option value="upi">UPI</option>
              <option value="card">Card</option>
            </select>
          </Field>
        </div>
      </Modal>
    </div>
  );
}
