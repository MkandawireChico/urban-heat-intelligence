import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { createPortal } from "react-dom";
import { supabase, useAuth } from "./auth/AuthContext";

type AdminMfaStatus = {
  ready: boolean;
  aal: "aal1" | "aal2";
  has_verified_factor: boolean;
  verified_factor_types: string[];
  factor_count: number;
  unverified_factors?: Array<{
    id: string;
    factor_type: string;
    friendly_name: string | null;
  }>;
  next_step: string | null;
};

type SetupMode = "idle" | "enroll" | "challenge" | "restart";

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? "";

function validateAdminMfaStatus(value: unknown): AdminMfaStatus {
  if (typeof value !== "object" || value === null || Array.isArray(value)) throw new Error("MFA status response is invalid.");
  const payload = value as Record<string, unknown>;
  if (typeof payload.ready !== "boolean" || !["aal1", "aal2"].includes(String(payload.aal)) ||
    typeof payload.has_verified_factor !== "boolean" || !Array.isArray(payload.verified_factor_types) ||
    !payload.verified_factor_types.every(item => typeof item === "string" && ["totp", "phone"].includes(item)) ||
    new Set(payload.verified_factor_types as string[]).size !== payload.verified_factor_types.length ||
    !Number.isSafeInteger(payload.factor_count) || (payload.factor_count as number) < 0 ||
    (payload.factor_count as number) !== payload.verified_factor_types.length ||
    (payload.next_step !== null && typeof payload.next_step !== "string") ||
    (payload.unverified_factors !== undefined && !Array.isArray(payload.unverified_factors))) {
    throw new Error("MFA status fields failed validation.");
  }
  const factors = (payload.unverified_factors ?? []) as unknown[];
  for (const [index, item] of factors.entries()) {
    if (typeof item !== "object" || item === null || Array.isArray(item)) throw new Error("MFA unverified factor " + (index + 1) + " is invalid.");
    const factor = item as Record<string, unknown>;
    if (typeof factor.id !== "string" || !factor.id.trim() ||
      typeof factor.factor_type !== "string" || !["totp", "phone"].includes(factor.factor_type) ||
      (factor.friendly_name !== null && typeof factor.friendly_name !== "string")) {
      throw new Error("MFA unverified factor " + (index + 1) + " has incomplete metadata.");
    }
  }
  if (payload.ready !== (payload.aal === "aal2" && payload.has_verified_factor) ||
      payload.has_verified_factor !== (payload.factor_count as number > 0)) {
    throw new Error("MFA readiness does not match the verified administrator session.");
  }
  if (new Set(factors.map(item => (item as Record<string, unknown>).id)).size !== factors.length) {
    throw new Error("MFA status returned duplicate unverified factor identifiers.");
  }
  return payload as unknown as AdminMfaStatus;
}
function errorMessage(reason: unknown, fallback: string): string {
  return reason instanceof Error ? reason.message : fallback;
}

export default function AdminMfaControls() {
  const { session, isPlatformAdmin } = useAuth();
  const [status, setStatus] = useState<AdminMfaStatus | null>(null);
  const [statusLoading, setStatusLoading] = useState(Boolean(isPlatformAdmin && session?.access_token));
  const [statusError, setStatusError] = useState("");
  const [dialogOpen, setDialogOpen] = useState(false);
  const [mode, setMode] = useState<SetupMode>("idle");
  const [factorId, setFactorId] = useState("");
  const [pendingFactorId, setPendingFactorId] = useState("");
  const [challengeId, setChallengeId] = useState("");
  const [qrCode, setQrCode] = useState("");
  const [secret, setSecret] = useState("");
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const statusRequestRef = useRef(0);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const dialogRef = useRef<HTMLElement>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);

  const loadStatus = useCallback(async (accessToken: string) => {
    const requestId = ++statusRequestRef.current;
    const response = await fetch(`${API_BASE}/api/v1/admin/mfa/status`, {
      headers: { Authorization: `Bearer ${accessToken}` },
    });
    const body = await response.json().catch(() => ({})) as Record<string, unknown>;
    const detail = typeof body.detail === "string" ? body.detail :
      typeof body.detail === "object" && body.detail !== null && "message" in body.detail
        ? String((body.detail as { message?: unknown }).message ?? "") : "";
    if (!response.ok) throw new Error(detail || `MFA status request failed (${response.status}).`);
    const payload = validateAdminMfaStatus(body);
    if (requestId !== statusRequestRef.current) return payload;
    setStatus(payload);
    setStatusError("");
    if (payload.ready) {
      setDialogOpen(false);
      setMode("idle");
      setFactorId("");
      setPendingFactorId("");
      setChallengeId("");
      setQrCode("");
      setSecret("");
      setCode("");
      setMessage("Administrator MFA is verified.");
    }
    return payload;
  }, []);

  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    const requestId = ++statusRequestRef.current;
    if (!isPlatformAdmin || !session?.access_token) {
      setStatus(null);
      setStatusError("");
      return () => { active = false; if (statusRequestRef.current === requestId) statusRequestRef.current += 1; };
    }
    setStatusLoading(true);
    void (async () => {
      try {
        const response = await fetch(`${API_BASE}/api/v1/admin/mfa/status`, {
          headers: { Authorization: `Bearer ${session.access_token}` },
          signal: controller.signal,
        });
        const body = await response.json().catch(() => ({})) as Record<string, unknown>;
        if (!response.ok) {
          const detail = typeof body.detail === "string" ? body.detail :
            typeof body.detail === "object" && body.detail !== null && "message" in body.detail
              ? String((body.detail as { message?: unknown }).message ?? "") : "";
          throw new Error(detail || `MFA status request failed (${response.status}).`);
        }
        const payload = validateAdminMfaStatus(body);
        if (active && requestId === statusRequestRef.current) { setStatus(payload); setStatusError(""); }
      } catch (reason) {
        if (active && requestId === statusRequestRef.current) setStatusError(errorMessage(reason, "MFA status could not be checked."));
      } finally {
        if (active && requestId === statusRequestRef.current) setStatusLoading(false);
      }
    })();
    return () => { active = false; if (statusRequestRef.current === requestId) statusRequestRef.current += 1; controller.abort(); };
  }, [isPlatformAdmin, session?.access_token]);

  useEffect(() => {
    if (!dialogOpen) return;
    closeButtonRef.current?.focus();
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && !busy) {
        closeDialog();
        return;
      }
      if (event.key !== "Tab") return;
      const focusable = dialogRef.current?.querySelectorAll<HTMLElement>(
        'button:not([disabled]), input:not([disabled]), [href], select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
      );
      if (!focusable?.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [dialogOpen, busy]);

  if (!isPlatformAdmin || !session) return null;

  async function beginEnrollment() {
    const friendlyName = "Urban Heat Intelligence administrator";
    const { data, error: enrollError } = await supabase.auth.mfa.enroll({
      factorType: "totp",
      friendlyName,
    });
    if (enrollError) {
      // Supabase may report a duplicate friendly name even when the first
      // factor-list response did not include the pending enrollment. Re-read
      // factors and offer an explicit cleanup instead of leaving the user
      // stuck on a duplicate-enrollment error.
      const { data: existing, error: listError } = await supabase.auth.mfa.listFactors();
      let pending = !listError
        ? existing.totp.find(factor => factor.status !== "verified")
        : undefined;

      // Reconcile the browser's factor list with the Auth Admin API. Supabase
      // can reject enrollment for a pending factor which the browser list did
      // not return. The status endpoint exposes only safe factor metadata.
      if (!pending && session?.access_token && /already exists|duplicate/i.test(enrollError.message)) {
        try {
          const serverStatus = await loadStatus(session.access_token);
          const serverPending = serverStatus.unverified_factors?.find(
            factor => factor.factor_type === "totp",
          );
          if (serverPending) {
            setPendingFactorId(serverPending.id);
            setMode("restart");
            setMessage("The server confirmed an incomplete authenticator setup. Restart removes only this unverified factor before creating a fresh QR code.");
            return;
          }
        } catch {
          // Preserve the original duplicate error below if reconciliation fails.
        }
      }

      if (pending) {
        setPendingFactorId(pending.id);
        setMode("restart");
        setMessage("An incomplete authenticator setup already exists. Remove that unverified setup before creating a new QR code.");
        return;
      }
      if (/already exists|duplicate/i.test(enrollError.message)) {
        setError(
          listError
            ? "Supabase found an existing authenticator, but neither the browser nor the server could read its status. Refresh your session and try again. Do not remove a verified factor."
            : "Supabase rejected a duplicate authenticator setup, but no incomplete factor was confirmed. No verified factor has been changed. Refresh MFA status and retry.",
        );
        return;
      }
      throw enrollError;
    }
    setFactorId(data.id);
    setQrCode(data.totp.qr_code);
    setSecret(data.totp.secret);
    const { data: challenge, error: challengeError } = await supabase.auth.mfa.challenge({
      factorId: data.id,
    });
    if (challengeError) throw challengeError;
    setChallengeId(challenge.id);
    setMode("enroll");
    setMessage("Scan the QR code with an authenticator app, then enter the six-digit code.");
  }

  async function handleStart() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const { data, error: listError } = await supabase.auth.mfa.listFactors();
      if (listError) throw listError;
      const verifiedFactor = data.totp.find(factor => factor.status === "verified");
      if (verifiedFactor) {
        const { data: challenge, error: challengeError } = await supabase.auth.mfa.challenge({
          factorId: verifiedFactor.id,
        });
        if (challengeError) throw challengeError;
        setFactorId(verifiedFactor.id);
        setChallengeId(challenge.id);
        setMode("challenge");
        setMessage("Enter the current six-digit code from your authenticator app.");
      } else {
        const pendingFactor = data.totp.find(factor => factor.status !== "verified");
        if (pendingFactor) {
          setPendingFactorId(pendingFactor.id);
          setMode("restart");
          setMessage("An incomplete authenticator setup exists. Restarting removes only that unverified factor.");
        } else {
          await beginEnrollment();
        }
      }
    } catch (reason) {
      setError(errorMessage(reason, "Unable to start administrator MFA."));
    } finally {
      setBusy(false);
    }
  }

  async function handleRestartEnrollment() {
    if (!pendingFactorId) return;
    setBusy(true);
    setError("");
    try {
      const { error: removeError } = await supabase.auth.mfa.unenroll({ factorId: pendingFactorId });
      if (removeError) throw removeError;
      setPendingFactorId("");
      await beginEnrollment();
    } catch (reason) {
      setError(errorMessage(reason, "Unable to restart the incomplete MFA setup."));
    } finally {
      setBusy(false);
    }
  }

  async function handleVerify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!factorId || !challengeId || !/^\d{6}$/.test(code)) {
      setError("Enter the six-digit code from your authenticator app.");
      return;
    }
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const { error: verifyError } = await supabase.auth.mfa.verify({
        factorId,
        challengeId,
        code,
      });
      if (verifyError) throw verifyError;
      setCode("");
      setQrCode("");
      setSecret("");
      const { data: current, error: sessionError } = await supabase.auth.getSession();
      if (sessionError) throw sessionError;
      if (!current.session) throw new Error("MFA was verified, but the project session could not be refreshed.");
      const refreshed = await loadStatus(current.session.access_token);
      if (!refreshed.ready) {
        setMessage("Code accepted. The administrator session is still being verified. Try checking MFA status again.");
      }
    } catch (reason) {
      setError(errorMessage(reason, "MFA verification failed. Check the code and try again."));
    } finally {
      setBusy(false);
    }
  }

  function closeDialog() {
    setDialogOpen(false);
    window.setTimeout(() => triggerRef.current?.focus(), 0);
    setMode("idle");
    setFactorId("");
    setPendingFactorId("");
    setChallengeId("");
    setQrCode("");
    setSecret("");
    setCode("");
    setError("");
    setMessage("");
  }

  function openDialog() {
    setError("");
    setMessage("");
    setMode("idle");
    setFactorId("");
    setChallengeId("");
    setQrCode("");
    setSecret("");
    setCode("");
    setPendingFactorId("");
    setDialogOpen(true);
    void handleStart();
  }

  return (
    <>
      <div className="admin-mfa-control">
        {statusLoading && <span className="auth-mfa-muted">Checking MFA…</span>}
        {!statusLoading && status?.ready && <span className="auth-mfa-ready">MFA verified</span>}
        {!statusLoading && !status?.ready && !statusError && (
          <button ref={triggerRef} type="button" className="auth-button auth-mfa-button" onClick={openDialog}>
            {status?.has_verified_factor ? "Verify MFA" : "Set up MFA"}
          </button>
        )}
        {!statusLoading && statusError && (
          <div className="auth-mfa-status-error">
            <button
              type="button"
              className="auth-button auth-mfa-button auth-mfa-button--warning"
              onClick={() => {
                setStatusLoading(true);
                setStatusError("");
                const request = loadStatus(session.access_token);
                const requestId = statusRequestRef.current;
                void request.catch(reason => {
                  if (requestId === statusRequestRef.current) {
                    setStatusError(errorMessage(reason, "MFA status could not be checked."));
                  }
                }).finally(() => {
                  if (requestId === statusRequestRef.current) setStatusLoading(false);
                });
              }}
            >
              Check MFA
            </button>
            <span className="auth-inline-error" role="alert">{statusError}</span>
          </div>
        )}
      </div>

      {dialogOpen && createPortal(
        <div className="admin-mfa-backdrop" role="presentation" onClick={() => { if (!busy) closeDialog(); }}>
          <section
            ref={dialogRef}
            className="admin-mfa-dialog"
            role="dialog"
            aria-modal="true"
            aria-labelledby="admin-mfa-title"
            onClick={event => event.stopPropagation()}
          >
            <div className="admin-mfa-dialog-header">
              <div>
                <span className="eyebrow">ACCOUNT SECURITY</span>
                <h2 id="admin-mfa-title">Secure administrator access</h2>
              </div>
              <button ref={closeButtonRef} type="button" className="admin-mfa-close" onClick={closeDialog} disabled={busy} aria-label="Close MFA setup">×</button>
            </div>
            <p className="admin-mfa-intro">
              Privileged administration requires a verified authenticator factor and an AAL2 session.
              Use an authenticator app such as 1Password, Microsoft Authenticator or Google Authenticator.
            </p>
            {mode === "restart" && (
              <div className="admin-mfa-step">
                <p>An earlier authenticator setup was not completed. Restarting removes only the unverified factor.</p>
                <button type="button" className="button button--primary" onClick={handleRestartEnrollment} disabled={busy}>
                  {busy ? "Restarting…" : "Restart authenticator setup"}
                </button>
              </div>
            )}
            {mode === "enroll" && (
              <div className="admin-mfa-step">
                <p>1. Scan this QR code with your authenticator app.</p>
                {qrCode && <img className="admin-mfa-qr" src={qrCode} alt="Authenticator setup QR code"/>}
                <p>Or enter this setup key manually:</p>
                <code className="admin-mfa-secret">{secret}</code>
                <p>2. Enter the six-digit code shown by your authenticator app.</p>
              </div>
            )}
            {mode === "challenge" && (
              <div className="admin-mfa-step">
                <p>Enter the current six-digit code from your verified authenticator app.</p>
              </div>
            )}
            {(mode === "enroll" || mode === "challenge") && (
              <form className="admin-mfa-verify-form" onSubmit={handleVerify}>
                <label htmlFor="admin-mfa-code">Authenticator code</label>
                <input
                  id="admin-mfa-code"
                  type="text"
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  pattern="[0-9]{6}"
                  maxLength={6}
                  value={code}
                  onChange={event => setCode(event.target.value.replace(/\D/g, "").slice(0, 6))}
                  placeholder="000000"
                  required
                />
                <button type="submit" className="button button--primary" disabled={busy || code.length !== 6}>
                  {busy ? "Verifying…" : "Verify MFA"}
                </button>
              </form>
            )}
            {message && <p className="admin-mfa-message" role="status">{message}</p>}
            {error && <p className="admin-mfa-error" role="alert">{error}</p>}
            <div className="admin-mfa-dialog-footer">
              <span>Admin actions stay blocked until verification succeeds.</span>
              <button type="button" className="button button--secondary" onClick={closeDialog} disabled={busy}>Close</button>
            </div>
          </section>
        </div>,
        document.body,
      )}
    </>
  );
}
