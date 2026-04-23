"use client";

import { useState, useEffect, useCallback } from "react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Button } from "@/components/ui/button";
import { FileText, Activity, Trash2 } from "lucide-react";
import { fetchFiles, fetchFile, deleteFile } from "@/lib/api";

interface RightPanelProps {
  activeProject: string | null;
  logs: string[];
}

export function RightPanel({ activeProject, logs }: RightPanelProps) {
  const [files, setFiles] = useState<{ name: string; path: string; size: number; ext: string }[]>([]);
  const [selectedFile, setSelectedFile] = useState<string | null>(null);
  const [fileContent, setFileContent] = useState<string>("");

  const loadFiles = useCallback(async () => {
    if (!activeProject) {
      setFiles([]);
      return;
    }
    try {
      const data = await fetchFiles(activeProject);
      setFiles(data.files || []);
    } catch (err) {
      console.error("Failed to load files:", err);
      setFiles([]);
    }
  }, [activeProject]);

  useEffect(() => {
    loadFiles();
    setSelectedFile(null);
    setFileContent("");
  }, [loadFiles]);

  const handleSelectFile = async (path: string) => {
    if (!activeProject) return;
    setSelectedFile(path);
    try {
      const data = await fetchFile(activeProject, path);
      setFileContent(data.content || "(empty file)");
    } catch (err) {
      setFileContent("Error loading file: " + (err as Error).message);
    }
  };

  const handleDeleteFile = async (path: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!activeProject) return;
    try {
      await deleteFile(activeProject, path);
      if (selectedFile === path) {
        setSelectedFile(null);
        setFileContent("");
      }
      await loadFiles();
    } catch (err) {
      console.error("Failed to delete file:", err);
    }
  };

  return (
    <Tabs defaultValue="files" className="flex flex-col h-full">
      <TabsList className="mx-4 mt-4">
        <TabsTrigger value="files">
          <FileText className="w-4 h-4 mr-1" /> Files
        </TabsTrigger>
        <TabsTrigger value="log">
          <Activity className="w-4 h-4 mr-1" /> Log
        </TabsTrigger>
      </TabsList>
      <TabsContent value="files" className="flex-1 px-4 pb-4 flex flex-col min-h-0">
        <ScrollArea className="flex-1">
          <div className="flex flex-col gap-1 mt-2">
            {files.length === 0 && (
              <div className="text-sm text-slate-500">No files yet.</div>
            )}
            {files.map((f) => (
              <div
                key={f.path}
                onClick={() => handleSelectFile(f.path)}
                className={`flex justify-between items-center p-2 rounded cursor-pointer text-sm ${
                  selectedFile === f.path
                    ? "bg-indigo-50 border border-indigo-200"
                    : "hover:bg-slate-50 border border-transparent"
                }`}
              >
                <span className="truncate" title={f.path}>
                  {f.name}
                </span>
                <Button
                  variant="ghost"
                  size="icon"
                  className="h-6 w-6 shrink-0"
                  onClick={(e) => handleDeleteFile(f.path, e)}
                >
                  <Trash2 className="w-3 h-3" />
                </Button>
              </div>
            ))}
          </div>
        </ScrollArea>
        {selectedFile && (
          <div className="mt-2 border rounded p-2 bg-slate-50 flex flex-col min-h-0">
            <div className="text-xs font-medium text-slate-600 mb-1 truncate">
              {selectedFile}
            </div>
            <ScrollArea className="flex-1">
              <pre className="text-xs whitespace-pre-wrap break-all">
                {fileContent}
              </pre>
            </ScrollArea>
          </div>
        )}
      </TabsContent>
      <TabsContent value="log" className="flex-1 px-4 pb-4">
        <ScrollArea className="h-full">
          <div className="flex flex-col gap-1 mt-2">
            {logs.length === 0 && (
              <div className="text-sm text-slate-400">Process log will appear here.</div>
            )}
            {logs.map((log, i) => (
              <div key={i} className="text-sm text-slate-600 font-mono">
                {log}
              </div>
            ))}
          </div>
        </ScrollArea>
      </TabsContent>
    </Tabs>
  );
}
