export type Profile = {
  full_name: string | null;
  skills: string[];
  job_titles: string[];
  years_experience: number | null;
  education: string[];
  domain: string | null;
  preferred_locations: string[];
  remote_preference: boolean | null;
};

export type SuggestedSearch = {
  query: string;
  skills: string[];
  location: string | null;
  remote_only: boolean;
  sources: string[];
};

export type ProfileExtraction = {
  document: { filename: string; format: string; page_count: number | null };
  profile_id: string;
  created_at: string;
  updated_at: string;
  profile: Profile;
  evidence: {
    skill_matches: Record<string, string[]>;
    title_matches: Record<string, string[]>;
    experience_phrases: string[];
    education_lines: string[];
    domain_scores: Record<string, number>;
  };
  suggested_search: SuggestedSearch;
};

export type CurrentProfile = {
  profile_id: string;
  profile: Profile;
  source_filename: string;
  source_format: string;
  created_at: string;
  updated_at: string;
};

export type ConfigField = {
  key: string;
  label: string;
  kind: "text" | "secret" | "string_list" | "boolean" | "integer";
  required: boolean;
  help_text: string | null;
};

export type SourceDescriptor = {
  source_id: string;
  display_name: string;
  capabilities: { configuration_fields: ConfigField[] };
};

export type Job = {
  job_id: string;
  match?: {
    stack: string;
    score: number;
    title_match: number;
    matched_skills: string[];
  };
  source: string;
  source_job_id: string | null;
  title: string;
  company: string;
  location: string | null;
  workplace_type: string | null;
  posted_date: string | null;
  apply_url: string;
  description: string;
  tags: string[];
};

export type SavedSearch = {
  search_id: string;
  query: string;
  created_at: string;
};

export type JobSearchResponse = {
  queries?: string[];
  search_id: string;
  jobs: Job[];
  issues: Array<{ source_id: string; message: string; fatal: boolean }>;
  missing_date_count: number;
};

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export function formatApiErrorDetail(detail: unknown): string | null {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (!Array.isArray(detail)) return null;

  const messages = detail.flatMap((item) => {
    if (!item || typeof item !== "object") return [];
    const entry = item as { loc?: unknown; msg?: unknown };
    if (typeof entry.msg !== "string") return [];
    const location = Array.isArray(entry.loc)
      ? entry.loc.filter((part) => part !== "body").map(String).join(" → ")
      : "";
    return [location ? `${location}: ${entry.msg}` : entry.msg];
  });

  return messages.length > 0 ? messages.join("; ") : null;
}

async function readResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    throw new Error(
      formatApiErrorDetail(body?.detail) ?? `Request failed with status ${response.status}`,
    );
  }
  return response.json() as Promise<T>;
}

function bearerHeaders(accessToken: string, headers?: HeadersInit): Headers {
  const result = new Headers(headers);
  result.set("Authorization", `Bearer ${accessToken}`);
  return result;
}

export async function extractCv(
  file: File,
  accessToken: string,
): Promise<ProfileExtraction> {
  const formData = new FormData();
  formData.append("file", file);
  return readResponse<ProfileExtraction>(
    await fetch(`${API_URL}/profiles/extract`, {
      method: "POST",
      headers: bearerHeaders(accessToken),
      body: formData,
    }),
  );
}

export async function loadCurrentProfile(
  accessToken: string,
): Promise<CurrentProfile | null> {
  const response = await fetch(`${API_URL}/profiles/current`, {
    headers: bearerHeaders(accessToken),
  });
  if (response.status === 404) return null;
  return readResponse<CurrentProfile>(response);
}

export async function updateCurrentProfile(
  profile: Profile,
  accessToken: string,
): Promise<CurrentProfile> {
  return readResponse<CurrentProfile>(
    await fetch(`${API_URL}/profiles/current`, {
      method: "PUT",
      headers: bearerHeaders(accessToken, { "Content-Type": "application/json" }),
      body: JSON.stringify(profile),
    }),
  );
}

export async function deleteCurrentProfile(accessToken: string): Promise<void> {
  const response = await fetch(`${API_URL}/profiles/current`, {
    method: "DELETE",
    headers: bearerHeaders(accessToken),
  });
  if (!response.ok) await readResponse<never>(response);
}

export async function loadSources(): Promise<SourceDescriptor[]> {
  return readResponse<SourceDescriptor[]>(await fetch(`${API_URL}/jobs/sources`));
}

export async function searchJobs(
  payload: Record<string, unknown>,
  accessToken: string,
): Promise<JobSearchResponse> {
  return readResponse<JobSearchResponse>(
    await fetch(`${API_URL}/jobs/search`, {
      method: "POST",
      headers: bearerHeaders(accessToken, { "Content-Type": "application/json" }),
      body: JSON.stringify(payload),
    }),
  );
}

export async function listSavedSearches(accessToken: string): Promise<SavedSearch[]> {
  return readResponse(await fetch(`${API_URL}/jobs/results`, {
    headers: bearerHeaders(accessToken),
  }));
}

export async function loadSavedSearch(searchId: string, accessToken: string): Promise<JobSearchResponse> {
  return readResponse(await fetch(`${API_URL}/jobs/results/${encodeURIComponent(searchId)}`, {
    headers: bearerHeaders(accessToken),
  }));
}

export type CvTemplate = { id: string; name: string };
export type CvDraft = {
  name: string;
  skills: string;
  body: string;
  links?: { label: string; url: string; occurrence: number }[];
};

type Evidence = { keywords: number; work: string[]; projects: string[]; summary: string[] };
export type Coverage = {
  before?: Evidence | null;
  after?: Evidence | null;
  title: string;
  company: string;
  apply_url: string;
  original: number | null;
  edited: number | null;
  matched: string[];
  missing: string[];
};

export async function compareGroupCv(group: CvGroup, draft: CvDraft, token: string): Promise<Coverage[]> {
  return readResponse(await fetch(`${API_URL}/resumes/compare`, {
    method: "POST",
    headers: bearerHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify({ ...group, draft }),
  }));
}
type CvGroup = { search_id: string; stack: string };
export type TailoringSuggestion = {
  body: string;
  changes: {
    section: string; before: string; after: string;
    claims?: { phrase: string; quote: string; supported: boolean }[];
  }[];
  scores?: Coverage[];
  message: string;
};

export async function rewriteGroupCv(
  group: CvGroup, draft: CvDraft, token: string,
): Promise<TailoringSuggestion> {
  return readResponse(await fetch(`${API_URL}/resumes/rewrite`, {
    method: "POST",
    headers: bearerHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify({ ...group, draft }),
  }));
}

export async function suggestTailoring(
  group: CvGroup, draft: CvDraft, token: string, useAi: boolean,
): Promise<TailoringSuggestion> {
  return readResponse(await fetch(`${API_URL}/resumes/tailor`, {
    method: "POST",
    headers: bearerHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify({ ...group, draft, use_ai: useAi }),
  }));
}

export type GroupCv = {
  ai_provider?: "groq" | "openai";
  ai_available?: boolean;
  draft: CvDraft;
  missing_skills: string[];
  source_truncated: boolean;
};

export async function loadCvTemplates(token: string): Promise<CvTemplate[]> {
  return readResponse(await fetch(`${API_URL}/resumes/templates`, {
    headers: bearerHeaders(token),
  }));
}

export async function generateGroupCv(group: CvGroup, token: string): Promise<GroupCv> {
  return readResponse(await fetch(`${API_URL}/resumes/customize`, {
    method: "POST",
    headers: bearerHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify(group),
  }));
}

export async function exportGroupCv(
  group: CvGroup, templateId: string, draft: CvDraft, token: string, outputFormat = "docx",
): Promise<Blob> {
  const response = await fetch(`${API_URL}/resumes/export`, {
    method: "POST",
    headers: bearerHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify({ ...group, template_id: templateId, draft, output_format: outputFormat }),
  });
  if (!response.ok) await readResponse<never>(response);
  return response.blob();
}

export async function previewGroupCv(
  group: CvGroup, templateId: string, draft: CvDraft, token: string, page: number, signal: AbortSignal,
) {
  const response = await fetch(`${API_URL}/resumes/preview?page=${page}`, {
    method: "POST",
    headers: bearerHeaders(token, { "Content-Type": "application/json" }),
    body: JSON.stringify({ ...group, template_id: templateId, draft }),
    signal,
  });
  if (!response.ok) await readResponse<never>(response);
  return {
    image: await response.blob(),
    count: Number(response.headers.get("X-Page-Count")) || 1,
    page: Number(response.headers.get("X-Page-Number")) || 1,
  };
}
