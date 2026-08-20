import { afterEach, describe, expect, it, vi } from "vitest";

import { extractCv, formatApiErrorDetail, searchJobs } from "./api";

afterEach(() => vi.unstubAllGlobals());

describe("formatApiErrorDetail", () => {
  it("returns FastAPI string details", () => {
    expect(formatApiErrorDetail("Unsupported CV type")).toBe("Unsupported CV type");
  });

  it("formats structured FastAPI validation details", () => {
    expect(
      formatApiErrorDetail([
        {
          loc: ["body", "source_options", "Greenhouse", "boards"],
          msg: "Input should be a valid list",
          type: "list_type",
        },
      ]),
    ).toBe("source_options → Greenhouse → boards: Input should be a valid list");
  });
});

describe("authenticated API requests", () => {
  it("injects the bearer token without adding it to the request body", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          search_id: "search-id",
          jobs: [],
          issues: [],
          missing_date_count: 0,
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );
    vi.stubGlobal("fetch", fetchMock);

    await searchJobs({ query: "Backend", sources: ["Fixture"] }, "secret-token");

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(new Headers(init.headers).get("Authorization")).toBe(
      "Bearer secret-token",
    );
    expect(init.body).not.toContain("secret-token");
  });

  it("uses a bearer header for multipart CV extraction", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({}), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await extractCv(new File(["synthetic"], "synthetic.pdf"), "access-token");

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = new Headers(init.headers);
    expect(headers.get("Authorization")).toBe("Bearer access-token");
    expect(headers.has("Content-Type")).toBe(false);
  });
});
