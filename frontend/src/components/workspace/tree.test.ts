import { describe, expect, it } from "vitest";
import type { WorkspaceNode } from "./model";
import { buildWorkspaceTree } from "./tree";

const files: WorkspaceNode[] = [
  { name: "paper.pdf", path: "deliverables/paper.pdf", size: 1, ext: ".pdf" },
  { name: "chart.png", path: "deliverables/figures/chart.png", size: 1, ext: ".png" },
  { name: "notes.md", path: "notebook/notes.md", size: 1, ext: ".md" },
];

describe("buildWorkspaceTree", () => {
  it("groups files into nested folder nodes by path segments", () => {
    const tree = buildWorkspaceTree(files);

    expect(tree).toEqual([
      {
        id: "folder:deliverables",
        kind: "folder",
        name: "deliverables",
        path: "deliverables",
        children: [
          {
            id: "folder:deliverables/figures",
            kind: "folder",
            name: "figures",
            path: "deliverables/figures",
            children: [
              {
                id: "file:deliverables/figures/chart.png",
                kind: "file",
                name: "chart.png",
                path: "deliverables/figures/chart.png",
                ext: ".png",
              },
            ],
          },
          {
            id: "file:deliverables/paper.pdf",
            kind: "file",
            name: "paper.pdf",
            path: "deliverables/paper.pdf",
            ext: ".pdf",
          },
        ],
      },
      {
        id: "folder:notebook",
        kind: "folder",
        name: "notebook",
        path: "notebook",
        children: [
          {
            id: "file:notebook/notes.md",
            kind: "file",
            name: "notes.md",
            path: "notebook/notes.md",
            ext: ".md",
          },
        ],
      },
    ]);
  });

  it("sorts folders and files alphabetically", () => {
    const tree = buildWorkspaceTree([
      { name: "zeta.md", path: "zeta.md", size: 1, ext: ".md" },
      { name: "alpha.md", path: "alpha.md", size: 1, ext: ".md" },
      { name: "beta.md", path: "docs/beta.md", size: 1, ext: ".md" },
      { name: "alpha.md", path: "apps/alpha.md", size: 1, ext: ".md" },
    ]);

    expect(tree.map((node) => node.name)).toEqual(["apps", "docs", "alpha.md", "zeta.md"]);
  });
});
