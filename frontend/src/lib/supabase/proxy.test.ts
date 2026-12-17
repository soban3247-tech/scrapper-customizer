// @vitest-environment node

import { createServerClient } from "@supabase/ssr";
import { NextRequest } from "next/server";
import { afterEach, describe, expect, it, vi } from "vitest";

import { updateSession } from "./proxy";

vi.mock("@supabase/ssr", () => ({ createServerClient: vi.fn() }));

const createServerClientMock = vi.mocked(createServerClient);

afterEach(() => {
  vi.unstubAllEnvs();
  vi.clearAllMocks();
});

function configure() {
  vi.stubEnv("NEXT_PUBLIC_SUPABASE_URL", "https://synthetic.supabase.test");
  vi.stubEnv("NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY", "synthetic-publishable-key");
}

describe("Supabase proxy", () => {
  it("redirects an unauthenticated workspace request to sign in", async () => {
    configure();
    createServerClientMock.mockReturnValue({
      auth: { getUser: vi.fn().mockResolvedValue({ data: { user: null } }) },
    } as never);

    const response = await updateSession(
      new NextRequest("http://localhost/workspace"),
    );

    expect(response.status).toBe(307);
    expect(response.headers.get("location")).toContain("/auth/sign-in");
  });

  it("returns refreshed auth cookies for an authenticated request", async () => {
    configure();
    createServerClientMock.mockImplementation((_url, _key, options) => ({
      auth: {
        getUser: vi.fn().mockImplementation(async () => {
          const cookies = options.cookies as {
            setAll?: (values: Array<{
              name: string;
              value: string;
              options: { httpOnly: boolean };
            }>) => void;
          };
          cookies.setAll?.([
            { name: "sb-refresh", value: "rotated", options: { httpOnly: true } },
          ]);
          return { data: { user: { id: "user-a" } } };
        }),
      },
    }) as never);

    const response = await updateSession(
      new NextRequest("http://localhost/workspace"),
    );

    expect(response.status).toBe(200);
    expect(response.cookies.get("sb-refresh")?.value).toBe("rotated");
  });
});
