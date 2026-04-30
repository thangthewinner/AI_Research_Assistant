"use client";

import { useState, useEffect } from "react";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { MessageSquare, PanelLeftClose, PanelLeftOpen, Plus, Trash2 } from "lucide-react";
import { createProject, deleteProject as apiDeleteProject, fetchProjects } from "@/lib/api";

interface Project {
  uuid: string;
  name: string;
  topic: string;
  status: string;
}

interface LeftSidebarProps {
  activeProject: string | null;
  onSelectProject: (uuid: string) => void;
  refresh: number;
  collapsed: boolean;
  onToggleCollapsed: () => void;
}

function mapProjects(rows: unknown[]): Project[] {
  return rows.map((r) => ({
    uuid: (r as unknown[])[0] as string,
    name: (r as unknown[])[1] as string,
    topic: (r as unknown[])[2] as string,
    status: (r as unknown[])[3] as string,
  }));
}

export function LeftSidebar({
  activeProject,
  onSelectProject,
  refresh,
  collapsed,
  onToggleCollapsed,
}: LeftSidebarProps) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [creating, setCreating] = useState(false);

  const load = async () => {
    try {
      const rows = await fetchProjects();
      setProjects(mapProjects(rows));
    } catch (err) {
      console.error("Failed to load projects:", err);
    }
  };

  useEffect(() => {
    let cancelled = false;

    async function loadProjects() {
      try {
        const rows = await fetchProjects();
        if (!cancelled) {
          setProjects(mapProjects(rows));
        }
      } catch (err) {
        console.error("Failed to load projects:", err);
      }
    }

    void loadProjects();

    return () => {
      cancelled = true;
    };
  }, [refresh]);

  const handleDelete = async (uuid: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await apiDeleteProject(uuid);
      await load();
      if (activeProject === uuid) {
        onSelectProject("");
      }
    } catch (err) {
      console.error("Failed to delete project:", err);
    }
  };

  const handleCreate = async () => {
    const name = `Session ${new Date().toLocaleString("vi-VN", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      day: "2-digit",
      month: "2-digit",
    })}`;
    setCreating(true);
    try {
      const result = await createProject(name, "");
      await load();
      if (result.uuid) {
        onSelectProject(result.uuid);
      }
    } catch (err) {
      console.error("Failed to create project:", err);
    } finally {
      setCreating(false);
    }
  };

  if (collapsed) {
    return (
      <div className="flex h-full flex-col items-center gap-3 p-2">
        <Button type="button" variant="ghost" size="icon" onClick={onToggleCollapsed} aria-label="Expand Sessions">
          <PanelLeftOpen className="h-4 w-4" />
        </Button>
        <Button type="button" variant="ghost" size="icon" onClick={handleCreate} disabled={creating} aria-label="New Session">
          <Plus className="h-4 w-4" />
        </Button>
        <div className="mt-2 flex flex-col gap-2">
          {projects.map((project) => (
            <button
              key={project.uuid}
              type="button"
              onClick={() => onSelectProject(project.uuid)}
              className={`rounded border p-2 ${activeProject === project.uuid ? "border-indigo-200 bg-indigo-50" : "border-transparent hover:bg-slate-50"}`}
              aria-label={project.name}
            >
              <MessageSquare className="h-4 w-4 text-slate-500" />
            </button>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col gap-4 p-4">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Sessions</h2>
        <div className="flex items-center gap-1">
          <Button type="button" variant="ghost" size="icon" onClick={onToggleCollapsed} aria-label="Collapse Sessions">
            <PanelLeftClose className="h-4 w-4" />
          </Button>
          <Button variant="default" size="sm" className="h-7 gap-1" onClick={handleCreate} disabled={creating}>
            <Plus className="h-4 w-4" />
            New
          </Button>
        </div>
      </div>
      <ScrollArea className="flex-1">
        <div className="flex flex-col gap-2">
          {projects.length === 0 && (
            <div className="py-4 text-center text-sm text-slate-400">
              No sessions yet.
              <br />
              Start chatting to create one.
            </div>
          )}
          {projects.map((p) => (
            <div
              key={p.uuid}
              onClick={() => onSelectProject(p.uuid)}
              className={`flex cursor-pointer items-center justify-between rounded border p-2 ${
                activeProject === p.uuid ? "border-indigo-200 bg-indigo-50" : "hover:bg-slate-50"
              }`}
            >
              <div className="min-w-0 flex items-center gap-2">
                <MessageSquare className="h-4 w-4 shrink-0 text-slate-400" />
                <div className="min-w-0">
                  <div className="truncate text-sm font-medium">{p.name}</div>
                  <div className="text-xs text-slate-500">{p.status}</div>
                </div>
              </div>
              <Button variant="ghost" size="icon" className="h-7 w-7 shrink-0" onClick={(e) => handleDelete(p.uuid, e)}>
                <Trash2 className="h-4 w-4" />
              </Button>
            </div>
          ))}
        </div>
      </ScrollArea>
    </div>
  );
}
