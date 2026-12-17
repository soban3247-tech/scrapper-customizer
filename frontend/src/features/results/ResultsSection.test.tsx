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
