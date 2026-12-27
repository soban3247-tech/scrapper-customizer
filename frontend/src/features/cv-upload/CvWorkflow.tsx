"use client";

import {
  AlertCircle,
  BriefcaseBusiness,
  Check,
  FileText,
  LoaderCircle,
  Sparkles,
  UploadCloud,
  X,
} from "lucide-react";
import Link from "next/link";
import { ChangeEvent, DragEvent, useEffect, useMemo, useRef, useState } from "react";

import {
  extractCv,
  type JobSearchResponse,
  loadCurrentProfile,
  loadSources,
  listSavedSearches,
  loadSavedSearch,
  type SavedSearch,
  ProfileExtraction,
  searchJobs,
  SourceDescriptor,
} from "@/lib/api";
import { ResultsSection } from "@/features/results/ResultsSection";
import {
  SearchConfiguration,
  type SearchDraft,
} from "@/features/job-search/SearchConfiguration";
import { serializeSelectedSourceOptions } from "./source-options";

const today = new Date();
const defaultStart = new Date(today.getFullYear(), today.getMonth(), today.getDate() - 14);
const initialDate = [
  defaultStart.getFullYear(),
  String(defaultStart.getMonth() + 1).padStart(2, "0"),
  String(defaultStart.getDate()).padStart(2, "0"),
].join("-");

type CvWorkflowProps = {
  accessToken: string;
  sessionKey: string;
  userEmail: string;
  onSignOut: () => Promise<void>;
};

export function CvWorkflow({
  accessToken,
  sessionKey,
  userEmail,
  onSignOut,
}: CvWorkflowProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const extractionRequestRef = useRef(0);
  const [file, setFile] = useState<File | null>(null);
  const [extraction, setExtraction] = useState<ProfileExtraction | null>(null);
  const [sources, setSources] = useState<SourceDescriptor[]>([]);
  const [sourceOptions, setSourceOptions] = useState<Record<string, Record<string, string>>>({});
  const [draft, setDraft] = useState<SearchDraft | null>(null);
  const [skillInput, setSkillInput] = useState("");
  const [isDragging, setIsDragging] = useState(false);
  const [isExtracting, setIsExtracting] = useState(false);
  const [isSearching, setIsSearching] = useState(false);
  const [error, setError] = useState("");
  const [savedSearches, setSavedSearches] = useState<SavedSearch[] | null>(null);
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);
  const [results, setResults] = useState<JobSearchResponse | null>(null);

  const selectedDescriptors = useMemo(
    () => sources.filter((source) => draft?.sources.includes(source.source_id)),
    [draft?.sources, sources],
  );

  useEffect(() => {
    const requestId = extractionRequestRef.current + 1;
    extractionRequestRef.current = requestId;

    void Promise.all([loadSources(), loadCurrentProfile(accessToken)])
      .then(([availableSources, current]) => {
        if (requestId !== extractionRequestRef.current) return;
        setSources(availableSources);
        if (!current) return;
        const restored: ProfileExtraction = {
          document: {
            filename: current.source_filename,
            format: current.source_format,
            page_count: null,
          },
          profile_id: current.profile_id,
          created_at: current.created_at,
          updated_at: current.updated_at,
          profile: current.profile,
          evidence: {
            skill_matches: {},
            title_matches: {},
            experience_phrases: [],
            education_lines: [],
            domain_scores: {},
          },
          suggested_search: {
            query:
              current.profile.job_titles[0] ??
              current.profile.domain ??
              current.profile.skills[0] ??
              "",
            skills: current.profile.skills,
            location: current.profile.preferred_locations[0] ?? null,
            remote_only: current.profile.remote_preference === true,
            sources: availableSources
              .filter((source) => source.capabilities.configuration_fields.length === 0)
              .map((source) => source.source_id),
          },
        };
        setExtraction(restored);
        setDraft(draftFromExtraction(restored));
      })
      .catch((requestError) => {
        if (requestId !== extractionRequestRef.current) return;
        setError(
          requestError instanceof Error
            ? requestError.message
            : "The saved profile could not be restored.",
        );
      });

    return () => {
      extractionRequestRef.current += 1;
    };
  }, [accessToken, sessionKey]);

  function acceptFile(nextFile: File | undefined) {
    if (!nextFile) return;
    const extension = nextFile.name.split(".").pop()?.toLowerCase();
    if (extension !== "pdf" && extension !== "docx") {
      setError("Choose a PDF or DOCX CV.");
      return;
    }
    extractionRequestRef.current += 1;
    setFile(nextFile);
    setExtraction(null);
    setDraft(null);
    setResults(null);
    setSourceOptions({});
    setIsExtracting(false);
    setError("");
  }

  async function handleExtract() {
    if (!file) return;
    const requestId = extractionRequestRef.current + 1;
    extractionRequestRef.current = requestId;
    setIsExtracting(true);
    setError("");
    try {
      const profileResult = await extractCv(file, accessToken);
      if (requestId !== extractionRequestRef.current) return;
      setExtraction(profileResult);
      setDraft(draftFromExtraction(profileResult));
    } catch (requestError) {
      if (requestId !== extractionRequestRef.current) return;
      setError(requestError instanceof Error ? requestError.message : "CV extraction failed.");
    } finally {
      if (requestId === extractionRequestRef.current) setIsExtracting(false);
    }
  }

  function toggleSource(sourceId: string) {
    if (!draft) return;
    const selected = draft.sources.includes(sourceId);
    if (selected) {
      setSourceOptions((current) => {
        const next = { ...current };
        delete next[sourceId];
        return next;
      });
    }
    setDraft({
      ...draft,
      sources: selected
        ? draft.sources.filter((source) => source !== sourceId)
        : [...draft.sources, sourceId],
    });
  }

  function addSkill() {
    if (!draft) return;
    const skill = skillInput.trim();
    if (skill && !draft.skills.some((item) => item.toLowerCase() === skill.toLowerCase())) {
      setDraft({ ...draft, skills: [...draft.skills, skill] });
    }
    setSkillInput("");
  }

  async function showSavedSearch(searchId?: string) {
    setIsLoadingHistory(true);
    setError("");
    try {
      if (searchId) {
        setResults(await loadSavedSearch(searchId, accessToken));
      } else {
        setSavedSearches(await listSavedSearches(accessToken));
      }
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Saved searches could not be loaded.");
    } finally {
      setIsLoadingHistory(false);
    }
  }

  async function handleSearch() {
    if (!draft || !draft.query.trim() || draft.sources.length === 0) return;
    setIsSearching(true);
    setError("");
    setResults(null);
    try {
      const options = serializeSelectedSourceOptions(draft.sources, sources, sourceOptions);
      setResults(
        await searchJobs({
          query: draft.query,
          auto_stacks: draft.autoStacks,
          skills: draft.skills,
          location: draft.location || null,
          remote_only: draft.remoteOnly,
          posted_after: draft.postedAfter || null,
          max_pages: draft.maxPages,
          sources: draft.sources,
          source_options: options,
        }, accessToken),
      );
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "Job search failed.");
    } finally {
      setIsSearching(false);
    }
  }

  return (
    <main>
      <header className="topbar">
        <div className="brand"><BriefcaseBusiness size={21} /><span>JobFit Workspace</span></div>
        <div className="api-state">
          <span>{userEmail}</span>
          <Link className="text-button" href="/profile">Profile</Link>
          <button className="text-button" onClick={() => void onSignOut()}>Sign out</button>
        </div>
      </header>

      <div className="page-shell">
        <section className="page-heading">
          <div>
            <p className="eyebrow">CV-driven job discovery</p>
            <h1>Build your search profile</h1>
            <p>Upload a CV, verify what was detected, then choose exactly what the scrapers use.</p>
          </div>
          <ol className="steps" aria-label="Workflow progress">
            <li className="active"><span>1</span> Upload</li>
            <li className={extraction ? "active" : ""}><span>2</span> Review</li>
            <li className={results ? "active" : ""}><span>3</span> Results</li>
          </ol>
        </section>

        {error && <div className="alert"><AlertCircle size={18} /><span>{error}</span></div>}

        <section className="workspace-grid">
          <div className="panel upload-panel">
            <div className="panel-title"><FileText size={19} /><div><h2>CV document</h2><p>PDF or DOCX, up to 10 MB</p></div></div>
            <div
              className={`dropzone ${isDragging ? "dragging" : ""}`}
              onClick={() => inputRef.current?.click()}
              onDragOver={(event: DragEvent) => { event.preventDefault(); setIsDragging(true); }}
              onDragLeave={() => setIsDragging(false)}
              onDrop={(event: DragEvent) => {
                event.preventDefault();
                setIsDragging(false);
                acceptFile(event.dataTransfer.files[0]);
              }}
              role="button"
              tabIndex={0}
              onKeyDown={(event) => event.key === "Enter" && inputRef.current?.click()}
            >
              <UploadCloud size={28} />
              <strong>{file ? file.name : "Drop your CV here"}</strong>
              <span>{file ? `${(file.size / 1024).toFixed(0)} KB selected` : "or click to choose a file"}</span>
              <input
                ref={inputRef}
                type="file"
                accept=".pdf,.docx"
                hidden
                onChange={(event: ChangeEvent<HTMLInputElement>) => acceptFile(event.target.files?.[0])}
              />
            </div>
            <button className="primary-button" disabled={!file || isExtracting} onClick={handleExtract}>
              {isExtracting ? <LoaderCircle className="spin" size={18} /> : <Sparkles size={18} />}
              {isExtracting ? "Extracting profile..." : "Extract skills and profile"}
            </button>
            <div className="privacy-note"><Check size={15} /> The raw file is discarded after extraction; extracted text is saved to your account.</div>
          </div>

          <div className="panel profile-panel">
            <div className="panel-title"><Sparkles size={19} /><div><h2>Detected profile</h2><p>Review before searching</p></div></div>
            {!extraction || !draft ? (
              <div className="empty-state"><FileText size={28} /><p>Extract a CV to see skills, titles, domain, and experience.</p></div>
            ) : (
              <div className="profile-content">
                <div className="summary-grid">
                  <label><span>Search title</span><input value={draft.query} onChange={(e) => setDraft({ ...draft, query: e.target.value })} /></label>
                  <label><span>Career domain</span><input value={extraction.profile.domain ?? "Not detected"} readOnly /></label>
                  <label><span>Experience</span><input value={extraction.profile.years_experience == null ? "Not detected" : `${extraction.profile.years_experience} years`} readOnly /></label>
                  <label><span>Location</span><input placeholder="Any location" value={draft.location} onChange={(e) => setDraft({ ...draft, location: e.target.value })} /></label>
                </div>
                <div className="field-block">
                  <span className="field-label">Skills saved for filtering and ranking</span>
                  <div className="skill-list">
                    {draft.skills.map((skill) => (
                      <button key={skill} className="skill-chip" onClick={() => setDraft({ ...draft, skills: draft.skills.filter((item) => item !== skill) })} title={`Remove ${skill}`}>
                        {skill}<X size={13} />
                      </button>
                    ))}
                  </div>
                  <div className="inline-input">
                    <input placeholder="Add a missing skill" value={skillInput} onChange={(e) => setSkillInput(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addSkill(); } }} />
                    <button onClick={addSkill}>Add</button>
                  </div>
                </div>
                {extraction.profile.education.length > 0 && <p className="evidence-line"><strong>Education:</strong> {extraction.profile.education.join("; ")}</p>}
              </div>
            )}
          </div>
        </section>

        {draft && (
          <SearchConfiguration
            draft={draft}
            sources={sources}
            selectedDescriptors={selectedDescriptors}
            sourceOptions={sourceOptions}
            isSearching={isSearching}
            onDraftChange={setDraft}
            onToggleSource={toggleSource}
            onSourceOptionChange={(sourceId, key, value) =>
              setSourceOptions((current) => ({
                ...current,
                [sourceId]: { ...current[sourceId], [key]: value },
              }))
            }
            onSearch={() => void handleSearch()}
          />
        )}

        <section className="results-section" aria-label="Saved searches">
          <button className="export-button" type="button"
            disabled={isSearching || isLoadingHistory}
            onClick={() => void showSavedSearch()}>
            {isLoadingHistory ? "Loading saved searches..." : "Load saved searches"}
          </button>
          {savedSearches?.length === 0 && <p>No saved searches yet.</p>}
          {savedSearches && savedSearches.length > 0 && (
            <ul>
              {savedSearches.map((run) => (
                <li key={run.search_id}>
                  <button className="export-button" type="button"
                    disabled={isSearching || isLoadingHistory}
                    onClick={() => void showSavedSearch(run.search_id)}>
                    {run.query} ({new Date(run.created_at).toLocaleString()})
                  </button>
                </li>
              ))}
            </ul>
          )}
        </section>
        {results && <ResultsSection results={results} accessToken={accessToken} />}
      </div>
    </main>
  );
}

function draftFromExtraction(extraction: ProfileExtraction): SearchDraft {
  return {
    query: extraction.suggested_search.query,
    autoStacks: true,
    skills: extraction.suggested_search.skills,
    location: extraction.suggested_search.location ?? "",
    remoteOnly: extraction.suggested_search.remote_only,
    postedAfter: initialDate,
    maxPages: 3,
    sources: extraction.suggested_search.sources,
  };
}
