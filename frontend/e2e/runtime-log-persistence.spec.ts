import { expect, test } from "@playwright/test";

const projects = [
  ["project-1", "Session 1", "", "active"],
  ["project-2", "Session 2", "", "active"],
];

const projectHistory = {
  "project-1": { messages: [] },
  "project-2": { messages: [] },
};

const projectFiles = {
  "project-1": { files: [] },
  "project-2": { files: [] },
};

const projectRuntimeEvents = {
  "project-1": {
    events: [
      {
        project_uuid: "project-1",
        session_id: "sess-1",
        run_id: "run-1",
        trace_id: "trace-1",
        timestamp: "2026-05-03T10:00:00Z",
        event_type: "runtime.parse_intent",
        agent_name: "data_analysis",
        status: "running",
        metadata: {
          type: "log",
          kind: "analyze",
          title: "Parsed request intent",
          detail: "The system identified the request type and selected the execution path.",
          text: "Parsed request intent — The system identified the request type and selected the execution path.",
          step: "parse_intent",
          step_number: 1,
          total_steps: 4,
        },
      },
    ],
  },
  "project-2": {
    events: [
      {
        project_uuid: "project-2",
        session_id: "sess-2",
        run_id: "run-2",
        trace_id: "trace-2",
        timestamp: "2026-05-03T11:00:00Z",
        event_type: "runtime.load_context",
        agent_name: "deep_survey",
        status: "running",
        metadata: {
          type: "log",
          kind: "operate",
          title: "Loaded runtime context",
          detail: "Second project context ready.",
          text: "Loaded runtime context — Second project context ready.",
          step: "load_context",
          step_number: 1,
          total_steps: 2,
        },
      },
    ],
  },
};

test("persists hydrated runtime logs across refresh and project switch", async ({ page }) => {
  await page.route("**/api/projects", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(projects),
    });
  });

  await page.route("**/api/projects/*/runtime-events", async (route) => {
    const projectId = route.request().url().split("/api/projects/")[1]?.split("/")[0] ?? "";
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(projectRuntimeEvents[projectId as keyof typeof projectRuntimeEvents] ?? { events: [] }),
    });
  });

  await page.route("**/api/projects/*/files", async (route) => {
    const projectId = route.request().url().split("/api/projects/")[1]?.split("/")[0] ?? "";
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(projectFiles[projectId as keyof typeof projectFiles] ?? { files: [] }),
    });
  });

  await page.route("**/api/projects/*", async (route) => {
    const url = route.request().url();
    if (url.endsWith("/files") || url.endsWith("/runtime-events")) {
      await route.fallback();
      return;
    }
    const projectId = url.split("/api/projects/")[1] ?? "";
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(projectHistory[projectId as keyof typeof projectHistory] ?? { messages: [] }),
    });
  });

  await page.goto("/");

  await page.getByText("Session 1").click();
  await expect(page.getByText("Parsed request intent")).toBeVisible();
  await expect(page.getByText("The system identified the request type and selected the execution path.")).toBeVisible();
  await expect(page.getByText("@data_analysis")).toBeVisible();
  await expect(page.getByText("Step 1/4")).toBeVisible();

  await page.getByText("Session 2").click();
  await expect(page.getByText("Loaded runtime context")).toBeVisible();
  await expect(page.getByText("Second project context ready.")).toBeVisible();
  await expect(page.getByText("@deep_survey")).toBeVisible();

  await page.reload();

  await page.getByText("Session 1").click();
  await expect(page.getByText("Parsed request intent")).toBeVisible();
  await expect(page.getByText("The system identified the request type and selected the execution path.")).toBeVisible();
  await expect(page.getByText("@data_analysis")).toBeVisible();
});
