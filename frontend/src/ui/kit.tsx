import { useEffect } from 'react';
import type { ReactNode } from 'react';
import { AlertTriangle, Loader2, X } from 'lucide-react';
import type { Alert } from '../types';
import { initials } from '../lib/format';

export function ToothGlyph({ size = 22, className }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className={className} aria-hidden>
      <path
        d="M7.2 3.2c-2.6 0-4.2 2.1-4.2 4.8 0 2.4 1 3.9 1.6 5.6.7 2 .9 4.4 1.6 6.1.4 1 1.1 1.5 1.8 1.5 1.2 0 1.6-1.3 1.9-2.8.3-1.6.6-3.6 2.1-3.6s1.8 2 2.1 3.6c.3 1.5.7 2.8 1.9 2.8.7 0 1.4-.5 1.8-1.5.7-1.7.9-4.1 1.6-6.1.6-1.7 1.6-3.2 1.6-5.6 0-2.7-1.6-4.8-4.2-4.8-1.9 0-2.9 1-4.8 1s-2.9-1-4.8-1z"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <span className="spinner-row">
      <Loader2 size={16} className="spin" /> {label}
    </span>
  );
}

export function Empty({ icon, title, children }: { icon?: ReactNode; title: string; children?: ReactNode }) {
  return (
    <div className="empty">
      {icon && <div className="empty-icon">{icon}</div>}
      <p className="empty-title">{title}</p>
      {children && <div className="empty-body">{children}</div>}
    </div>
  );
}

export function Avatar({ name, size = 38, tone }: { name: string; size?: number; tone?: string }) {
  const hue = [...name].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
  return (
    <span
      className="avatar"
      style={{ width: size, height: size, fontSize: size * 0.38, background: tone ?? `hsl(${hue} 55% 92%)`, color: `hsl(${hue} 45% 32%)` }}
    >
      {initials(name) || '?'}
    </span>
  );
}

export function AlertChips({ alerts, max = 4 }: { alerts: Alert[]; max?: number }) {
  if (!alerts?.length) return null;
  const sorted = [...alerts].sort((a, b) => rank(a.severity) - rank(b.severity));
  return (
    <span className="chips">
      {sorted.slice(0, max).map((a) => (
        <span key={a.label} className={`chip chip-${a.severity}`} title={a.label}>
          {a.severity === 'high' && <AlertTriangle size={12} />} {a.label}
        </span>
      ))}
      {sorted.length > max && <span className="chip">+{sorted.length - max}</span>}
    </span>
  );
}
const rank = (s: string) => (s === 'high' ? 0 : s === 'medium' ? 1 : 2);

export function Modal({
  open,
  onClose,
  title,
  children,
  footer,
  wide,
}: {
  open: boolean;
  onClose: () => void;
  title: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  wide?: boolean;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);
  if (!open) return null;
  return (
    <div className="modal-root" role="dialog" aria-modal="true">
      <div className="scrim" onClick={onClose} />
      <div className={`modal ${wide ? 'modal-wide' : ''}`}>
        <div className="modal-head">
          <h3>{title}</h3>
          <button className="icon-btn" onClick={onClose} aria-label="Close">
            <X size={18} />
          </button>
        </div>
        <div className="modal-body">{children}</div>
        {footer && <div className="modal-foot">{footer}</div>}
      </div>
    </div>
  );
}

export function Field({ label, hint, children }: { label: string; hint?: ReactNode; children: ReactNode }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

export function Tabs<T extends string>({
  value,
  onChange,
  tabs,
}: {
  value: T;
  onChange: (v: T) => void;
  tabs: { id: T; label: string; count?: number }[];
}) {
  return (
    <div className="tabs" role="tablist">
      {tabs.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} className="tab" data-active={value === t.id} onClick={() => onChange(t.id)}>
          {t.label}
          {t.count ? <span className="tab-count">{t.count}</span> : null}
        </button>
      ))}
    </div>
  );
}

const STATUS_TONES: Record<string, string> = {
  booked: 'blue',
  requested: 'gold',
  arrived: 'violet',
  done: 'green',
  cancelled: 'grey',
  no_show: 'red',
  sent: 'blue',
  received: 'violet',
  fitted: 'green',
  redo: 'red',
  open: 'gold',
  paid: 'green',
  partial: 'gold',
  due: 'red',
  claimed: 'gold',
  confirmed: 'green',
  rejected: 'red',
  queued: 'grey',
  processing: 'blue',
  review: 'gold',
  failed: 'red',
  skipped: 'grey',
};

export function Status({ value }: { value: string }) {
  return <span className={`badge badge-${STATUS_TONES[value] ?? 'grey'}`}>{value.replace('_', ' ')}</span>;
}

export function Stat({ label, value, note, tone }: { label: string; value: ReactNode; note?: ReactNode; tone?: string }) {
  return (
    <div className={`stat ${tone ? `stat-${tone}` : ''}`}>
      <span className="stat-label">{label}</span>
      <span className="stat-value">{value}</span>
      {note && <span className="stat-note">{note}</span>}
    </div>
  );
}

export function PageHead({ eyebrow, title, actions, children }: { eyebrow?: ReactNode; title: ReactNode; actions?: ReactNode; children?: ReactNode }) {
  return (
    <header className="page-head">
      <div>
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
        <h1>{title}</h1>
        {children}
      </div>
      {actions && <div className="page-actions">{actions}</div>}
    </header>
  );
}

export function Skeleton({ lines = 3 }: { lines?: number }) {
  return (
    <div className="skeleton">
      {Array.from({ length: lines }).map((_, i) => (
        <span key={i} style={{ width: `${90 - i * 12}%` }} />
      ))}
    </div>
  );
}
