"use client";

import { AlertCircle, ArrowUpRight, Download } from "lucide-react";

import type { JobSearchResponse } from "@/lib/api";
import { downloadJobsCsv } from "./csv-export";

export function ResultsSection({ results }: { results: JobSearchResponse }) {
  return (
    <section className="results-section">
      <div className="results-heading">
        <div>
          <p className="eyebrow">Normalized results</p>
          <h2>{results.jobs.length} jobs found</h2>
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
          No dated jobs matched this search. Adjust the date, title, or sources.
        </div>
      ) : (
        <div className="job-list">
          {results.jobs.map((job) => (
            <article className="job-row" key={job.job_id}>
              <div className="company-mark">
                {job.company.slice(0, 2).toUpperCase()}
              </div>
              <div className="job-main">
                <h3>{job.title}</h3>
                <p>{job.company} · {job.location || "Location not provided"}</p>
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
                title="Open job posting"
              >
                <ArrowUpRight size={19} />
              </a>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
