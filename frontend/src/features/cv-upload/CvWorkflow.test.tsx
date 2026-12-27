import { act, fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { CvWorkflow } from "./CvWorkflow";
import { extractCv, listSavedSearches, loadSavedSearch, loadCurrentProfile, loadSources, ProfileExtraction } from "@/lib/api";

vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/lib/api")>();
  return {
    ...actual,
    extractCv: vi.fn(),
    loadCurrentProfile: vi.fn(),
    loadSources: vi.fn(),
    searchJobs: vi.fn(),
    listSavedSearches: vi.fn(),
    loadSavedSearch: vi.fn(),
  };
});

const extractCvMock = vi.mocked(extractCv);
const loadSourcesMock = vi.mocked(loadSources);
const loadCurrentProfileMock = vi.mocked(loadCurrentProfile);

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((resolver) => {
    resolve = resolver;
  });
  return { promise, resolve };
}

const staleExtraction: ProfileExtraction = {
  document: { filename: "resume-a.pdf", format: "pdf", page_count: 1 },
  profile_id: "22222222-2222-4222-8222-222222222222",
  created_at: "2026-08-21T00:00:00Z",
  updated_at: "2026-08-21T00:00:00Z",
  profile: {
    full_name: null,
    skills: ["Python"],
    job_titles: ["Stale Role"],
    years_experience: 2,
    education: [],
    domain: "Stale Domain",
    preferred_locations: [],
    remote_preference: null,
  },
  evidence: {
    skill_matches: {},
    title_matches: {},
    experience_phrases: [],
    education_lines: [],
    domain_scores: {},
  },
  suggested_search: {
    query: "Stale Role",
    skills: ["Python"],
    location: null,
    remote_only: false,
    sources: [],
  },
};

describe("CvWorkflow extraction requests", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    loadSourcesMock.mockResolvedValue([]);
    loadCurrentProfileMock.mockResolvedValue(null);
  });

  it("does not apply an old extraction after the selected file changes", async () => {
    const pendingExtraction = deferred<ProfileExtraction>();
    extractCvMock.mockReturnValue(pendingExtraction.promise);
    const { container } = render(
      <CvWorkflow
        accessToken="synthetic-access-token"
        sessionKey="synthetic-user"
        userEmail="user@example.test"
        onSignOut={vi.fn()}
      />,
    );
    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;

    fireEvent.change(fileInput, {
      target: { files: [new File(["a"], "resume-a.pdf", { type: "application/pdf" })] },
    });
    fireEvent.click(screen.getByRole("button", { name: /extract skills and profile/i }));
    fireEvent.change(fileInput, {
      target: { files: [new File(["b"], "resume-b.pdf", { type: "application/pdf" })] },
    });

    await act(async () => pendingExtraction.resolve(staleExtraction));

    expect(screen.getByText("resume-b.pdf")).toBeInTheDocument();
    expect(screen.queryByDisplayValue("Stale Role")).not.toBeInTheDocument();
    expect(screen.getByText(/extract a cv to see skills/i)).toBeInTheDocument();
  });
});

it("reopens a saved stack ranking without another search", async () => {
  vi.mocked(listSavedSearches).mockResolvedValue([
    { search_id: "saved", query: "Cloud Engineer", created_at: "2026-08-21T00:00:00Z" },
  ]);
  vi.mocked(loadSavedSearch).mockResolvedValue({
    search_id: "saved", issues: [], missing_date_count: 0,
    jobs: [{
      job_id: "job", source: "Fixture", source_job_id: null,
      title: "Cloud Engineer", company: "Test", description: "", tags: [],
      location: null, workplace_type: null, posted_date: null,
      apply_url: "https://example.test/job",
      match: { stack: "Cloud", score: 90, title_match: 100, matched_skills: ["AWS"] },
    }],
  });
  render(<CvWorkflow accessToken="token" sessionKey="user" userEmail="user@example.test" onSignOut={vi.fn()} />);
  fireEvent.click(screen.getByRole("button", { name: "Load saved searches" }));
  fireEvent.click(await screen.findByRole("button", { name: /cloud engineer/i }));
  expect(await screen.findByText("90/100 search match")).toBeInTheDocument();
  expect(vi.mocked(loadSavedSearch)).toHaveBeenCalledWith("saved", "token");
});
