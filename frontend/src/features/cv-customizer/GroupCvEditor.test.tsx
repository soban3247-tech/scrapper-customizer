import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { rewriteGroupCv, suggestTailoring, previewGroupCv, exportGroupCv, generateGroupCv, loadCvTemplates } from "@/lib/api";
import { GroupCvEditor } from "./GroupCvEditor";

vi.mock("@/lib/api", () => ({
  rewriteGroupCv: vi.fn(),
  suggestTailoring: vi.fn(),
  previewGroupCv: vi.fn(),
  exportGroupCv: vi.fn(),
  generateGroupCv: vi.fn(),
  loadCvTemplates: vi.fn(),
}));

it("exports the selected template and edited draft for this group", async () => {
  const draft = { name: "Candidate", skills: "Python", body: "Original experience" };
  vi.mocked(loadCvTemplates).mockResolvedValue([
    { id: "classic", name: "Classic" },
    { id: "modern", name: "Modern" },
  ]);
  vi.mocked(generateGroupCv).mockResolvedValue({
    draft, missing_skills: [], source_truncated: false,
  });
  // Keep the network error path observable without a real browser download.
  vi.mocked(exportGroupCv).mockRejectedValue(new Error("Download failed"));

  render(<GroupCvEditor searchId="run" stack="AI + Cloud" accessToken="token" />);
  fireEvent.click(screen.getByRole("button", { name: "Generate CV for AI + Cloud" }));
  fireEvent.change(await screen.findByLabelText("Template"), { target: { value: "modern" } });
  fireEvent.change(screen.getByLabelText("CV content"), { target: { value: "Edited experience" } });
  fireEvent.click(screen.getByRole("button", { name: "Download DOCX" }));

  await waitFor(() => expect(exportGroupCv).toHaveBeenCalledWith(
    { search_id: "run", stack: "AI + Cloud" },
    "modern", { ...draft, body: "Edited experience" }, "token", "docx",
  ));
  expect(await screen.findByRole("alert")).toHaveTextContent("Download failed");
  expect(screen.getByLabelText("CV content")).toHaveValue("Edited experience");
});

it("previews the latest edit, navigates pages and releases the preview URLs", async () => {
  const draft = { name: "Candidate", skills: "", body: "Original" };
  vi.mocked(loadCvTemplates).mockResolvedValue([{ id: "classic", name: "Classic" }]);
  vi.mocked(generateGroupCv).mockResolvedValue({ draft, missing_skills: [], source_truncated: false });
  vi.mocked(previewGroupCv).mockImplementation(async (_, __, ___, ____, page) => ({
    count: 2, page, image: new Blob(["page"], { type: "image/png" }),
  }));
  const revoke = vi.fn();
  vi.stubGlobal("URL", class extends URL {
    static createObjectURL = vi.fn().mockReturnValueOnce("blob:first").mockReturnValue("blob:second");
    static revokeObjectURL = revoke;
  });
  try {
    const view = render(<GroupCvEditor searchId="run" stack="Cloud" accessToken="token" />);
    fireEvent.click(screen.getByRole("button", { name: "Generate CV for Cloud" }));
    const input = await screen.findByLabelText("CV content");
    fireEvent.change(input, { target: { value: "Draft one" } });
    fireEvent.change(input, { target: { value: "Latest draft" } });
    expect(await screen.findByText("Page 1 of 2", {}, { timeout: 3000 })).toBeInTheDocument();
    expect(previewGroupCv).toHaveBeenCalledTimes(1);
    expect(vi.mocked(previewGroupCv).mock.calls[0][2].body).toBe("Latest draft");
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByText("Page 2 of 2", {}, { timeout: 3000 })).toBeInTheDocument();
    view.unmount();
    expect(revoke).toHaveBeenCalledWith("blob:first");
    expect(revoke).toHaveBeenCalledWith("blob:second");
  } finally {
    vi.unstubAllGlobals();
  }
});

it("waits for approval before applying AI suggestions", async () => {
  const draft = { name: "Candidate", skills: "Python", body: "Summary\nBuilt APIs. Tested forms." };
  const body = "Summary\nTested forms. Built APIs.";
  vi.mocked(loadCvTemplates).mockResolvedValue([{ id: "classic", name: "Classic" }]);
  vi.mocked(generateGroupCv).mockResolvedValue({
    draft, ai_provider: "groq", ai_available: true, missing_skills: [], source_truncated: false,
  });
  vi.mocked(suggestTailoring).mockResolvedValue({
    body, changes: [{ section: "summary", before: draft.body, after: body }], message: "AI ranked.",
  });
  render(<GroupCvEditor searchId="run" stack="QA" accessToken="token" />);
  fireEvent.click(screen.getByRole("button", { name: "Generate CV for QA" }));
  fireEvent.click(await screen.findByText("Suggest order with AI"));
  const apply = await screen.findByText("Apply suggestions");
  expect(screen.getByLabelText("CV content")).toHaveValue(draft.body);
  fireEvent.click(apply);
  expect(screen.getByLabelText("CV content")).toHaveValue(body);
});

it("reviews source quotes and before/after scores before applying rewrites", async () => {
  const draft = { name: "Candidate", skills: "", body: "Summary\nBuilt Python APIs." };
  const body = "Summary\nDeveloped APIs in Python.";
  vi.mocked(loadCvTemplates).mockResolvedValue([{ id: "classic", name: "Classic" }]);
  vi.mocked(generateGroupCv).mockResolvedValue({
    draft, ai_provider: "groq", ai_available: true, missing_skills: [], source_truncated: false,
  });
  vi.mocked(rewriteGroupCv).mockResolvedValue({
    body, message: "Review evidence", changes: [{
      section: "summary", before: "Built Python APIs.", after: "Developed APIs in Python.",
      claims: [{ phrase: "Developed APIs in Python.", quote: "Built Python APIs.", supported: true }],
    }],
    scores: [{ title: "Engineer", company: "Example", apply_url: "https://example.test",
      original: 50, edited: 50, matched: ["Python"], missing: ["AWS"] }],
  });
  render(<GroupCvEditor searchId="run" stack="Backend" accessToken="token" />);
  fireEvent.click(screen.getByText("Generate CV"));
  const rewrite = await screen.findByText("Rewrite for Backend");
  expect(screen.getByText(/counts to Groq/)).toBeInTheDocument();
  fireEvent.click(rewrite);
  expect(await screen.findByText("From uploaded CV")).toBeInTheDocument();
  expect(screen.getByText("Before 50% / After 50%")).toBeInTheDocument();
  expect(screen.getByText(/Engineer at Example/)).toBeInTheDocument();
  const editor = screen.getByLabelText("CV content");
  expect(editor).toHaveValue(draft.body);
  fireEvent.click(screen.getByText("Dismiss"));
  expect(editor).toHaveValue(draft.body);
  fireEvent.click(rewrite);
  fireEvent.click(await screen.findByText("Apply suggestions"));
  expect(editor).toHaveValue(body);
});
