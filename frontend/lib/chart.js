"use client";
import { useEffect, useState } from "react";

// Grafik renkleri tasarım sistemiyle aynı; anlam yalnızca renge bağlı değildir (her seride lejant + etiket var)
export const C = {
  primary: "#2563eb", primarySoft: "#93c5fd", accent: "#ea580c", good: "#15803d", goodSoft: "#86efac",
  bad: "#dc2626", badSoft: "#fca5a5", warn: "#d97706", ink: "#0f1d33", slate: "#94a3b8", violet: "#7c3aed", cyan: "#0891b2",
};
export const SERIES = [C.primary, C.accent, C.good, C.violet, C.cyan, C.bad, C.slate];
export const axis = { fontSize: 11, stroke: "#94a3b8", tickLine: false };
export const grid = { strokeDasharray: "3 3", vertical: false, stroke: "#e2e8f0" };
export const tooltipStyle = {
  contentStyle: { borderRadius: 10, border: "1px solid #dbe3ef", boxShadow: "0 4px 12px rgba(15,29,51,.08)", fontSize: 12.5 },
  cursor: { fill: "rgba(37,99,235,.06)" },
};

// prefers-reduced-motion: grafik giriş animasyonlarını kapat
export function useMotion() {
  const [ok, setOk] = useState(true);
  useEffect(() => {
    const m = window.matchMedia("(prefers-reduced-motion: reduce)");
    setOk(!m.matches);
    const f = (e) => setOk(!e.matches);
    m.addEventListener("change", f);
    return () => m.removeEventListener("change", f);
  }, []);
  return ok;
}
