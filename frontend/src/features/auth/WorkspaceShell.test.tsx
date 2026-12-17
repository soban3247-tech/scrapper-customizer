import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { Session } from "@supabase/supabase-js";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { WorkspaceShell } from "./WorkspaceShell";
import { createClient } from "@/lib/supabase/client";

const replace = vi.fn();
const refresh = vi.fn();
const router = { replace, refresh };
vi.mock("next/navigation", () => ({
  useRouter: () => router,
}));

vi.mock("@/lib/supabase/client", () => ({ createClient: vi.fn() }));
vi.mock("@/features/cv-upload/CvWorkflow", () => ({
  CvWorkflow: ({ accessToken, sessionKey, userEmail, onSignOut }: {
    accessToken: string;
    sessionKey: string;
    userEmail: string;
    onSignOut: () => Promise<void>;
  }) => (
    <div>
      <span>{`${sessionKey}:${accessToken}:${userEmail}`}</span>
      <button onClick={() => void onSignOut()}>Synthetic sign out</button>
    </div>
  ),
}));

const createClientMock = vi.mocked(createClient);

function session(userId: string, token: string): Session {
  return {
    access_token: token,
    token_type: "bearer",
    expires_in: 3600,
    expires_at: 9999999999,
    refresh_token: "synthetic-refresh",
    user: {
      id: userId,
      email: `${userId}@example.test`,
      app_metadata: {},
      user_metadata: {},
      aud: "authenticated",
      created_at: "2026-08-21T00:00:00Z",
    },
  };
}

describe("WorkspaceShell session lifecycle", () => {
  let authListener: (event: string, session: Session | null) => void;
  const signOut = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    const restored = session("user-a", "token-a");
    createClientMock.mockReturnValue({
      auth: {
        getSession: vi.fn().mockResolvedValue({ data: { session: restored } }),
        onAuthStateChange: vi.fn((listener) => {
          authListener = listener;
          return { data: { subscription: { unsubscribe: vi.fn() } } };
        }),
        signOut,
      },
    } as never);
  });

  it("restores a session and applies token refreshes", async () => {
    render(<WorkspaceShell />);

    expect(await screen.findByText(/user-a:token-a/)).toBeInTheDocument();
    act(() => authListener("TOKEN_REFRESHED", session("user-a", "token-b")));
    expect(await screen.findByText(/user-a:token-b/)).toBeInTheDocument();
  });

  it("clears the session immediately and redirects on sign-out", async () => {
    render(<WorkspaceShell />);
    const button = await screen.findByRole("button", { name: /synthetic sign out/i });
    await act(async () => {
      fireEvent.click(button);
      await Promise.resolve();
    });

    await waitFor(() => expect(signOut).toHaveBeenCalledOnce());
    expect(replace).toHaveBeenCalledWith("/auth/sign-in");
    await waitFor(() =>
      expect(screen.queryByText(/user-a:token-a/)).not.toBeInTheDocument(),
    );
  });
});
