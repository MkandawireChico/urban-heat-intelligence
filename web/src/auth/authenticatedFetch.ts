import { supabase } from "./AuthContext";

/**
 * Send a planning API request with the current verified Supabase access token.
 * Supabase refreshes expiring sessions before the request is sent.
 */
export async function authenticatedFetch(
  input: RequestInfo | URL,
  init: RequestInit = {},
): Promise<Response> {
  let { data, error } = await supabase.auth.getSession();
  if (error) throw new Error("Unable to read the project sign-in session. Sign in again.");

  let session = data.session;
  const expiresSoon = session?.expires_at !== undefined &&
    session.expires_at <= Math.floor(Date.now() / 1000) + 30;
  if (session && expiresSoon) {
    const refreshed = await supabase.auth.refreshSession();
    if (refreshed.error || !refreshed.data.session) {
      throw new Error("Your project session expired. Sign in again.");
    }
    session = refreshed.data.session;
  }

  if (!session?.access_token) {
    throw new Error("Sign in with your invited project account to use the planning workspace.");
  }

  const headers = new Headers(init.headers);
  headers.set("Authorization", `Bearer ${session.access_token}`);
  return fetch(input, { ...init, headers });
}
