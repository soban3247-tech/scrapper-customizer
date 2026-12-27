import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ResultsSection } from "./ResultsSection";
import { downloadJobsCsv } from "./csv-export";

vi.mock("./csv-export", () => ({ downloadJobsCsv: vi.fn() }));
const downloadJobsCsvMock = vi.mocked(downloadJobsCsv);

describe("ResultsSection CSV export", () => {
  it("downloads all displayed jobs for the current search", () => {
    const jobs = [{
      job_id: "job-1",
      source: "Lever",
      source_job_id: null,
      title: "Engineer",
      company: "Synthetic Company",
      location: null,
      workplace_type: null,
      posted_date: null,
      apply_url: "https://example.test/jobs/1",
      description: "Synthetic description",
      tags: [],
    }];
    render(<ResultsSection results={{ search_id: "search-1", jobs, issues: [], missing_date_count: 0 }} />);

    fireEvent.click(screen.getByRole("button", { name: "Export links as CSV" }));
    expect(downloadJobsCsvMock).toHaveBeenCalledWith(jobs, "search-1");
  });
});

it("shows one heading per stack, scores, evidence and application links", () => {
  const jobs = ["AI + Cloud", "AI + Cloud", "Cloud"].map((stack, index) => ({
    job_id: String(index), title: `Role ${index}`, company: "Example",
    source: "Lever", source_job_id: null, location: null, workplace_type: null,
    posted_date: null, description: "", tags: [], apply_url: `https://example.test/${index}`,
    match: { stack, score: 95 - index, title_match: 100, matched_skills: ["AWS"] },
  }));
  render(<ResultsSection results={{ search_id: "run", jobs, issues: [], missing_date_count: 0 }} />);
  expect(screen.getAllByRole("heading", { level: 3 }).map(item => item.textContent))
    .toEqual(["AI + Cloud (2)", "Cloud (1)"]);
  expect(screen.getByText("95/100 search match")).toBeInTheDocument();
  expect(screen.getAllByText(/Matched skills: AWS/)).toHaveLength(3);
  expect(screen.getByRole("link", { name: "Apply for Role 0 at Example" }))
    .toHaveAttribute("href", jobs[0].apply_url);
});
