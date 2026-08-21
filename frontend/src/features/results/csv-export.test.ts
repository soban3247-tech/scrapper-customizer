import { describe, expect, it } from "vitest";

import type { Job } from "@/lib/api";
import { buildJobsCsv } from "./csv-export";

function job(overrides: Partial<Job> = {}): Job {
  return {
    job_id: "job-1",
    source: "Greenhouse",
    source_job_id: "source-1",
    title: "Backend Engineer",
    company: "Example, Inc.",
    location: "Remote",
    workplace_type: "remote",
    posted_date: "2026-08-20",
    apply_url: "https://jobs.example.test/1",
    description: "Build APIs\nwith \"care\".",
    tags: ["Python"],
    ...overrides,
  };
}

describe("buildJobsCsv", () => {
  it("uses the required columns and safely escapes CSV content", () => {
    const csv = buildJobsCsv([job()]);

    expect(csv).toBe(
      '"Company name","job title","organization link","platform link","platform name","job description"\r\n' +
      '"Example, Inc.","Backend Engineer","null","https://jobs.example.test/1","Greenhouse","Build APIs\nwith ""care""."',
    );
  });

  it("writes null for missing values and for the unavailable organization link", () => {
    const csv = buildJobsCsv([job({ company: "", apply_url: "", description: "", source: "" })]);
    const dataRow = csv.split("\r\n")[1];

    expect(dataRow).toBe('"null","Backend Engineer","null","null","null","null"');
  });
});
