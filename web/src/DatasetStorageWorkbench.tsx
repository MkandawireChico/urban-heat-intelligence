import { useCallback, useEffect, useRef, useState } from "react";
import { AlertCircle, CheckCircle2, CloudDownload, Database, FileUp, Globe, Lock, RefreshCw, Trash2 } from "lucide-react";
import { supabase, SUPABASE_PUBLISHABLE_KEY, SUPABASE_URL, useAuth } from "./auth/AuthContext";

const BUCKET = "uhi-datasets";
const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";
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

function validateStorageObjects(value: unknown, label: string): StorageObject[] {
  if (!Array.isArray(value)) throw new Error(`Storage returned an invalid ${label} listing.`);
  const rows = value.filter((entry: unknown) => {
    if (typeof entry !== "object" || entry === null || Array.isArray(entry)) {
      throw new Error(`Storage returned an invalid ${label} record.`);
    }
    const row = entry as Record<string, unknown>;
    if (row.id === null) return false;
    const validDate = (date: unknown) => date === undefined || date === null ||
      (typeof date === "string" && !Number.isNaN(Date.parse(date)));
    const metadataValid = row.metadata === undefined || row.metadata === null ||
      (typeof row.metadata === "object" && !Array.isArray(row.metadata) &&
        (("size" in row.metadata) === false ||
          (Number.isSafeInteger((row.metadata as Record<string, unknown>).size) &&
            ((row.metadata as Record<string, unknown>).size as number) >= 0)) &&
        (("mimetype" in row.metadata) === false ||
          typeof (row.metadata as Record<string, unknown>).mimetype === "string"));
    if (
      typeof row.id !== "string" || !row.id.trim() ||
      typeof row.name !== "string" || !row.name.trim() ||
      row.name === "." || row.name === ".." || /[\\/]/.test(row.name) ||
      !validDate(row.updated_at) || !validDate(row.created_at) || !metadataValid
    ) throw new Error(`Storage returned an invalid ${label} object record.`);
    return true;
  }) as Record<string, unknown>[];
  const names = rows.map(row => row.name as string);
  if (new Set(names).size !== names.length) {
    throw new Error(`Storage returned duplicate names in the ${label} listing.`);
  }
  return rows as unknown as StorageObject[];
}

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

function encodeTusMetadata(value: string): string {
  return btoa(unescape(encodeURIComponent(value)));
}

async function tusUpload(
  file: File,
  path: string,
  accessToken: string,
  onProgress: (percentage: number) => void,
): Promise<void> {
  const projectRef = new URL(SUPABASE_URL).hostname.split(".")[0];
  const endpoint = `https://${projectRef}.storage.supabase.co/storage/v1/upload/resumable`;
  const authHeaders = {
    authorization: `Bearer ${accessToken}`,
    apikey: SUPABASE_PUBLISHABLE_KEY,
  };
  const fingerprint = `uhi-tus:${path}:${file.size}:${file.lastModified}`;
  const validateUploadUrl = (value: string): string => {
    let parsed: URL;
    try {
      parsed = new URL(value, endpoint);
    } catch {
      throw new Error("Storage returned an invalid resumable upload URL.");
    }
    const expectedOrigin = new URL(endpoint).origin;
    if (
      parsed.origin !== expectedOrigin ||
      parsed.protocol !== "https:" ||
      !parsed.pathname.startsWith("/storage/v1/upload/resumable/")
    ) {
      throw new Error("Storage returned a resumable upload URL outside the configured project.");
    }
    return parsed.toString();
  };
  let uploadUrl = window.sessionStorage.getItem(fingerprint);
  if (uploadUrl) {
    try {
      uploadUrl = validateUploadUrl(uploadUrl);
    } catch {
      window.sessionStorage.removeItem(fingerprint);
      uploadUrl = null;
    }
  }

  if (!uploadUrl) {
    const metadata = [
      ["bucketName", BUCKET],
      ["objectName", path],
      ["contentType", file.type || "application/octet-stream"],
      ["cacheControl", "3600"],
      ["metadata", JSON.stringify({ upload_method: "tus_resumable" })],
    ].map(([key, value]) => `${key} ${encodeTusMetadata(value)}`).join(",");
    const response = await fetch(endpoint, {
      method: "POST",
      headers: {
        ...authHeaders,
        "Tus-Resumable": "1.0.0",
        "Upload-Length": String(file.size),
        "Upload-Metadata": metadata,
        "x-upsert": "false",
      },
    });
    if (!response.ok) {
      throw new Error(`Storage upload session failed (${response.status}): ${await response.text()}`);
    }
    const location = response.headers.get("Location");
    if (!location) throw new Error("Storage did not return a resumable upload URL.");
    uploadUrl = validateUploadUrl(location);
    window.sessionStorage.setItem(fingerprint, uploadUrl);
  }

  const readOffset = async (): Promise<number> => {
    const response = await fetch(uploadUrl, {
      method: "HEAD",
      headers: { ...authHeaders, "Tus-Resumable": "1.0.0" },
    });
    if (!response.ok) throw new Error(`Could not resume upload (${response.status}).`);
    const offset = Number(response.headers.get("Upload-Offset") ?? "0");
    if (!Number.isSafeInteger(offset) || offset < 0 || offset > file.size) {
      throw new Error("Storage returned an invalid resumable upload offset.");
    }
    return offset;
  };

  let offset = await readOffset();
  onProgress(Math.floor((offset / file.size) * 100));
  const chunkSize = 6 * 1024 * 1024;

  while (offset < file.size) {
    const chunk = file.slice(offset, Math.min(offset + chunkSize, file.size));
    let completed = false;
    let lastError: Error | null = null;

    for (let attempt = 0; attempt < 4 && !completed; attempt += 1) {
      try {
        const response = await fetch(uploadUrl, {
          method: "PATCH",
          headers: {
            ...authHeaders,
            "Tus-Resumable": "1.0.0",
            "Upload-Offset": String(offset),
            "Content-Type": "application/offset+octet-stream",
          },
          body: chunk,
        });
        if (response.status === 409) {
          const previousOffset = offset;
          const serverOffset = await readOffset();
          if (serverOffset <= previousOffset) {
            lastError = new Error(serverOffset < previousOffset
              ? "Storage upload offset moved backwards."
              : "Storage rejected the chunk without advancing the upload offset.");
            continue;
          }
          offset = serverOffset;
          completed = true;
        } else if (!response.ok) {
          throw new Error(`Storage chunk upload failed (${response.status}): ${await response.text()}`);
        } else {
          const previousOffset = offset;
          const nextOffset = Number(response.headers.get("Upload-Offset") ?? String(offset + chunk.size));
          if (!Number.isSafeInteger(nextOffset) || nextOffset <= previousOffset || nextOffset > file.size) {
            throw new Error("Storage returned an invalid chunk upload offset.");
          }
          offset = nextOffset;
          completed = true;
        }
      } catch (reason) {
        lastError = reason instanceof Error ? reason : new Error("Storage upload connection failed.");
        if (attempt === 3) break;
        await new Promise(resolve => window.setTimeout(resolve, [1000, 2500, 5000][attempt]));
        try {
          const previousOffset = offset;
          const serverOffset = await readOffset();
          if (serverOffset < previousOffset) {
            lastError = new Error("Storage upload offset moved backwards.");
            completed = false;
          } else {
            offset = serverOffset;
            completed = serverOffset > previousOffset;
            if (!completed) lastError = new Error("Upload retry did not advance the server offset.");
          }
        } catch {
          completed = false;
        }
      }
    }

    if (!completed) throw lastError ?? new Error("Storage upload could not resume.");
    onProgress(Math.min(100, Math.floor((offset / file.size) * 100)));
  }

  window.sessionStorage.removeItem(fingerprint);
  onProgress(100);
}

async function postStorageApi(path: string, body: Record<string, unknown>): Promise<Record<string, unknown>> {
  const { data: { session }, error: sessionError } = await supabase.auth.getSession();
  if (sessionError || !session?.access_token) {
    throw new Error("Your sign-in session has expired. Sign in again before continuing.");
  }
  const response = await fetch(`${API_BASE}${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${session.access_token}`,
    },
    body: JSON.stringify(body),
  });
  let payload: unknown;
  try { payload = await response.json(); } catch { payload = null; }
  const result = typeof payload === "object" && payload !== null && !Array.isArray(payload)
    ? payload as Record<string, unknown>
    : {};
  if (!response.ok) {
    const detail = typeof result.detail === "string" ? result.detail : "Dataset storage request failed.";
    throw new Error(detail);
  }
  if (!Object.keys(result).length) throw new Error("Dataset storage service returned an invalid response.");
  return result;
}

export default function DatasetStorageWorkbench() {
  const { isPlatformAdmin } = useAuth();
  const [datasetGroup, setDatasetGroup] = useState<string>("boundaries");
  const [files, setFiles] = useState<File[]>([]);
  const [incoming, setIncoming] = useState<StorageObject[]>([]);
  const [published, setPublished] = useState<StorageObject[]>([]);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [importingRepository, setImportingRepository] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [busyPath, setBusyPath] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const refreshRequest = useRef(0);
  const mutationInFlight = useRef(false);

  const refresh = useCallback(async () => {
    const requestId = ++refreshRequest.current;
    setLoading(true);
    setError("");
    setIncoming([]);
    setPublished([]);
    try {
      const storage = supabase.storage.from(BUCKET);
      const [incomingResult, publishedResult] = await Promise.all([
        storage.list(`incoming/${datasetGroup}`, { limit: 100, sortBy: { column: "updated_at", order: "desc" } }),
        storage.list(`published/${datasetGroup}`, { limit: 100, sortBy: { column: "updated_at", order: "desc" } }),
      ]);
      if (incomingResult.error || publishedResult.error) {
        throw new Error(incomingResult.error?.message || publishedResult.error?.message || "Storage listing failed.");
      }
      if (requestId !== refreshRequest.current) return;
      setIncoming(validateStorageObjects(incomingResult.data ?? [], "private intake"));
      setPublished(validateStorageObjects(publishedResult.data ?? [], "published"));
    } catch (reason) {
      if (requestId === refreshRequest.current) {
        setIncoming([]);
        setPublished([]);
        setError(reason instanceof Error ? reason.message : "Storage listing failed.");
      }
    } finally {
      if (requestId === refreshRequest.current) setLoading(false);
    }
  }, [datasetGroup]);

  useEffect(() => {
    if (isPlatformAdmin) void refresh();
    return () => {
      // Invalidate pending storage listings when the administrator leaves this workspace
      // or changes dataset groups. A late response must not repopulate an inactive view.
      refreshRequest.current += 1;
    };
  }, [isPlatformAdmin, refresh]);

  async function uploadSelected() {
    if (!files.length || !isPlatformAdmin || mutationInFlight.current) return;
    const invalidFile = files.find(file =>
      file.size === 0 ||
      file.size > MAX_FILE_BYTES ||
      !ALLOWED_EXTENSIONS.some(extension => file.name.toLowerCase().endsWith(extension))
    );
    if (invalidFile) {
      const lowerName = invalidFile.name.toLowerCase();
      const reason = invalidFile.size === 0
        ? "is empty. Select a file containing data."
        : invalidFile.size > MAX_FILE_BYTES
          ? "is larger than the 45 MB upload limit. Clip or compress the file before uploading."
          : "has an unsupported format. Use GeoJSON, JSON, CSV, GeoTIFF, GeoPackage, Parquet or ZIP.";
      setError(`${invalidFile.name} ${reason} No files were uploaded.`);
      setNotice("");
      return;
    }
    mutationInFlight.current = true;
    setUploading(true);
    setError("");
    setNotice("");
    let uploaded = 0;
    try {
      const { data: { session }, error: sessionError } = await supabase.auth.getSession();
      if (sessionError || !session?.access_token) {
        throw new Error("Your sign-in session has expired. Sign in again before uploading.");
      }
      for (const file of files) {
        if (file.size === 0) {
          throw new Error(`${file.name} is empty. Select a file containing data.`);
        }
        if (file.size > MAX_FILE_BYTES) {
          throw new Error(`${file.name} is larger than the 45 MB upload limit. Clip or compress the file before uploading.`);
        }
        const lowerName = file.name.toLowerCase();
        if (!ALLOWED_EXTENSIONS.some(extension => lowerName.endsWith(extension))) {
          throw new Error(`${file.name} has an unsupported format. Use GeoJSON, JSON, CSV, GeoTIFF, GeoPackage, Parquet or ZIP.`);
        }
        const digest = await sha256(file);
        const filename = safeFilename(file.name);
        const objectName = `${digest}-${filename}`;
        const path = `incoming/${datasetGroup}/${objectName}`;
        await tusUpload(file, path, session.access_token, setUploadProgress);
        uploaded += 1;
        const registration = await postStorageApi("/api/v1/dataset-storage/register", {
          group: datasetGroup,
          filename,
          object_path: path,
          sha256: digest,
          media_type: file.type || "application/octet-stream",
          file_size_bytes: file.size,
        });
        if (typeof registration.dataset_id !== "string" || !registration.dataset_id.trim() ||
            registration.status !== "review_required") {
          throw new Error("The uploaded object was not confirmed in the dataset register. Keep the intake object private and reconcile its metadata before publishing.");
        }
        setUploadProgress(0);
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
      mutationInFlight.current = false;
      setUploading(false);
    }
  }

  async function importRepositoryAssets() {
    if (!isPlatformAdmin || mutationInFlight.current) return;
    mutationInFlight.current = true;
    setImportingRepository(true);
    setError("");
    setNotice("");
    try {
      const result = await postStorageApi("/api/v1/dataset-storage/import-repository", {});
      const counts = [result.uploaded_count, result.already_present_count, result.failed_count];
      if (!counts.every(value => Number.isSafeInteger(value) && (value as number) >= 0)) {
        throw new Error("Repository import returned invalid file counts. Refresh storage and inspect the intake records.");
      }
      const [uploadedCount, existingCount, failedCount] = counts as number[];
      setNotice(
        `Repository import finished: ${uploadedCount} uploaded, ${existingCount} already present, ${failedCount} failed. All imported files remain private and await review.`
      );
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Repository dataset import failed.");
    } finally {
      mutationInFlight.current = false;
      setImportingRepository(false);
    }
  }

  async function publishObject(object: StorageObject) {
    if (!isPlatformAdmin || mutationInFlight.current) return;
    mutationInFlight.current = true;
    const source = `incoming/${datasetGroup}/${object.name}`;
    const destination = `published/${datasetGroup}/${object.name}`;
    setBusyPath(source);
    setError("");
    setNotice("");
    try {
      const { error: moveError } = await supabase.storage.from(BUCKET).move(source, destination);
      if (moveError) throw new Error(`Could not publish ${object.name}: ${moveError.message}`);
      try {
        const result = await postStorageApi("/api/v1/dataset-storage/publish", {
          source_path: source,
          destination_path: destination,
        });
        if (result.published !== true || typeof result.registry_updated !== "boolean") {
          throw new Error("The publication request returned an unconfirmed registry state.");
        }
        const registryNote = result.registry_updated
          ? " Registry updated; scientific review remains pending."
          : " No registry row existed for this older object.";
        setNotice(`Object moved to the read-only published area.${registryNote} Publication is not scientific approval.`);
      } catch (reason) {
        const rollback = await supabase.storage.from(BUCKET).move(destination, source);
        throw new Error(
          reason instanceof Error
            ? `Registry update failed: ${reason.message}${rollback.error ? " Storage rollback also failed; inspect the published list." : " The object was returned to private intake."}`
            : "Registry update failed; the object was returned to private intake."
        );
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Dataset publication failed.");
    } finally {
      setBusyPath(null);
      mutationInFlight.current = false;
      await refresh();
    }
  }

  async function deleteIncoming(object: StorageObject) {
    if (!isPlatformAdmin || mutationInFlight.current) return;
    const path = `incoming/${datasetGroup}/${object.name}`;
    if (!window.confirm(`Delete ${object.name} from the private intake area?`)) return;
    if (!isPlatformAdmin || mutationInFlight.current) return;
    mutationInFlight.current = true;
    setBusyPath(path);
    setError("");
    setNotice("");
    try {
      const { error: removeError } = await supabase.storage.from(BUCKET).remove([path]);
      if (removeError) throw new Error(`Could not delete ${object.name}: ${removeError.message}`);
      try {
        const result = await postStorageApi("/api/v1/dataset-storage/delete", { object_path: path });
        if (result.deleted !== true || typeof result.registry_updated !== "boolean") {
          throw new Error("The deletion request returned an unconfirmed registry state.");
        }
        setNotice(
          result.registry_updated
            ? "Private intake object and registry record deleted."
            : "Private intake object deleted. No registry record existed for this object."
        );
      } catch (reason) {
        throw new Error(reason instanceof Error ? `Object deleted, but registry cleanup failed: ${reason.message}` : "Object deleted, but registry cleanup failed.");
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Dataset deletion failed.");
    } finally {
      setBusyPath(null);
      mutationInFlight.current = false;
      await refresh();
    }
  }

  if (!isPlatformAdmin) return null;

  return (
    <div className="data-storage-workbench">
      <section className="panel data-storage-panel" aria-busy={uploading || importingRepository || loading || busyPath !== null}>
        <div className="data-storage-heading">
          <div><span className="eyebrow">SUPABASE STORAGE</span><h2>Dataset storage</h2><p>Upload compact, Blantyre-clipped data products. Original source archives stay unchanged and are not replaced by these uploads.</p></div>
          <span className="data-storage-icon"><Database size={20}/></span>
        </div>
        <div className="data-storage-notice"><Lock size={16}/><span>Private bucket: <strong>{BUCKET}</strong>. Only platform administrators manage intake files. Published files are readable by the map application.</span></div>
        <div className="data-storage-form">
          <label htmlFor="uhi-dataset-group">Dataset group</label>
          <select id="uhi-dataset-group" value={datasetGroup} disabled={uploading || importingRepository || busyPath !== null} onChange={event => setDatasetGroup(event.target.value)}>
            {DATASET_GROUPS.map(group => <option key={group.value} value={group.value}>{group.label}</option>)}
          </select>
          <label htmlFor="uhi-dataset-files">Select data files</label>
          <input id="uhi-dataset-files" type="file" multiple disabled={uploading || importingRepository || busyPath !== null} accept={ALLOWED_EXTENSIONS.join(",")} aria-describedby="uhi-dataset-file-help" onChange={event => setFiles(Array.from(event.target.files ?? []))}/>
          <p id="uhi-dataset-file-help" className="data-storage-help">Maximum 45 MB per file on the current Free plan. Supported formats: GeoJSON, JSON, CSV, GeoTIFF, GeoPackage, Parquet and ZIP. Files are SHA-256 hashed before upload. All selected files are checked before the first upload begins.</p>
          {files.length > 0 && <div className="data-storage-selection" aria-label={`${files.length} selected files`}><div className="data-storage-selection-heading" role="status">{files.length} files selected · {formatBytes(files.reduce((total, file) => total + file.size, 0))} total</div>{files.map(file => <div key={`${file.name}-${file.size}`}><span>{file.name}</span><span>{formatBytes(file.size)}</span></div>)}</div>}
          <div className="data-storage-actions">
            <button type="button" className="button button--primary" onClick={uploadSelected} disabled={!files.length || uploading || importingRepository || busyPath !== null}><FileUp size={15}/>{uploading ? "Uploading…" : `Upload ${files.length || ""} file${files.length === 1 ? "" : "s"}`}</button>
            <button type="button" className="button button--secondary" onClick={() => void importRepositoryAssets()} disabled={importingRepository || uploading || busyPath !== null}><CloudDownload size={15}/>{importingRepository ? "Importing repository data…" : "Import prepared repository datasets"}</button>
            <button type="button" className="button button--secondary" onClick={() => void refresh()} disabled={loading || uploading || importingRepository || busyPath !== null}><RefreshCw size={15}/>{loading ? "Refreshing…" : "Refresh files"}</button>
          </div>
          <p className="data-storage-help">Repository import copies the compact, version-pinned boundary and indicator files into private intake. It does not publish files or approve scientific use.</p>
          {uploading && <div className="data-storage-progress" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={uploadProgress}><span style={{ width: `${uploadProgress}%` }}/><small>{uploadProgress}% uploaded</small></div>}
        </div>
        {error && <div className="data-storage-message data-storage-message--error" role="alert"><AlertCircle size={16}/><span>{error}</span></div>}
        {notice && <div className="data-storage-message data-storage-message--success" role="status"><CheckCircle2 size={16}/><span>{notice}</span></div>}
      </section>

      <section className="panel data-storage-panel">
        <div className="data-storage-list-heading"><div><h3>Private intake</h3><p>Files uploaded for review. Nothing here is automatically used in maps.</p></div><span aria-live="polite">{incoming.length} files</span></div>
        {loading ? <p className="data-storage-empty" role="status" aria-live="polite">Loading storage objects…</p> : incoming.length === 0 ? <p className="data-storage-empty">No intake files in this group.</p> : <div className="data-storage-list">{incoming.map(object => <div className="data-storage-item" key={object.name}><div className="data-storage-file"><Database size={16}/><div><strong>{object.name}</strong><span>{formatBytes(object.metadata?.size ?? 0)} · Private intake</span></div></div><div className="data-storage-item-actions"><button type="button" className="button button--secondary" disabled={busyPath !== null} onClick={() => void publishObject(object)}><Globe size={14}/>{busyPath === `incoming/${datasetGroup}/${object.name}` ? "Publishing…" : "Publish"}</button><button type="button" className="button button--secondary" disabled={busyPath !== null} aria-label={`Delete ${object.name}`} onClick={() => void deleteIncoming(object)}><Trash2 size={14}/></button></div></div>)}</div>}
      </section>

      <section className="panel data-storage-panel">
        <div className="data-storage-list-heading"><div><h3>Published objects</h3><p>Read-only objects available to the application. Publication does not mean scientific validation.</p></div><span aria-live="polite">{published.length} files</span></div>
        {loading ? <p className="data-storage-empty" role="status" aria-live="polite">Loading published objects…</p> : published.length === 0 ? <p className="data-storage-empty">No published files in this group.</p> : <div className="data-storage-list">{published.map(object => <div className="data-storage-item" key={object.name}><div className="data-storage-file"><Globe size={16}/><div><strong>{object.name}</strong><span>{formatBytes(object.metadata?.size ?? 0)} · Published for read access</span></div></div><span className="data-storage-published">Published</span></div>)}</div>}
      </section>
    </div>
  );
}
