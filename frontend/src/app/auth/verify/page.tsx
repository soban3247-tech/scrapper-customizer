import Link from "next/link";

export default function VerifyPage() {
  return (
    <main className="auth-shell">
      <section className="auth-card">
        <p className="eyebrow">Email verification</p>
        <h1>Check your inbox</h1>
        <p>Open the verification link before signing in to your workspace.</p>
        <Link className="primary-button" href="/auth/sign-in">
          Return to sign in
        </Link>
      </section>
    </main>
  );
}
