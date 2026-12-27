"use client";

import Image from "next/image";
import { useEffect, useState } from "react";

import { previewGroupCv, type CvDraft } from "@/lib/api";

type Props = {
  searchId: string;
  stack: string;
  accessToken: string;
  template: string;
  draft: CvDraft;
};

type Page = { url: string; count: number; page: number };

export function PdfPreview({ searchId, stack, accessToken, template, draft }: Props) {
  const [requested, setRequested] = useState(1);
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<Page | null>(null);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(true);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setPending(true);
      setError("");
      try {
        const group = { search_id: searchId, stack };
        const next = await previewGroupCv(group, template, draft, accessToken, requested, controller.signal);
        if (controller.signal.aborted) return;
        setResult({ url: URL.createObjectURL(next.image), count: next.count, page: next.page });
      } catch {
        if (!controller.signal.aborted) setError("PDF preview unavailable.");
      } finally {
        if (!controller.signal.aborted) setPending(false);
      }
    }, 500);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [searchId, stack, accessToken, template, draft, requested, attempt]);

  useEffect(() => {
    if (result) return () => URL.revokeObjectURL(result.url);
  }, [result]);

  return (
    <section className="pdf-proof" aria-label={`PDF preview for ${stack}`}>
      <div className="pdf-controls">
        <strong>PDF preview</strong>
        <span role="status">
          {pending ? "Updating..." : error || (result && `Page ${result.page} of ${result.count}`)}
        </span>
        {error && <button type="button" onClick={() => setAttempt(attempt + 1)}>Retry</button>}
        {result && result.count > 1 && !error && (
          <>
            <button type="button" disabled={pending || result.page === 1}
              onClick={() => setRequested(result.page - 1)}>Previous</button>
            <button type="button" disabled={pending || result.page === result.count}
              onClick={() => setRequested(result.page + 1)}>Next</button>
          </>
        )}
      </div>
      {result && !error && (
        <Image unoptimized src={result.url} width={1224} height={1584}
          alt={`${stack} CV, page ${result.page} of ${result.count}`} />
      )}
    </section>
  );
}
