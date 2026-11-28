import { useApi } from '../../hooks';
import type { Bill } from '../../types';
import { day, rupees } from '../../lib/format';
import { Empty, Skeleton, Status } from '../../ui/kit';
import { UpiCard } from '../../ui/UpiCard';

export default function PatientBills() {
  const { data, reload } = useApi<Bill[]>('/portal/bills');
  if (!data) return <Skeleton lines={5} />;
  const due = data.reduce((s, b) => s + b.due, 0);
  return (
    <div className="pstack">
      <h1>Payments</h1>
      <div className="pcard pcard-navy">
        <p className="eyebrow">To pay</p>
        <h2>{rupees(due)}</h2>
      </div>
      {data.length ? (
        data.map((b) => (
          <section key={b.id} className="pcard">
            <div className="row-between">
              <strong>{day(b.created_at)}</strong>
              <Status value={b.status} />
            </div>
            <ul className="bill-items">
              {b.items.map((i, k) => (
                <li key={k}>
                  <span>{i.label}</span>
                  <span>{rupees(i.amount)}</span>
                </li>
              ))}
            </ul>
            <p className="muted small">
              Paid {rupees(b.paid)}
              {b.claimed ? ` · ${rupees(b.claimed)} waiting for the clinic to confirm` : ''}
            </p>
            {b.due > 0 && !b.claimed && <UpiCard billId={b.id} portal onClaimed={reload} />}
          </section>
        ))
      ) : (
        <Empty title="No bills">Nothing to pay.</Empty>
      )}
    </div>
  );
}
