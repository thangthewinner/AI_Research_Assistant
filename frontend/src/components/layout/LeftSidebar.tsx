"use client";

import { useState, useEffect } from "react";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Trash2, MessageSquare, Plus } from "lucide-react";
import {
  fetchProjects,
  createProject,
  deleteProject as apiDeleteProject,
} from "@/lib/api";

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
}

export function LeftSidebar({ activeProject, onSelectProject, refresh }: LeftSidebarProps) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [creating, setCreating] = useState(false);

  const load = async () => {
    try {
      const rows = await fetchProjects();
      setProjects(
        rows.map((r: unknown[]) => ({
          uuid: r[0] as string,
          name: r[1] as string,
          topic: r[2] as string,
          status: r[3] as string,
        }))
      );
    } catch (err) {
      console.error("Failed to load projects:", err);
    }
  };

  useEffect(() => {
    load();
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

  return (
    <div className="flex flex-col h-full p-4 gap-4">
      <div className="flex items-center justify-between">
        <h2 className="font-semibold text-lg">Sessions</h2>
        <Button
          variant="default"
          size="sm"
          className="h-7 gap-1"
          onClick={handleCreate}
          disabled={creating}
        >
          <Plus className="w-4 h-4" />
          New
        </Button>
      </div>
      <ScrollArea className="flex-1">
        <div className="flex flex-col gap-2">
          {projects.length === 0 && (
            <div className="text-sm text-slate-400 text-center py-4">
              No sessions yet.
              <br />
              Start chatting to create one.
            </div>
          )}
          {projects.map((p) => (
            <div
              key={p.uuid}
              onClick={() => onSelectProject(p.uuid)}
              className={`p-2 rounded border cursor-pointer flex justify-between items-center ${
                activeProject === p.uuid
                  ? "bg-indigo-50 border-indigo-200"
                  : "hover:bg-slate-50"
              }`}
            >
              <div className="min-w-0 flex items-center gap-2">
                <MessageSquare className="w-4 h-4 text-slate-400 shrink-0" />
                <div className="min-w-0">
                  <div className="font-medium truncate text-sm">{p.name}</div>
                  <div className="text-xs text-slate-500">{p.status}</div>
                </div>
              </div>
              <Button
                variant="ghost"
                size="icon"
                className="h-7 w-7 shrink-0"
                onClick={(e) => handleDelete(p.uuid, e)}
              >
                <Trash2 className="w-4 h-4" />
              </Button>
            </div>
          ))}
        </div>
      </ScrollArea>
    </div>
  );
}
