import { Check, LoaderCircle, Search } from "lucide-react";

import type { SourceDescriptor } from "@/lib/api";

export type SearchDraft = {
  query: string;
  autoStacks: boolean;
  skills: string[];
  location: string;
  remoteOnly: boolean;
  postedAfter: string;
  maxPages: number;
  sources: string[];
};

type Props = {
  draft: SearchDraft;
  sources: SourceDescriptor[];
  selectedDescriptors: SourceDescriptor[];
  sourceOptions: Record<string, Record<string, string>>;
  isSearching: boolean;
  onDraftChange: (draft: SearchDraft) => void;
  onToggleSource: (sourceId: string) => void;
  onSourceOptionChange: (sourceId: string, key: string, value: string) => void;
  onSearch: () => void;
};

export function SearchConfiguration({
  draft,
  sources,
  selectedDescriptors,
  sourceOptions,
  isSearching,
  onDraftChange,
  onToggleSource,
  onSourceOptionChange,
  onSearch,
}: Props) {
  return (
    <section className="panel search-panel">
      <div className="panel-title">
        <Search size={19} />
        <div>
          <h2>Scraper configuration</h2>
          <p>Review your sources and search filters.</p>
        </div>
      </div>
      <div className="search-layout">
        <div>
          <span className="field-label">Job sources</span>
          <div className="source-grid">
            {sources.map((source) => {
              const selected = draft.sources.includes(source.source_id);
              return (
                <button
                  key={source.source_id}
                  className={`source-option ${selected ? "selected" : ""}`}
                  onClick={() => onToggleSource(source.source_id)}
                >
                  <span className="checkbox">{selected && <Check size={14} />}</span>
                  {source.display_name}
                </button>
              );
            })}
          </div>
          {selectedDescriptors.flatMap((source) =>
            source.capabilities.configuration_fields.map((field) => (
              <label className="source-field" key={`${source.source_id}-${field.key}`}>
                <span>
                  {source.display_name}: {field.label}{field.required ? " *" : ""}
                </span>
                <input
                  type={
                    field.kind === "secret"
                      ? "password"
                      : field.kind === "integer"
                        ? "number"
                        : "text"
                  }
                  autoComplete={field.kind === "secret" ? "new-password" : undefined}
                  placeholder={field.help_text ?? undefined}
                  value={sourceOptions[source.source_id]?.[field.key] ?? ""}
                  onChange={(event) =>
                    onSourceOptionChange(
                      source.source_id,
                      field.key,
                      event.target.value,
                    )
                  }
                />
              </label>
            )),
          )}
        </div>
        <div className="search-controls">
          <label>
            <span>Posted after</span>
            <input
              type="date"
              value={draft.postedAfter}
              onChange={(event) =>
                onDraftChange({ ...draft, postedAfter: event.target.value })
              }
            />
          </label>
          <label>
            <span>Maximum pages</span>
            <input
              type="number"
              min={1}
              max={25}
              value={draft.maxPages}
              onChange={(event) =>
                onDraftChange({ ...draft, maxPages: Number(event.target.value) })
              }
            />
          </label>
          <label className="toggle-row">
            <input
              type="checkbox"
              checked={draft.remoteOnly}
              onChange={(event) =>
                onDraftChange({ ...draft, remoteOnly: event.target.checked })
              }
            />
            <span>Remote roles only</span>
          </label>
          <label className="toggle-row">
            <input
              type="checkbox"
              checked={draft.autoStacks}
              onChange={(event) =>
                onDraftChange({ ...draft, autoStacks: event.target.checked })
              }
            />
            <span>Search other stacks from my CV</span>
          </label>
          <button
            className="primary-button"
            disabled={isSearching || !draft.query || draft.sources.length === 0}
            onClick={onSearch}
          >
            {isSearching ? (
              <LoaderCircle className="spin" size={18} />
            ) : (
              <Search size={18} />
            )}
            {isSearching ? "Searching sources..." : "Search selected sources"}
          </button>
        </div>
      </div>
    </section>
  );
}
