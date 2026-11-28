import { useEffect, useState } from 'react';
import type { ComponentType } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  Box,
  CalendarDays,
  ClipboardList,
  FlaskConical,
  Home,
  IndianRupee,
  LogOut,
  Menu,
  Mic,
  Palette,
  ScanText,
  Search,
  Settings,
  Stethoscope,
  Sun,
  Users,
  WalletCards,
  X,
} from 'lucide-react';
import { api } from '../api';
import { useAuth } from '../auth';
import { useDebounced } from '../hooks';
import type { Patient } from '../types';
import { Avatar, ToothGlyph } from './kit';

interface NavItem {
  to: string;
  label: string;
  icon: ComponentType<{ size?: number }>;
  doctorOnly?: boolean;
  end?: boolean;
}

const STAFF_NAV: NavItem[] = [
  { to: '/', label: 'Today', icon: Sun, end: true },
  { to: '/patients', label: 'Patients', icon: Users },
  { to: '/record', label: 'Dictate', icon: Mic, doctorOnly: true },
  { to: '/schedule', label: 'Schedule', icon: CalendarDays },
  { to: '/billing', label: 'Billing', icon: IndianRupee },
  { to: '/lab', label: 'Lab work', icon: FlaskConical },
  { to: '/import', label: 'Digitise old notes', icon: ScanText },
  { to: '/scan', label: '3D scan', icon: Box },
  { to: '/shade', label: 'Shade match', icon: Palette },
  { to: '/settings', label: 'Settings', icon: Settings },
];

function Brand() {
  const { settings } = useAuth();
  return (
    <Link to="/" className="brand">
      <span className="brand-mark">
        <ToothGlyph size={20} />
      </span>
      <span className="brand-text">
        <span className="brand-name">{settings?.clinic_name ?? 'Chatty'}</span>
        <span className="brand-sub">Chatty clinic</span>
      </span>
    </Link>
  );
}

function CommandPalette({ open, onClose }: { open: boolean; onClose: () => void }) {
  const navigate = useNavigate();
  const [q, setQ] = useState('');
  const [items, setItems] = useState<Patient[]>([]);
  const term = useDebounced(q, 150);
  const { me } = useAuth();

  useEffect(() => {
    if (!open) return;
    api.get<{ items: Patient[] }>(`/patients?limit=6&q=${encodeURIComponent(term)}`).then((r) => setItems(r.items)).catch(() => {});
  }, [term, open]);

  if (!open) return null;
  const go = (to: string) => {
    navigate(to);
    setQ('');
    onClose();
  };
  const actions = STAFF_NAV.filter((n) => !n.doctorOnly || me?.role === 'doctor').filter((n) => n.label.toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="modal-root">
      <div className="scrim" onClick={onClose} />
      <div className="palette">
        <div className="search-field">
          <Search size={16} />
          <input
            autoFocus
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Find a patient or jump to a page…"
            onKeyDown={(e) => {
              if (e.key === 'Escape') onClose();
              if (e.key === 'Enter' && items[0]) go(`/patients/${items[0].id}`);
            }}
          />
        </div>
        <div className="palette-list">
          {items.map((p) => (
            <button key={p.id} className="palette-item" onClick={() => go(`/patients/${p.id}`)}>
              <Avatar name={p.name} size={26} /> {p.name}
              <span className="muted">{p.phone}</span>
            </button>
          ))}
          {actions.map((a) => (
            <button key={a.to} className="palette-item" onClick={() => go(a.to)}>
              <a.icon size={16} /> {a.label}
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}

export function StaffShell() {
  const { me, logout } = useAuth();
  const location = useLocation();
  const [palette, setPalette] = useState(false);
  const [more, setMore] = useState(false);
  const nav = STAFF_NAV.filter((n) => !n.doctorOnly || me?.role === 'doctor');

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setPalette((p) => !p);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const patientMatch = location.pathname.match(/^\/patients\/([0-9a-f-]{36})/);
  const dictateHref = patientMatch ? `/record?patient=${patientMatch[1]}` : '/record';

  return (
    <div className="shell">
      <aside className="sidebar">
        <Brand />
        <button className="search-trigger" onClick={() => setPalette(true)}>
          <Search size={15} /> Search <kbd>Ctrl K</kbd>
        </button>
        <nav className="side-nav">
          {nav.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.end} className="side-link">
              <n.icon size={18} /> <span>{n.label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="side-user">
          <Avatar name={me?.name ?? '?'} size={34} />
          <div className="side-user-text">
            <strong>{me?.name}</strong>
            <span className="muted">{me?.role}</span>
          </div>
          <button className="icon-btn" onClick={logout} aria-label="Sign out" title="Sign out">
            <LogOut size={16} />
          </button>
        </div>
      </aside>

      <header className="topbar">
        <Brand />
        <button className="icon-btn" onClick={() => setPalette(true)} aria-label="Search">
          <Search size={18} />
        </button>
      </header>

      <main className="main">
        <Outlet />
      </main>

      {me?.role === 'doctor' && !location.pathname.startsWith('/record') && (
        <Link to={dictateHref} className="fab" aria-label="Dictate a note">
          <Mic size={24} />
          <span>Dictate</span>
        </Link>
      )}

      <nav className="bottom-nav">
        <NavLink to="/" end className="bottom-link">
          <Sun size={20} />
          <span>Today</span>
        </NavLink>
        <NavLink to="/patients" className="bottom-link">
          <Users size={20} />
          <span>Patients</span>
        </NavLink>
        {me?.role === 'doctor' ? (
          <NavLink to={dictateHref} className="bottom-mic" aria-label="Dictate">
            <Mic size={26} />
          </NavLink>
        ) : (
          <NavLink to="/billing" className="bottom-link">
            <WalletCards size={20} />
            <span>Billing</span>
          </NavLink>
        )}
        <NavLink to="/schedule" className="bottom-link">
          <CalendarDays size={20} />
          <span>Schedule</span>
        </NavLink>
        <button className="bottom-link" onClick={() => setMore(true)}>
          <Menu size={20} />
          <span>More</span>
        </button>
      </nav>

      {more && (
        <div className="modal-root">
          <div className="scrim" onClick={() => setMore(false)} />
          <div className="sheet-menu">
            <div className="sheet-menu-head">
              <strong>{me?.name}</strong>
              <button className="icon-btn" onClick={() => setMore(false)} aria-label="Close">
                <X size={18} />
              </button>
            </div>
            {nav.map((n) => (
              <NavLink key={n.to} to={n.to} end={n.end} className="side-link" onClick={() => setMore(false)}>
                <n.icon size={18} /> <span>{n.label}</span>
              </NavLink>
            ))}
            <button className="side-link" onClick={logout}>
              <LogOut size={18} /> <span>Sign out</span>
            </button>
          </div>
        </div>
      )}
      <CommandPalette open={palette} onClose={() => setPalette(false)} />
    </div>
  );
}

const PATIENT_NAV: NavItem[] = [
  { to: '/', label: 'Home', icon: Home, end: true },
  { to: '/visits', label: 'My visits', icon: Stethoscope },
  { to: '/files', label: 'Reports', icon: ClipboardList },
  { to: '/bills', label: 'Payments', icon: IndianRupee },
];

export function PatientShell() {
  const { logout } = useAuth();
  return (
    <div className="pshell">
      <header className="ptopbar">
        <Brand />
        <button className="icon-btn" onClick={logout} aria-label="Sign out" title="Sign out">
          <LogOut size={18} />
        </button>
      </header>
      <main className="pmain">
        <Outlet />
      </main>
      <nav className="bottom-nav patient">
        {PATIENT_NAV.map((n) => (
          <NavLink key={n.to} to={n.to} end={n.end} className="bottom-link">
            <n.icon size={20} />
            <span>{n.label}</span>
          </NavLink>
        ))}
      </nav>
    </div>
  );
}
