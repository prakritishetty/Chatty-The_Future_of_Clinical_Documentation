import { useEffect, useState } from 'react';
import { CheckCircle2, Smartphone } from 'lucide-react';
import { api, errorText } from '../api';
import type { Upi } from '../types';
import { rupees } from '../lib/format';
import { Spinner } from './kit';
import { useToast } from './Toast';

export function UpiCard({ billId, portal, onClaimed }: { billId: string; portal?: boolean; onClaimed?: () => void }) {
  const notify = useToast();
  const [upi, setUpi] = useState<Upi | null>(null);
  const [ref, setRef] = useState('');
  const [busy, setBusy] = useState(false);
  const base = portal ? '/portal/bills' : '/bills';

  useEffect(() => {
    api.get<Upi>(`${base}/${billId}/upi`).then(setUpi).catch((e) => notify(errorText(e), 'error'));
  }, [base, billId, notify]);

  if (!upi) return <Spinner label="Preparing UPI code…" />;
  if (!upi.configured) {
    return <p className="muted">UPI is not set up yet. {portal ? 'Please pay at the clinic.' : 'Add the clinic UPI ID in Settings.'}</p>;
  }
  if (upi.due === 0) {
    return (
      <p className="ok-line">
        <CheckCircle2 size={16} /> Fully paid. Thank you!
      </p>
    );
  }

  const claim = async () => {
    setBusy(true);
    try {
      await api.post(`/portal/bills/${billId}/claim`, { amount: upi.due, reference: ref });
      notify('Thanks! The clinic will confirm your payment shortly.', 'success');
      setRef('');
      onClaimed?.();
    } catch (e) {
      notify(errorText(e), 'error');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="upi">
      <div className="upi-qr" dangerouslySetInnerHTML={{ __html: upi.svg ?? '' }} />
      <div className="upi-side">
        <p className="upi-amount">{rupees(upi.due)}</p>
        <p className="muted">to {upi.payee}. Scan with any UPI app — GPay, PhonePe, Paytm, BHIM.</p>
        <a className="btn btn-gold btn-block" href={upi.uri}>
          <Smartphone size={16} /> Pay with a UPI app
        </a>
        {portal && (
          <div className="upi-claim">
            <input className="input" value={ref} onChange={(e) => setRef(e.target.value)} placeholder="UPI reference / UTR after paying" />
            <button className="btn btn-primary btn-sm" disabled={ref.trim().length < 4 || busy} onClick={claim}>
              I have paid
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
