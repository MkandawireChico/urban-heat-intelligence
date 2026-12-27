import { useCallback, useEffect, useState } from "react";
import { AlertCircle, CheckCircle2, Database, FileUp, Globe, Lock, RefreshCw, Trash2 } from "lucide-react";
import { supabase, useAuth } from "./auth/AuthContext";

const BUCKET = "uhi-datasets";
const MAX_FILE_BYTES = 45 * 1024 * 1024;
const DATASET_GROUPS = [
  { value: "boundaries", label: "Study boundaries" },
  { value: "worldpop", label: "WorldPop population" },
  { value: "landsat", label: "Landsat surface temperature" },
  { value: "sentinel2", label: "Sentinel-2 vegetation" },
  { value: "worldcover", label: "ESA WorldCover" },
  { value: "osm", label: "OpenStreetMap context" },
  { value: "integrated", label: "Integrated planning-area outputs" },
  { value: "other", label: "Other supporting data" },
] as const;
const ALLOWED_EXTENSIONS = [".geojson", ".json", ".csv", ".tif", ".tiff", ".gpkg", ".parquet", ".zip"];

type StorageObject = {
  name: string;
  id: string | null;
  updated_at?: string;
  created_at?: string;
  metadata?: { size?: number; mimetype?: string } | null;
};

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function safeFilename(name: string): string {
  const cleaned = name.normalize("NFKD").replace(/[^A-Za-z0-9._-]+/g, "_").replace(/^[-_.]+/, "");
  return cleaned.slice(-120) || "dataset";
}

async function sha256(file: File): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  return Array.from(new Uint8Array(digest), byte => byte.toString(16).padStart(2, "0")).join("");
}

export default function DatasetStorageWorkbench() {
  const { isPlatformAdmin } = useAuth();
  const [datasetGroup, setDatasetGroup] = useState<string>("boundaries");
  const [files, setFiles] = useState<File[]>([]);
  const [incoming, setIncoming] = useState<StorageObject[]>([]);
  const [published, setPublished] = useState<StorageObject[]>([]);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [busyPath, setBusyPath] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    const storage = supabase.storage.from(BUCKET);
    const [incomingResult, publishedResult] = await Promise.all([
      storage.list(`incoming/${datasetGroup}`, { limit: 100, sortBy: { column: "updated_at", order: "desc" } }),
      storage.list(`published/${datasetGroup}`, { limit: 100, sortBy: { column: "updated_at", order: "desc" } }),
    ]);
    if (incomingResult.error || publishedResult.error) {
      setError(incomingResult.error?.message || publishedResult.error?.message || "Storage listing failed.");
      setIncoming([]);
      setPublished([]);
    } else {
      setIncoming((incomingResult.data ?? []).filter(item => item.id !== null) as StorageObject[]);
      setPublished((publishedResult.data ?? []).filter(item => item.id !== null) as StorageObject[]);
    }
    setLoading(false);
  }, [datasetGroup]);

  useEffect(() => {
    if (isPlatformAdmin) void refresh();
  }, [isPlatformAdmin, refresh]);

  async function uploadSelected() {
    if (!files.length || !isPlatformAdmin) return;
    setUploading(true);
    setError("");
    setNotice("");
    const storage = supabase.storage.from(BUCKET);
    let uploaded = 0;
    try {
      for (const file of files) {
        if (file.size > MAX_FILE_BYTES) {
          throw new Error(`${file.name} is larger than the 45 MB upload limit. Clip or compress the file before uploading.`);
        }
        const lowerName = file.name.toLowerCase();
        if (!ALLOWED_EXTENSIONS.some(extension => lowerName.endsWith(extension))) {
          throw new Error(`${file.name} has an unsupported format. Use GeoJSON, JSON, CSV, GeoTIFF, GeoPackage, Parquet or ZIP.`);
        }
        const digest = await sha256(file);
        const objectName = `${digest}-${safeFilename(file.name)}`;
        const path = `incoming/${datasetGroup}/${objectName}`;
        const { error: uploadError } = await storage.upload(path, file, {
          cacheControl: "3600",
          contentType: file.type || "application/octet-stream",
          upsert: false,
        });
        if (uploadError) throw new Error(`Upload failed for ${file.name}: ${uploadError.message}`);
        uploaded += 1;
      }
      setNotice(`${uploaded} file${uploaded === 1 ? "" : "s"} uploaded to the private intake area. Uploading does not approve the data for analysis.`);
      setFiles([]);
      const input = document.getElementById("uhi-dataset-files") as HTMLInputElement | null;
      if (input) input.value = "";
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Dataset upload failed.");
      if (uploaded) setNotice(`${uploaded} file${uploaded === 1 ? "" : "s"} uploaded before the error. Review the intake list.`);
      await refresh();
    } finally {
      setUploading(false);
    }
  }

  async function publishObject(object: StorageObject) {
    const source = `incoming/${datasetGroup}/${object.name}`;
    const destination = `published/${datasetGroup}/${object.name}`;
    setBusyPath(source);
    setError("");
    setNotice("");
    const { error: moveError } = await supabase.storage.from(BUCKET).move(source, destination);
    if (moveError) setError(`Could not publish ${object.name}: ${moveError.message}`);
    else setNotice("Object moved to the read-only published area. This is a storage publication step, not scientific approval.");
    setBusyPath(null);
    await refresh();
  }

  async function deleteIncoming(object: StorageObject) {
    const path = `incoming/${datasetGroup}/${object.name}`;
    if (!window.confirm(`Delete ${object.name} from the private intake area?`)) return;
    setBusyPath(path);
    setError("");
    const { error: removeError } = await supabase.storage.from(BUCKET).remove([path]);
    if (removeError) setError(`Could not delete ${object.name}: ${removeError.message}`);
    else setNotice("Private intake object deleted.");
    setBusyPath(null);
    await refresh();
  }

  if (!isPlatformAdmin) return null;

  return (
    <div className="data-storage-workbench">
      <section className="panel data-storage-panel">
        <div className="data-storage-heading">
          <div><span className="eyebrow">SUPABASE STORAGE</span><h2>Dataset storage</h2><p>Upload compact, Blantyre-clipped data products. Original source archives stay unchanged and are not replaced by these uploads.</p></div>
          <span className="data-storage-icon"><Database size={20}/></span>
        </div>
        <div className="data-storage-notice"><Lock size={16}/><span>Private bucket: <strong>{BUCKET}</strong>. Only platform administrators manage intake files. Published files are readable by the map application.</span></div>
        <div className="data-storage-form">
          <label htmlFor="uhi-dataset-group">Dataset group</label>
          <select id="uhi-dataset-group" value={datasetGroup} onChange={event => setDatasetGroup(event.target.value)}>
            {DATASET_GROUPS.map(group => <option key={group.value} value={group.value}>{group.label}</option>)}
          </select>
          <label htmlFor="uhi-dataset-files">Select data files</label>
          <input id="uhi-dataset-files" type="file" multiple accept={ALLOWED_EXTENSIONS.join(",")} onChange={event => setFiles(Array.from(event.target.files ?? []))}/>
          <p className="data-storage-help">Maximum 45 MB per file on the current Free plan. Supported formats: GeoJSON, JSON, CSV, GeoTIFF, GeoPackage, Parquet and ZIP. Files are SHA-256 hashed before upload.</p>
          {files.length > 0 && <div className="data-storage-selection">{files.map(file => <div key={`${file.name}-${file.size}`}><span>{file.name}</span><span>{formatBytes(file.size)}</span></div>)}</div>}
          <div className="data-storage-actions">
            <button type="button" className="button button--primary" onClick={uploadSelected} disabled={!files.length || uploading}><FileUp size={15}/>{uploading ? "Uploading…" : `Upload ${files.length || ""} file${files.length === 1 ? "" : "s"}`}</button>
            <button type="button" className="button button--secondary" onClick={() => void refresh()} disabled={loading}><RefreshCw size={15}/>{loading ? "Refreshing…" : "Refresh files"}</button>
          </div>
        </div>
        {error && <div className="data-storage-message data-storage-message--error" role="alert"><AlertCircle size={16}/><span>{error}</span></div>}
        {notice && <div className="data-storage-message data-storage-message--success" role="status"><CheckCircle2 size={16}/><span>{notice}</span></div>}
      </section>

      <section className="panel data-storage-panel">
        <div className="data-storage-list-heading"><div><h3>Private intake</h3><p>Files uploaded for review. Nothing here is automatically used in maps.</p></div><span>{incoming.length} files</span></div>
        {loading ? <p className="data-storage-empty">Loading storage objects…</p> : incoming.length === 0 ? <p className="data-storage-empty">No intake files in this group.</p> : <div className="data-storage-list">{incoming.map(object => <div className="data-storage-item" key={object.name}><div className="data-storage-file"><Database size={16}/><div><strong>{object.name}</strong><span>{formatBytes(object.metadata?.size ?? 0)} · Private intake</span></div></div><div className="data-storage-item-actions"><button type="button" className="button button--secondary" disabled={busyPath !== null} onClick={() => void publishObject(object)}><Globe size={14}/>{busyPath === `incoming/${datasetGroup}/${object.name}` ? "Publishing…" : "Publish"}</button><button type="button" className="button button--secondary" disabled={busyPath !== null} aria-label={`Delete ${object.name}`} onClick={() => void deleteIncoming(object)}><Trash2 size={14}/></button></div></div>)}</div>}
      </section>

      <section className="panel data-storage-panel">
        <div className="data-storage-list-heading"><div><h3>Published objects</h3><p>Read-only objects available to the application. Publication does not mean scientific validation.</p></div><span>{published.length} files</span></div>
        {published.length === 0 ? <p className="data-storage-empty">No published files in this group.</p> : <div className="data-storage-list">{published.map(object => <div className="data-storage-item" key={object.name}><div className="data-storage-file"><Globe size={16}/><div><strong>{object.name}</strong><span>{formatBytes(object.metadata?.size ?? 0)} · Published for read access</span></div></div><span className="data-storage-published">Published</span></div>)}</div>}
      </section>
    </div>
  );
}
