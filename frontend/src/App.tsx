import { Suspense, lazy } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { useAuth } from './auth';
import { PatientShell, StaffShell } from './ui/Shell';
import { Spinner, ToothGlyph } from './ui/kit';
import Login from './views/Login';
import Activate from './views/Activate';
import Today from './views/staff/Today';
import Patients from './views/staff/Patients';
import PatientPage from './views/staff/PatientPage';
import Record from './views/staff/Record';
import Schedule from './views/staff/Schedule';
import Billing from './views/staff/Billing';
import Lab from './views/staff/Lab';
import ImportNotes from './views/staff/ImportNotes';
import Shade from './views/staff/Shade';
import SettingsPage from './views/staff/SettingsPage';
import PatientHome from './views/patient/PatientHome';
import PatientVisits from './views/patient/PatientVisits';
import PatientFiles from './views/patient/PatientFiles';
import PatientBills from './views/patient/PatientBills';
import PatientHistory from './views/patient/PatientHistory';

const Scan3D = lazy(() => import('./views/staff/Scan3D'));

function Splash() {
  return (
    <div className="splash">
      <span className="brand-mark big">
        <ToothGlyph size={34} />
      </span>
      <Spinner />
    </div>
  );
}

export default function App() {
  const { me, loading } = useAuth();
  if (loading) return <Splash />;

  if (!me) {
    return (
      <Routes>
        <Route path="/activate" element={<Activate />} />
        <Route path="*" element={<Login />} />
      </Routes>
    );
  }

  if (me.role === 'patient') {
    return (
      <Routes>
        <Route element={<PatientShell />}>
          <Route index element={<PatientHome />} />
          <Route path="visits" element={<PatientVisits />} />
          <Route path="files" element={<PatientFiles />} />
          <Route path="bills" element={<PatientBills />} />
          <Route path="history" element={<PatientHistory />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    );
  }

  return (
    <Routes>
      <Route element={<StaffShell />}>
        <Route index element={<Today />} />
        <Route path="patients" element={<Patients />} />
        <Route path="patients/:id" element={<PatientPage />} />
        {me.role === 'doctor' && <Route path="record" element={<Record />} />}
        <Route path="schedule" element={<Schedule />} />
        <Route path="billing" element={<Billing />} />
        <Route path="lab" element={<Lab />} />
        <Route path="import" element={<ImportNotes />} />
        <Route
          path="scan"
          element={
            <Suspense fallback={<Spinner label="Loading 3D tools…" />}>
              <Scan3D />
            </Suspense>
          }
        />
        <Route path="shade" element={<Shade />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
