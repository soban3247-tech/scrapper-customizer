import type { Job } from "@/lib/api";

export const JOB_CSV_HEADERS = [
  "Company name",
  "job title",
  "organization link",
  "platform link",
  "platform name",
  "job description",
] as const;

export function buildJobsCsv(jobs: Job[]): string {
  const rows = jobs.map((job) => [
    job.company,
    job.title,
    null,
    job.apply_url,
    job.source,
    job.description,
  ]);

  return [JOB_CSV_HEADERS, ...rows]
    .map((row) => row.map(csvCell).join(","))
    .join("\r\n");
}

export function downloadJobsCsv(jobs: Job[], searchId: string): void {
  const blob = new Blob(["\uFEFF", buildJobsCsv(jobs)], { type: "text/csv;charset=utf-8" });
  const objectUrl = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = `job-results-${safeFilenamePart(searchId)}.csv`;
  link.click();
  URL.revokeObjectURL(objectUrl);
}

function csvCell(value: string | null | undefined): string {
  const normalized = value?.trim() || "null";
  return `"${normalized.replaceAll('"', '""')}"`;
}

function safeFilenamePart(value: string): string {
  return value.replace(/[^a-zA-Z0-9_-]/g, "-") || "search";
}
