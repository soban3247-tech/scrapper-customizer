"use client";

import { AlertCircle, ArrowUpRight, Download } from "lucide-react";

import { GroupCvEditor } from "@/features/cv-customizer/GroupCvEditor";
import type { JobSearchResponse } from "@/lib/api";
import { downloadJobsCsv } from "./csv-export";

export function ResultsSection({ results, accessToken }: { results: JobSearchResponse; accessToken?: string }) {
  const groups = new Map<string, JobSearchResponse["jobs"]>();
  for (const job of results.jobs) {
    const stack = job.match?.stack ?? "Other";
    const jobs = groups.get(stack) ?? [];
    jobs.push(job);
    groups.set(stack, jobs);
  }

  return (
    <section className="results-section">
      <div className="results-heading">
        <div>
          <p className="eyebrow">Jobs by stack</p>
          <h2>{results.jobs.length} jobs found</h2>
          {!!results.queries?.length && <p>Searched {results.queries.join(", ")}</p>}
        </div>
        <div className="results-actions">
          <span>{results.issues.length} source notices</span>
          {results.jobs.length > 0 && (
            <button
              className="export-button"
              type="button"
              onClick={() => downloadJobsCsv(results.jobs, results.search_id)}
            >
              <Download size={15} /> Export links as CSV
            </button>
          )}
        </div>
      </div>
      {results.issues.map((issue) => (
        <div className="notice" key={`${issue.source_id}-${issue.message}`}>
          <AlertCircle size={16} />
          <strong>{issue.source_id}:</strong> {issue.message}
        </div>
      ))}
      {results.jobs.length === 0 ? (
        <div className="panel empty-results">
          No jobs matched this search. Adjust the date, title, or sources.
        </div>
      ) : (
        Array.from(groups, ([stack, jobs]) => (
          <section className="stack-group" key={stack}>
            <h3>{stack} <span>({jobs.length})</span></h3>
            {accessToken && (
              <GroupCvEditor key={results.search_id} searchId={results.search_id}
                stack={stack} accessToken={accessToken} />
            )}
            <div className="job-list">
              {jobs.map((job) => (
                <article className="job-row" key={job.job_id}>
                  <div className="company-mark">
                    {job.company.slice(0, 2).toUpperCase()}
                  </div>
                  <div className="job-main">
                    <h4>{job.title}</h4>
                    <p>{job.company} · {job.location || "Location not provided"}</p>
                    {job.match && (
                      <p className="match-detail">
                        <strong>{job.match.score}/100 search match</strong>
                        {" · "}Title overlap {job.match.title_match}%
                        {job.match.matched_skills.length > 0 &&
                          ` · Matched skills: ${job.match.matched_skills.join(", ")}`}
                      </p>
                    )}
                    <div className="job-meta">
                      <span>{job.source}</span>
                      {job.posted_date && <span>{job.posted_date}</span>}
                      {job.workplace_type && <span>{job.workplace_type}</span>}
                    </div>
                  </div>
                  <a
                    className="icon-link"
                    href={job.apply_url}
                    target="_blank"
                    rel="noreferrer"
                    aria-label={`Apply for ${job.title} at ${job.company}`}
                    title="Open job posting"
                  >
                    <ArrowUpRight size={19} />
                  </a>
                </article>
              ))}
            </div>
          </section>
        ))
      )}
    </section>
  );
}
