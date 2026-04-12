import React, { useCallback, useEffect, useRef, useState } from "react";

const API = "http://localhost:8000";

// ── Types ─────────────────────────────────────────────────────────────────────

interface FileRecord {
  file_id: string;
  filename: string;
  status: "pending" | "ingesting" | "ready" | "failed";
  source: string;
  error_message?: string;
}

interface SubfolderNode {
  subfolder_id: string;
  name: string;
  files: FileRecord[];
}

interface ProjectNode {
  project_id: string;
  name: string;
  root_files: FileRecord[];
  subfolders: SubfolderNode[];
}

interface Scope {
  projects: string[];
  subfolders: string[]; // "project/subfolder"
}

// ── Status badge ──────────────────────────────────────────────────────────────

const STATUS_ICON: Record<string, string> = {
  pending: "⏸",
  ingesting: "⟳",
  ready: "✓",
  failed: "✗",
};

const STATUS_COLOR: Record<string, string> = {
  pending: "#888",
  ingesting: "#f0a500",
  ready: "#22c55e",
  failed: "#ef4444",
};

function StatusBadge({ status }: { status: string }) {
  return (
    <span style={{ color: STATUS_COLOR[status] ?? "#888", marginRight: 4, fontSize: 12 }}>
      {STATUS_ICON[status] ?? "?"}
    </span>
  );
}

// ── Main component ────────────────────────────────────────────────────────────

export default function FilePanel() {
  const [tree, setTree] = useState<ProjectNode[]>([]);
  const [scope, setScope] = useState<Scope>({ projects: [], subfolders: [] });
  const [newProjectName, setNewProjectName] = useState("");
  const [newSubfolderNames, setNewSubfolderNames] = useState<Record<string, string>>({});
  const [expandedProjects, setExpandedProjects] = useState<Set<string>>(new Set());
  const [processing, setProcessing] = useState<Set<string>>(new Set());
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const fetchTree = useCallback(async () => {
    try {
      const res = await fetch(`${API}/tree`);
      const data: ProjectNode[] = await res.json();
      setTree(data);
    } catch {
      // silently ignore fetch errors during polling
    }
  }, []);

  useEffect(() => {
    fetchTree();
    pollRef.current = setInterval(fetchTree, 5000);
    return () => { if (pollRef.current) clearInterval(pollRef.current); };
  }, [fetchTree]);

  // Push scope to API whenever it changes so Chainlit can read it
  useEffect(() => {
    fetch(`${API}/scope`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(scope),
    }).catch(() => {});
  }, [scope]);

  // ── Scope toggling ─────────────────────────────────────────────────────────

  function toggleProject(name: string) {
    setScope((prev) => {
      const isOn = prev.projects.includes(name);
      return isOn
        ? { ...prev, projects: prev.projects.filter((p) => p !== name) }
        : { ...prev, projects: [...prev.projects, name] };
    });
  }

  function toggleSubfolder(project: string, subfolder: string) {
    const key = `${project}/${subfolder}`;
    setScope((prev) => {
      const isOn = prev.subfolders.includes(key);
      return isOn
        ? { ...prev, subfolders: prev.subfolders.filter((s) => s !== key) }
        : { ...prev, subfolders: [...prev.subfolders, key] };
    });
  }

  // ── Project creation ───────────────────────────────────────────────────────

  async function createProject() {
    const name = newProjectName.trim();
    if (!name) return;
    await fetch(`${API}/projects`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    });
    setNewProjectName("");
    setExpandedProjects((prev) => new Set([...prev, name]));
    await fetchTree();
  }

  // ── Subfolder creation ─────────────────────────────────────────────────────

  async function createSubfolder(project: string) {
    const name = (newSubfolderNames[project] ?? "").trim();
    if (!name) return;
    await fetch(`${API}/projects/${encodeURIComponent(project)}/subfolders`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    });
    setNewSubfolderNames((prev) => ({ ...prev, [project]: "" }));
    await fetchTree();
  }

  // ── File upload ────────────────────────────────────────────────────────────

  async function handleUpload(project: string, subfolder: string, files: FileList) {
    const form = new FormData();
    Array.from(files).forEach((f) => form.append("files", f));
    await fetch(
      `${API}/projects/${encodeURIComponent(project)}/upload?subfolder=${encodeURIComponent(subfolder)}`,
      { method: "POST", body: form }
    );
    await fetchTree();
  }

  // ── Process ────────────────────────────────────────────────────────────────

  async function processFiles(project: string, subfolder?: string) {
    const key = subfolder ? `${project}/${subfolder}` : project;
    setProcessing((prev) => new Set([...prev, key]));
    await fetch(`${API}/process`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ project, subfolder: subfolder ?? null }),
    });
    setProcessing((prev) => { const n = new Set(prev); n.delete(key); return n; });
    await fetchTree();
  }

  // ── Retry ──────────────────────────────────────────────────────────────────

  async function retryFile(fileId: string) {
    await fetch(`${API}/files/${fileId}/retry`, { method: "POST" });
    await fetchTree();
  }

  // ── Render ─────────────────────────────────────────────────────────────────

  function hasPending(files: FileRecord[]) {
    return files.some((f) => f.status === "pending");
  }

  return (
    <div style={styles.panel}>
      <div style={styles.header}>Projects</div>

      {/* New project input */}
      <div style={styles.newRow}>
        <input
          style={styles.input}
          placeholder="New project name"
          value={newProjectName}
          onChange={(e) => setNewProjectName(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && createProject()}
        />
        <button style={styles.btn} onClick={createProject}>+</button>
      </div>

      {/* Project tree */}
      <div style={styles.tree}>
        {tree.map((project) => {
          const isExpanded = expandedProjects.has(project.name);
          const projectChecked = scope.projects.includes(project.name);
          const allFiles = [...project.root_files, ...project.subfolders.flatMap((s) => s.files)];
          const pendingCount = allFiles.filter((f) => f.status === "pending").length;
          const processingKey = project.name;

          return (
            <div key={project.project_id} style={styles.projectBlock}>
              {/* Project row */}
              <div style={styles.projectRow}>
                <input
                  type="checkbox"
                  checked={projectChecked}
                  onChange={() => toggleProject(project.name)}
                  style={{ marginRight: 6 }}
                />
                <span
                  style={styles.projectName}
                  onClick={() =>
                    setExpandedProjects((prev) => {
                      const n = new Set(prev);
                      n.has(project.name) ? n.delete(project.name) : n.add(project.name);
                      return n;
                    })
                  }
                >
                  {isExpanded ? "▾" : "▸"} {project.name}
                </span>
                {pendingCount > 0 && (
                  <button
                    style={styles.processBtn}
                    onClick={() => processFiles(project.name)}
                    disabled={processing.has(processingKey)}
                  >
                    {processing.has(processingKey) ? "Processing…" : `Process (${pendingCount})`}
                  </button>
                )}
              </div>

              {isExpanded && (
                <div style={styles.projectContent}>
                  {/* Root files */}
                  {project.root_files.map((f) => (
                    <FileRow key={f.file_id} file={f} onRetry={retryFile} />
                  ))}

                  {/* Upload to root */}
                  <UploadButton label="Upload files" onUpload={(files) => handleUpload(project.name, "", files)} />

                  {/* Subfolders */}
                  {project.subfolders.map((sf) => {
                    const sfKey = `${project.name}/${sf.name}`;
                    const sfChecked = scope.subfolders.includes(sfKey);
                    const sfPending = sf.files.filter((f) => f.status === "pending").length;

                    return (
                      <div key={sf.subfolder_id} style={styles.subfolderBlock}>
                        <div style={styles.subfolderRow}>
                          <input
                            type="checkbox"
                            checked={sfChecked}
                            onChange={() => toggleSubfolder(project.name, sf.name)}
                            style={{ marginRight: 6 }}
                          />
                          <span style={styles.subfolderName}>📁 {sf.name}</span>
                          {sfPending > 0 && (
                            <button
                              style={styles.processBtn}
                              onClick={() => processFiles(project.name, sf.name)}
                              disabled={processing.has(sfKey)}
                            >
                              {processing.has(sfKey) ? "Processing…" : `Process (${sfPending})`}
                            </button>
                          )}
                        </div>
                        {sf.files.map((f) => (
                          <FileRow key={f.file_id} file={f} onRetry={retryFile} indent={24} />
                        ))}
                        <UploadButton
                          label="Upload files"
                          onUpload={(files) => handleUpload(project.name, sf.name, files)}
                          indent={24}
                        />
                      </div>
                    );
                  })}

                  {/* New subfolder */}
                  <div style={{ ...styles.newRow, marginTop: 6, paddingLeft: 12 }}>
                    <input
                      style={styles.input}
                      placeholder="New subfolder"
                      value={newSubfolderNames[project.name] ?? ""}
                      onChange={(e) =>
                        setNewSubfolderNames((prev) => ({ ...prev, [project.name]: e.target.value }))
                      }
                      onKeyDown={(e) => e.key === "Enter" && createSubfolder(project.name)}
                    />
                    <button style={styles.btn} onClick={() => createSubfolder(project.name)}>+</button>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Active scope indicator */}
      {(scope.projects.length > 0 || scope.subfolders.length > 0) && (
        <div style={styles.scopeBar}>
          <span style={{ fontSize: 11, color: "#94a3b8" }}>Active: </span>
          <span style={{ fontSize: 11, color: "#22c55e" }}>
            {[...scope.projects, ...scope.subfolders].join(", ")}
          </span>
        </div>
      )}
    </div>
  );
}

// ── Sub-components ────────────────────────────────────────────────────────────

function FileRow({
  file,
  onRetry,
  indent = 12,
}: {
  file: FileRecord;
  onRetry: (id: string) => void;
  indent?: number;
}) {
  return (
    <div style={{ ...styles.fileRow, paddingLeft: indent }}>
      <StatusBadge status={file.status} />
      <span style={styles.fileName} title={file.error_message}>
        {file.filename}
      </span>
      {file.status === "failed" && (
        <button style={styles.retryBtn} onClick={() => onRetry(file.file_id)}>
          retry
        </button>
      )}
    </div>
  );
}

function UploadButton({
  label,
  onUpload,
  indent = 12,
}: {
  label: string;
  onUpload: (files: FileList) => void;
  indent?: number;
}) {
  const ref = useRef<HTMLInputElement>(null);
  return (
    <div style={{ paddingLeft: indent, marginTop: 4 }}>
      <input
        ref={ref}
        type="file"
        multiple
        accept=".txt,.vtt,.srt,.docx"
        style={{ display: "none" }}
        onChange={(e) => e.target.files && onUpload(e.target.files)}
      />
      <button style={styles.uploadBtn} onClick={() => ref.current?.click()}>
        ↑ {label}
      </button>
    </div>
  );
}

// ── Styles ────────────────────────────────────────────────────────────────────

const styles: Record<string, React.CSSProperties> = {
  panel: {
    fontFamily: "system-ui, sans-serif",
    background: "#0f172a",
    color: "#e2e8f0",
    height: "100vh",
    display: "flex",
    flexDirection: "column",
    padding: "12px 8px",
    boxSizing: "border-box",
    overflowY: "auto",
    minWidth: 220,
  },
  header: {
    fontSize: 13,
    fontWeight: 700,
    color: "#94a3b8",
    textTransform: "uppercase",
    letterSpacing: 1,
    marginBottom: 10,
  },
  newRow: {
    display: "flex",
    gap: 4,
    marginBottom: 8,
  },
  input: {
    flex: 1,
    background: "#1e293b",
    border: "1px solid #334155",
    borderRadius: 4,
    color: "#e2e8f0",
    padding: "4px 8px",
    fontSize: 12,
  },
  btn: {
    background: "#334155",
    border: "none",
    borderRadius: 4,
    color: "#e2e8f0",
    cursor: "pointer",
    padding: "4px 10px",
    fontSize: 14,
  },
  tree: {
    flex: 1,
  },
  projectBlock: {
    marginBottom: 6,
  },
  projectRow: {
    display: "flex",
    alignItems: "center",
    padding: "4px 0",
    gap: 4,
  },
  projectName: {
    flex: 1,
    fontWeight: 600,
    fontSize: 13,
    cursor: "pointer",
    userSelect: "none",
  },
  projectContent: {
    paddingLeft: 12,
    borderLeft: "1px solid #1e293b",
    marginLeft: 8,
  },
  subfolderBlock: {
    marginTop: 4,
  },
  subfolderRow: {
    display: "flex",
    alignItems: "center",
    padding: "2px 0",
    gap: 4,
  },
  subfolderName: {
    flex: 1,
    fontSize: 12,
    color: "#94a3b8",
  },
  fileRow: {
    display: "flex",
    alignItems: "center",
    padding: "2px 0",
    gap: 4,
    fontSize: 12,
  },
  fileName: {
    flex: 1,
    overflow: "hidden",
    textOverflow: "ellipsis",
    whiteSpace: "nowrap",
    color: "#cbd5e1",
  },
  processBtn: {
    background: "#1d4ed8",
    border: "none",
    borderRadius: 4,
    color: "#fff",
    cursor: "pointer",
    fontSize: 11,
    padding: "2px 8px",
    whiteSpace: "nowrap",
  },
  retryBtn: {
    background: "#7f1d1d",
    border: "none",
    borderRadius: 4,
    color: "#fca5a5",
    cursor: "pointer",
    fontSize: 10,
    padding: "1px 6px",
  },
  uploadBtn: {
    background: "#1e293b",
    border: "1px dashed #334155",
    borderRadius: 4,
    color: "#94a3b8",
    cursor: "pointer",
    fontSize: 11,
    padding: "3px 8px",
    width: "100%",
  },
  scopeBar: {
    borderTop: "1px solid #1e293b",
    paddingTop: 8,
    marginTop: 8,
  },
};
