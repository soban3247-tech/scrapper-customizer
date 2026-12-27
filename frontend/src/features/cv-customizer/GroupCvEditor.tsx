"use client";

import { useState } from "react";
import { PdfPreview } from "./PdfPreview";

import {
  compareGroupCv, type Coverage, exportGroupCv, generateGroupCv, loadCvTemplates,
  type CvTemplate, type GroupCv,
} from "@/lib/api";

type Props = { searchId: string; stack: string; accessToken: string };

export function GroupCvEditor({ searchId, stack, accessToken }: Props) {
  const [generated, setGenerated] = useState<GroupCv | null>(null);
  const [templates, setTemplates] = useState<CvTemplate[]>([]);
  const [template, setTemplate] = useState("");
  const [coverage, setCoverage] = useState<Coverage[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const group = { search_id: searchId, stack };

  async function generate() {
    setBusy(true);
    setError("");
    try {
      const [options, cv] = await Promise.all([
        loadCvTemplates(accessToken),
        generateGroupCv(group, accessToken),
      ]);
      setTemplates(options);
      setTemplate(options[0]?.id ?? "");
      setGenerated(cv);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not generate your CV.");
    } finally {
      setBusy(false);
    }
  }

  async function compare() {
    if (!generated) return;
    setBusy(true);
    setError("");
    try {
      setCoverage(await compareGroupCv(group, generated.draft, accessToken));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not compare this CV.");
    } finally {
      setBusy(false);
    }
  }

  async function download(format: "docx" | "pdf") {
    if (!generated || !template) return;
    setBusy(true);
    setError("");
    try {
      const blob = await exportGroupCv(group, template, generated.draft, accessToken, format);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      const slug = stack.toLowerCase().replace(/[^a-z0-9]+/g, "-");
      link.download = `cv-${slug}-${template}.${format}`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not download your CV.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="group-cv">
      {error && <p role="alert" className="notice">{error}</p>}
      {!generated ? (
        <button className="export-button" type="button" disabled={busy}
          onClick={() => void generate()} aria-label={`Generate CV for ${stack}`}>
          {busy ? "Generating CV..." : "Generate CV"}
        </button>
      ) : (
        <div className="cv-workbench">
          <fieldset disabled={busy} onChange={() => setCoverage([])} className={`cv-preview ${template === "modern" ? "cv-modern" : "cv-classic"}`}>
            <legend>Edit CV for {stack}</legend>
            <label>Template
              <select value={template} onChange={(event) => setTemplate(event.target.value)}>
                {templates.map((option) => (
                  <option key={option.id} value={option.id}>{option.name}</option>
                ))}
              </select>
            </label>
            {generated.source_truncated && <p role="status">The source CV exceeded the preview limit. Review it for missing content.</p>}
            {generated.missing_skills.length > 0 && (
              <p>Common skills missing from your profile: {generated.missing_skills.join(", ")}</p>
            )}
            <label>Name
              <input value={generated.draft.name} maxLength={1000}
                onChange={(event) => setGenerated({ ...generated, draft: { ...generated.draft, name: event.target.value } })} />
            </label>
            <label>Relevant skills
              <textarea rows={2} value={generated.draft.skills} maxLength={10000}
                onChange={(event) => setGenerated({ ...generated, draft: { ...generated.draft, skills: event.target.value } })} />
            </label>
            <label>CV content
              <textarea rows={16} value={generated.draft.body} maxLength={200000}
                onChange={(event) => setGenerated({ ...generated, draft: { ...generated.draft, body: event.target.value } })} />
            </label>
            {!!generated.draft.links?.length && (
              <details>
                <summary>Review links ({generated.draft.links.length})</summary>
                {generated.draft.links.map((link, index) => (
                  <p key={index}>
                    <a href={link.url} target="_blank" rel="noreferrer">{link.label}</a> {link.url}
                    <button type="button" onClick={() => setGenerated({
                      ...generated,
                      draft: { ...generated.draft, links: generated.draft.links?.filter((_, i) => i !== index) },
                    })}>Remove</button>
                  </p>
                ))}
              </details>
            )}
            <button className="export-button" type="button" disabled={!generated.draft.body.trim()}
              onClick={() => void compare()}>Compare skills with jobs</button>
            {coverage.length > 0 && (
              <div aria-live="polite">
                <p>Recognized job skills in the original CV and this draft</p>
                {coverage.map((entry) => (
                  <details key={entry.apply_url}>
                    <summary>{entry.title} at {entry.company} {entry.edited === null
                      ? " / No recognized skills"
                      : ` / Original ${entry.original}% / Draft ${entry.edited}%`}</summary>
                    <p>Matched: {entry.matched.join(", ") || "None"}</p>
                    <p>Missing: {entry.missing.join(", ") || "None"}</p>
                  </details>
                ))}
              </div>
            )}
            <div className="results-actions">
              {(["pdf", "docx"] as const).map((format) => (
                <button key={format} className="export-button" type="button"
                  disabled={!template || !generated.draft.body.trim()}
                  onClick={() => void download(format)}>
                  Download {format.toUpperCase()}
                </button>
              ))}
            </div>
          </fieldset>
          {template && generated.draft.body.trim() ? (
            <PdfPreview searchId={searchId} stack={stack} accessToken={accessToken}
              template={template} draft={generated.draft} />
          ) : (
            <p role="status">Enter CV content to see the PDF preview.</p>
          )}
        </div>
      )}
    </div>
  );
}
