"use client";

import type { Session, SupabaseClient } from "@supabase/supabase-js";
import { ArrowLeft, LockKeyhole, UserRound } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { FormEvent, useEffect, useState } from "react";

import { loadCurrentProfile, type CurrentProfile } from "@/lib/api";
import { createClient } from "@/lib/supabase/client";

export function ProfilePage() {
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
      if (!data.session) router.replace("/auth/sign-in?next=/profile");
    });
    const { data: listener } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      if (!active) return;
      setSession(nextSession);
      setLoading(false);
      if (!nextSession) router.replace("/auth/sign-in?next=/profile");
    });
    return () => {
      active = false;
      listener.subscription.unsubscribe();
    };
  }, [router, supabase]);

  if (loading) return <main className="loading-shell">Restoring your session...</main>;
  if (!supabase) {
    return <main className="loading-shell">Supabase public configuration is required to open your profile.</main>;
  }
  if (!session) return <main className="loading-shell">Redirecting to sign in...</main>;

  return <AuthenticatedProfile key={session.user.id} session={session} supabase={supabase} />;
}

function AuthenticatedProfile({ session, supabase }: { session: Session; supabase: SupabaseClient }) {
  const [current, setCurrent] = useState<CurrentProfile | null>(null);
  const [profileLoading, setProfileLoading] = useState(true);
  const [profileError, setProfileError] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmedPassword, setConfirmedPassword] = useState("");
  const [passwordError, setPasswordError] = useState("");
  const [passwordSuccess, setPasswordSuccess] = useState("");
  const [savingPassword, setSavingPassword] = useState(false);

  useEffect(() => {
    let active = true;
    void loadCurrentProfile(session.access_token)
      .then((profile) => {
        if (active) setCurrent(profile);
      })
      .catch((error) => {
        if (active) setProfileError(error instanceof Error ? error.message : "Your profile could not be loaded.");
      })
      .finally(() => {
        if (active) setProfileLoading(false);
      });
    return () => {
      active = false;
    };
  }, [session.access_token]);

  async function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPasswordError("");
    setPasswordSuccess("");
    if (newPassword.length < 8) {
      setPasswordError("Use at least 8 characters for the new password.");
      return;
    }
    if (newPassword !== confirmedPassword) {
      setPasswordError("The passwords do not match.");
      return;
    }

    setSavingPassword(true);
    const { error } = await supabase.auth.updateUser({ password: newPassword });
    setSavingPassword(false);
    if (error) {
      setPasswordError(error.message);
      return;
    }
    setNewPassword("");
    setConfirmedPassword("");
    setPasswordSuccess("Your password has been updated.");
  }

  return (
    <main>
      <header className="topbar">
        <div className="brand"><UserRound size={21} /><span>Account profile</span></div>
        <div className="api-state"><span>{session.user.email ?? "Signed-in user"}</span></div>
      </header>
      <div className="profile-shell">
        <section className="profile-header">
          <div>
            <p className="eyebrow">Account and CV profile</p>
            <h1>Your profile</h1>
            <p>Review the information saved from your confirmed CV and manage your password.</p>
          </div>
          <Link className="back-link" href="/workspace"><ArrowLeft size={14} /> Back to workspace</Link>
        </section>

        {profileError && <div className="alert">{profileError}</div>}
        <section className="profile-settings-grid">
          <div className="panel">
            <div className="panel-title"><UserRound size={19} /><div><h2>Profile details</h2><p>Saved from your confirmed CV</p></div></div>
            {profileLoading ? (
              <p className="empty-results">Loading profile details...</p>
            ) : !current ? (
              <p className="empty-results">No confirmed CV profile has been saved yet.</p>
            ) : (
              <>
                <dl className="detail-grid">
                  <Detail label="Full name" value={current.profile.full_name} />
                  <Detail label="Career domain" value={current.profile.domain} />
                  <Detail label="Experience" value={current.profile.years_experience == null ? null : `${current.profile.years_experience} years`} />
                  <Detail label="Remote preference" value={formatPreference(current.profile.remote_preference)} />
                  <Detail label="Job titles" value={current.profile.job_titles} fullWidth />
                  <Detail label="Skills" value={current.profile.skills} fullWidth />
                  <Detail label="Education" value={current.profile.education} fullWidth />
                  <Detail label="Preferred locations" value={current.profile.preferred_locations} fullWidth />
                </dl>
                <p className="profile-source">
                  Source: {current.source_filename} ({current.source_format.toUpperCase()})<br />
                  Last updated: {new Date(current.updated_at).toLocaleString()}
                </p>
              </>
            )}
          </div>

          <div className="panel">
            <div className="panel-title"><LockKeyhole size={19} /><div><h2>Change password</h2><p>Use at least 8 characters</p></div></div>
            <form className="password-form" onSubmit={changePassword}>
              <label><span>New password</span><input type="password" autoComplete="new-password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} /></label>
              <label><span>Confirm new password</span><input type="password" autoComplete="new-password" value={confirmedPassword} onChange={(event) => setConfirmedPassword(event.target.value)} /></label>
              {passwordError && <div className="alert">{passwordError}</div>}
              {passwordSuccess && <p className="success-message">{passwordSuccess}</p>}
              <button className="primary-button" type="submit" disabled={savingPassword}>
                {savingPassword ? "Updating password..." : "Update password"}
              </button>
            </form>
          </div>
        </section>
      </div>
    </main>
  );
}

function Detail({ label, value, fullWidth = false }: { label: string; value: string | string[] | null; fullWidth?: boolean }) {
  const displayed = Array.isArray(value) ? value.join(", ") : value;
  return (
    <div className={`detail-item ${fullWidth ? "full-width" : ""}`}>
      <dt>{label}</dt>
      <dd>{displayed || "Not provided"}</dd>
    </div>
  );
}

function formatPreference(preference: boolean | null): string | null {
  if (preference === null) return null;
  return preference ? "Remote preferred" : "On-site or hybrid preferred";
}
