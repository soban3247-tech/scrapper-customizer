import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { previewGroupCv, exportGroupCv, generateGroupCv, loadCvTemplates } from "@/lib/api";
import { GroupCvEditor } from "./GroupCvEditor";

vi.mock("@/lib/api", () => ({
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
