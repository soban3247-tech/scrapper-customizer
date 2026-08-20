"use client";

import type { Session } from "@supabase/supabase-js";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { CvWorkflow } from "@/features/cv-upload/CvWorkflow";
import { createClient } from "@/lib/supabase/client";

export function WorkspaceShell() {
  const router = useRouter();
  const supabase = createClient();
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(supabase !== null);

  useEffect(() => {
    if (!supabase) return;

    let active = true;
    void supabase.auth.getSession().then(({ data }) => {
      if (!active) return;
      setSession(data.session);
      setLoading(false);
    });
    const { data: listener } = supabase.auth.onAuthStateChange((_event, next) => {
      if (!active) return;
      setSession(next);
      setLoading(false);
      if (!next) router.replace("/auth/sign-in");
    });
    return () => {
      active = false;
      listener.subscription.unsubscribe();
    };
  }, [router, supabase]);

  async function signOut() {
    const supabase = createClient();
    setSession(null);
    if (supabase) await supabase.auth.signOut();
    router.replace("/auth/sign-in");
    router.refresh();
  }

  if (loading) return <main className="loading-shell">Restoring your session...</main>;
  if (!supabase) {
    return (
      <main className="loading-shell">
        Supabase public configuration is required to open the workspace.
      </main>
    );
  }
  if (!session) return <main className="loading-shell">Redirecting to sign in...</main>;

  return (
    <CvWorkflow
      key={session.user.id}
      accessToken={session.access_token}
      sessionKey={session.user.id}
      userEmail={session.user.email ?? "Signed-in user"}
      onSignOut={signOut}
    />
  );
}
