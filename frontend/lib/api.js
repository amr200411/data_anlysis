"use client";
import { useCallback, useEffect, useState } from "react";

// Token tarayıcıda JS ile erişilemeyen HttpOnly çerezde tutulur (XSS ile çalınamaz).
// Durum değiştiren isteklerde X-Requested-With başlığı CSRF korumasıdır.
export async function api(path, { method = "GET", body } = {}) {
  const res = await fetch(`/api${path}`, {
    method,
    credentials: "same-origin",
    headers: { "X-Requested-With": "fetch", ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401 && !path.startsWith("/auth/login")) {
    if (typeof window !== "undefined" && window.location.pathname !== "/login") window.location.href = "/login";
    throw new Error("401");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = data.errors ? data.errors.map((e) => `${e.field}: ${e.msg}`).join(" · ") : data.detail;
    throw new Error(msg || `HTTP ${res.status}`);
  }
  return data;
}

export function useApi(path, deps = []) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const load = useCallback(() => {
    if (!path) return;
    api(path).then(setData).catch((e) => setError(e.message));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, ...deps]);
  useEffect(load, [load]);
  return { data, error, reload: load };
}
