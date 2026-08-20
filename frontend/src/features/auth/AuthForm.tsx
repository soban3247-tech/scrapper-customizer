"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { FormEvent, useState } from "react";

import { createClient } from "@/lib/supabase/client";

export function AuthForm({ mode }: { mode: "sign-in" | "sign-up" }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    const supabase = createClient();
    if (!supabase) {
      setError("Supabase public configuration is missing.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      if (mode === "sign-up") {
        const { error: authError } = await supabase.auth.signUp({
          email,
          password,
          options: {
            emailRedirectTo: `${window.location.origin}/auth/callback?next=/workspace`,
          },
        });
        if (authError) throw authError;
        router.push("/auth/verify");
      } else {
        const { error: authError } = await supabase.auth.signInWithPassword({
          email,
          password,
        });
        if (authError) throw authError;
        const next = searchParams.get("next");
        router.replace(
          next?.startsWith("/") && !next.startsWith("//")
            ? next
            : "/workspace",
        );
        router.refresh();
      }
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Authentication failed.",
      );
    } finally {
      setBusy(false);
    }
  }

  const signingUp = mode === "sign-up";
  return (
    <main className="auth-shell">
      <form className="auth-card" onSubmit={submit}>
        <p className="eyebrow">JobFit Workspace</p>
        <h1>{signingUp ? "Create your account" : "Welcome back"}</h1>
        <p>
          {signingUp
            ? "Use an email address you can verify."
            : "Sign in to access your saved profile and searches."}
        </p>
        {error && <div className="alert">{error}</div>}
        <label>
          <span>Email</span>
          <input
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </label>
        <label>
          <span>Password</span>
          <input
            type="password"
            autoComplete={signingUp ? "new-password" : "current-password"}
            minLength={8}
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>
        <button className="primary-button" disabled={busy} type="submit">
          {busy ? "Please wait..." : signingUp ? "Create account" : "Sign in"}
        </button>
        <p>
          {signingUp ? "Already registered? " : "Need an account? "}
          <Link href={signingUp ? "/auth/sign-in" : "/auth/sign-up"}>
            {signingUp ? "Sign in" : "Sign up"}
          </Link>
        </p>
      </form>
    </main>
  );
}
