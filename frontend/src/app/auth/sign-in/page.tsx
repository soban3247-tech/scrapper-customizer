import { Suspense } from "react";

import { AuthForm } from "@/features/auth/AuthForm";

export default function SignInPage() {
  return (
    <Suspense fallback={<main className="loading-shell">Loading...</main>}>
      <AuthForm mode="sign-in" />
    </Suspense>
  );
}
