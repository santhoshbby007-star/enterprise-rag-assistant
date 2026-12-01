import { useCallback, useEffect, useState } from "react";
import { Loader2, ShieldCheck } from "lucide-react";

import {
  clearStoredToken,
  getMe,
  getStoredToken,
  setStoredToken,
} from "./api/client";
import { AuthPage } from "./components/AuthPage";
import { Workspace } from "./components/Workspace";
import type { AuthResponse, Organization, User } from "./types/api";

interface SessionState {
  token: string;
  user: User;
  organization: Organization;
}

export function App() {
  const [session, setSession] = useState<SessionState | null>(null);
  const [validating, setValidating] = useState(true);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setValidating(false);
      return;
    }

    let cancelled = false;
    getMe(token)
      .then((me) => {
        if (!cancelled) {
          setSession({
            token,
            user: me.user,
            organization: me.organization,
          });
        }
      })
      .catch(() => {
        if (!cancelled) {
          clearStoredToken();
          setSession(null);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setValidating(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const handleAuthSuccess = useCallback((auth: AuthResponse) => {
    setStoredToken(auth.access_token);
    setSession({
      token: auth.access_token,
      user: auth.user,
      organization: auth.organization,
    });
  }, []);

  const handleSignOut = useCallback(() => {
    clearStoredToken();
    setSession(null);
  }, []);

  if (validating) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center bg-slate-950 text-slate-200">
        <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-2xl bg-indigo-600 text-white shadow-lg shadow-indigo-600/30">
          <ShieldCheck className="h-5 w-5" />
        </div>
        <div className="flex items-center gap-2 text-sm font-medium text-slate-300">
          <Loader2 className="h-4 w-4 animate-spin text-indigo-400" />
          <span>Validating workspace session...</span>
        </div>
      </div>
    );
  }

  if (!session) {
    return <AuthPage onAuthSuccess={handleAuthSuccess} />;
  }

  return (
    <Workspace
      token={session.token}
      user={session.user}
      organization={session.organization}
      onSignOut={handleSignOut}
    />
  );
}

export default App;
