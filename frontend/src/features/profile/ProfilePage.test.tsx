import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { Session } from "@supabase/supabase-js";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ProfilePage } from "./ProfilePage";
import { loadCurrentProfile } from "@/lib/api";
import { createClient } from "@/lib/supabase/client";

const replace = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ replace }) }));
vi.mock("@/lib/supabase/client", () => ({ createClient: vi.fn() }));
vi.mock("@/lib/api", () => ({ loadCurrentProfile: vi.fn() }));

const createClientMock = vi.mocked(createClient);
const loadCurrentProfileMock = vi.mocked(loadCurrentProfile);
const updateUser = vi.fn();

const restoredSession: Session = {
  access_token: "synthetic-access-token",
  token_type: "bearer",
  expires_in: 3600,
  expires_at: 9999999999,
  refresh_token: "synthetic-refresh-token",
  user: {
    id: "00000000-0000-4000-8000-000000000001",
    email: "engineer@example.test",
    app_metadata: {},
    user_metadata: {},
    aud: "authenticated",
    created_at: "2026-08-21T00:00:00Z",
  },
};

describe("ProfilePage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    updateUser.mockResolvedValue({ error: null });
    createClientMock.mockReturnValue({
      auth: {
        getSession: vi.fn().mockResolvedValue({ data: { session: restoredSession } }),
        onAuthStateChange: vi.fn(() => ({ data: { subscription: { unsubscribe: vi.fn() } } })),
        updateUser,
      },
    } as never);
    loadCurrentProfileMock.mockResolvedValue({
      profile_id: "profile-1",
      source_filename: "synthetic-cv.docx",
      source_format: "docx",
      created_at: "2026-08-20T00:00:00Z",
      updated_at: "2026-08-21T00:00:00Z",
      profile: {
        full_name: "Synthetic Engineer",
        skills: ["Python", "FastAPI"],
        job_titles: ["Backend Engineer"],
        years_experience: 4,
        education: ["Synthetic University"],
        domain: "Software Engineering",
        preferred_locations: ["Remote"],
        remote_preference: true,
      },
    });
  });

  it("loads and displays the authenticated user's confirmed profile", async () => {
    render(<ProfilePage />);

    expect(await screen.findByText("Synthetic Engineer")).toBeInTheDocument();
    expect(screen.getByText("Python, FastAPI")).toBeInTheDocument();
    expect(screen.getByText(/synthetic-cv\.docx/)).toBeInTheDocument();
    expect(loadCurrentProfileMock).toHaveBeenCalledWith("synthetic-access-token");
  });

  it("validates and updates the signed-in user's password", async () => {
    render(<ProfilePage />);
    await screen.findByText("Synthetic Engineer");

    fireEvent.change(screen.getByLabelText("New password"), { target: { value: "new-secure-password" } });
    fireEvent.change(screen.getByLabelText("Confirm new password"), { target: { value: "new-secure-password" } });
    fireEvent.click(screen.getByRole("button", { name: "Update password" }));

    await waitFor(() => expect(updateUser).toHaveBeenCalledWith({ password: "new-secure-password" }));
    expect(await screen.findByText("Your password has been updated.")).toBeInTheDocument();
  });

  it("does not submit mismatched passwords", async () => {
    render(<ProfilePage />);
    await screen.findByText("Synthetic Engineer");

    fireEvent.change(screen.getByLabelText("New password"), { target: { value: "new-secure-password" } });
    fireEvent.change(screen.getByLabelText("Confirm new password"), { target: { value: "different-password" } });
    fireEvent.click(screen.getByRole("button", { name: "Update password" }));

    expect(await screen.findByText("The passwords do not match.")).toBeInTheDocument();
    expect(updateUser).not.toHaveBeenCalled();
  });
});
