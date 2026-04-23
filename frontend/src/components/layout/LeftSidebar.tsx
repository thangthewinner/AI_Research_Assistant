"use client";

import { useState, useEffect } from "react";
import { Button } from "@/components/ui/button";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Trash2, MessageSquare, Plus } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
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
  const [dialogOpen, setDialogOpen] = useState(false);
  const [newName, setNewName] = useState("");
  const [newTopic, setNewTopic] = useState("");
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
    if (!newName.trim()) return;
    setCreating(true);
    try {
      const result = await createProject(newName.trim(), newTopic.trim());
      await load();
      setDialogOpen(false);
      setNewName("");
      setNewTopic("");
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
        <Dialog open={dialogOpen} onOpenChange={setDialogOpen}>
          <DialogTrigger className="inline-flex shrink-0 items-center justify-center border border-transparent bg-clip-padding font-medium whitespace-nowrap transition-all outline-none select-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50 active:not-aria-[haspopup]:translate-y-px disabled:pointer-events-none disabled:opacity-50 aria-invalid:border-destructive aria-invalid:ring-3 aria-invalid:ring-destructive/20 dark:aria-invalid:border-destructive/50 dark:aria-invalid:ring-destructive/40 [&_svg]:pointer-events-none [&_svg]:shrink-0 bg-primary text-primary-foreground [a]:hover:bg-primary/80 h-7 rounded-[min(var(--radius-md),12px)] px-2.5 text-[0.8rem] gap-1">
            <Plus className="w-4 h-4" />
            New
          </DialogTrigger>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>New Research Session</DialogTitle>
            </DialogHeader>
            <div className="flex flex-col gap-3">
              <div>
                <label className="text-xs font-medium text-slate-600 mb-1 block">Name</label>
                <Input
                  value={newName}
                  onChange={(e) => setNewName(e.target.value)}
                  placeholder="e.g. My Research Project"
                  onKeyDown={(e) => e.key === "Enter" && handleCreate()}
                />
              </div>
              <div>
                <label className="text-xs font-medium text-slate-600 mb-1 block">Topic</label>
                <Input
                  value={newTopic}
                  onChange={(e) => setNewTopic(e.target.value)}
                  placeholder="e.g. AI safety in LLM reasoning"
                />
              </div>
              <Button onClick={handleCreate} disabled={creating || !newName.trim()}>
                {creating ? "Creating..." : "Create"}
              </Button>
            </div>
          </DialogContent>
        </Dialog>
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
