import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { expect, it, vi } from "vitest";

import { exportGroupCv, generateGroupCv, loadCvTemplates } from "@/lib/api";
import { GroupCvEditor } from "./GroupCvEditor";

vi.mock("@/lib/api", () => ({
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
