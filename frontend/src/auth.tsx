import { createContext, useCallback, useContext, useEffect, useState } from 'react';
import type { ReactNode } from 'react';
import { api } from './api';
import type { Me, Settings } from './types';

interface AuthState {
  me: Me | null;
  loading: boolean;
  settings: Settings | null;
  setMe: (me: Me | null) => void;
  refreshSettings: () => void;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthState>({
  me: null,
  loading: true,
  settings: null,
  setMe: () => {},
  refreshSettings: () => {},
  logout: async () => {},
});

// eslint-disable-next-line react-refresh/only-export-components
export const useAuth = () => useContext(AuthContext);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get<Me>('/auth/me')
      .then(setMe)
      .catch(() => setMe(null))
      .finally(() => setLoading(false));
    const onSignedOut = () => setMe(null);
    window.addEventListener('chatty:signed-out', onSignedOut);
    return () => window.removeEventListener('chatty:signed-out', onSignedOut);
  }, []);

  const refreshSettings = useCallback(() => {
    api.get<Settings>('/settings').then(setSettings).catch(() => {});
  }, []);

  useEffect(() => {
    if (me) refreshSettings();
  }, [me, refreshSettings]);

  const logout = useCallback(async () => {
    await api.post('/auth/logout').catch(() => {});
    setMe(null);
  }, []);

  return (
    <AuthContext.Provider value={{ me, loading, settings, setMe, refreshSettings, logout }}>{children}</AuthContext.Provider>
  );
}
