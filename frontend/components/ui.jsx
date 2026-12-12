"use client";
import { useMemo, useState } from "react";
import { AlertCircle, ArrowUpDown, CheckCircle2, ChevronDown, ChevronLeft, ChevronRight, ChevronUp, Download, Info, Search } from "lucide-react";
import { useI18n } from "@/lib/i18n";
import { num, pct, usd } from "@/lib/format";

export function Kpi({ label, value, sub, tone, icon: Icon }) {
  return (
    <div className={`card kpi ${tone || ""}`}>
      {Icon && <div className="kpi-icon"><Icon size={19} aria-hidden /></div>}
      <div className="kpi-body">
        <div className="label">{label}</div>
        <div className="value">{value}</div>
        {sub && <div className="sub">{sub}</div>}
      </div>
    </div>
  );
}

export function KpiSkeleton({ n = 4 }) {
  return <div className="grid g4 mb" aria-busy="true">{Array.from({ length: n }).map((_, i) => <div key={i} className="skeleton" style={{ height: 88 }} />)}</div>;
}

const TONES = {
  good: ["Settled", "delivered", "Fully applied", "Repaid", "Not due", "in", "low"],
  bad: ["Open", "Owes us", "Outstanding", "90+", "61-90", "high", "loss_shipment", "possible_duplicate"],
  warn: ["Partially paid", "Partly repaid", "Partly applied", "1-30", "31-60", "medium", "Unapplied / on account", "out"],
  info: ["Not chased", "no_chase", "relationship", "at_sea", "at_mersin", "customs_clearance", "crossing", "Loan", "client"],
};

export function Badge({ value }) {
  const { v } = useI18n();
  const tone = Object.keys(TONES).find((k) => TONES[k].includes(value)) || "";
  return <span className={`badge ${tone}`}>{v(value)}</span>;
}

export function Tabs({ items, value, onChange, label }) {
  return (
    <div className="tabs" role="tablist" aria-label={label}>
      {items.map(([k, l]) => (
        <button key={k} role="tab" aria-selected={value === k} onClick={() => onChange(k)}>{l}</button>
      ))}
    </div>
  );
}

/**
 * Sıralanabilir ve aranabilir tablo (klavye ile sıralama, aria-sort, tabular rakamlar).
 * columns: [{ key, label, type: 'usd'|'num'|'pct'|'badge'|'bool'|'text', render }]
 */
export function DataTable({ rows, columns, pageSize = 25, searchable = true, footer, tools }) {
  const { t } = useI18n();
  const [q, setQ] = useState("");
  const [sort, setSort] = useState(null);
  const [page, setPage] = useState(0);

  const filtered = useMemo(() => {
    let r = rows || [];
    if (q) {
      const s = q.toLowerCase();
      r = r.filter((row) => columns.some((c) => String(row[c.key] ?? "").toLowerCase().includes(s)));
    }
    if (sort) {
      const { key, dir } = sort;
      r = [...r].sort((a, b) => {
        const x = a[key], y = b[key];
        if (x == null) return 1;
        if (y == null) return -1;
        return (x > y ? 1 : x < y ? -1 : 0) * dir;
      });
    }
    return r;
  }, [rows, q, sort, columns]);

  const pages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const shown = filtered.slice(page * pageSize, page * pageSize + pageSize);
  const isNum = (c) => ["usd", "num", "pct"].includes(c.type);

  const cell = (c, row) => {
    const val = row[c.key];
    if (c.render) return c.render(val, row);
    if (c.type === "usd") return <span className={val < 0 ? "neg" : ""}>{usd(val)}</span>;
    if (c.type === "num") return num(val, c.digits ?? 0);
    if (c.type === "pct") return <span className={val < 0 ? "neg" : ""}>{pct(val)}</span>;
    if (c.type === "badge") return val == null ? "" : <Badge value={val} />;
    if (c.type === "bool") return val ? <CheckCircle2 size={16} className="pos" aria-label={t("yes")} /> : "";
    return val ?? "";
  };

  if (!rows) {
    return <div aria-busy="true">{[0, 1, 2, 3, 4].map((i) => <div key={i} className="skeleton" style={{ height: 34, marginBottom: 6 }} />)}</div>;
  }
  const SortIc = ({ k }) => (sort?.key !== k ? <ArrowUpDown size={13} className="sort-ic" aria-hidden />
    : sort.dir > 0 ? <ChevronUp size={14} className="sort-ic" aria-hidden /> : <ChevronDown size={14} className="sort-ic" aria-hidden />);

  return (
    <div>
      {(searchable || tools) && (
        <div className="tabletools">
          {searchable ? (
            <div className="search">
              <Search size={16} aria-hidden />
              <input className="input" type="search" placeholder={t("search")} aria-label={t("search")} value={q}
                onChange={(e) => { setQ(e.target.value); setPage(0); }} />
            </div>
          ) : <span />}
          <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
            <span className="count" aria-live="polite">{filtered.length} {t("records")}</span>
            {tools}
          </div>
        </div>
      )}
      <div className="tablewrap">
        <table>
          <thead>
            <tr>
              {columns.map((c) => (
                <th key={c.key} scope="col" className={isNum(c) ? "num" : ""}
                  aria-sort={sort?.key === c.key ? (sort.dir > 0 ? "ascending" : "descending") : undefined}>
                  <button type="button" onClick={() => setSort((s) => ({ key: c.key, dir: s?.key === c.key ? -s.dir : -1 }))}>
                    {c.label}<SortIc k={c.key} />
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map((row, i) => (
              <tr key={i}>
                {columns.map((c) => (
                  <td key={c.key} className={isNum(c) ? "num" : ""}>{cell(c, row)}</td>
                ))}
              </tr>
            ))}
            {!shown.length && <tr><td colSpan={columns.length} className="empty">{t("none")}</td></tr>}
          </tbody>
          {footer && <tfoot>{footer(filtered)}</tfoot>}
        </table>
      </div>
      {pages > 1 && (
        <nav className="pager" aria-label="pagination">
          <button className="btn small icon" disabled={page === 0} onClick={() => setPage(page - 1)} aria-label={t("prev")}><ChevronLeft size={16} /></button>
          <span className="count">{page + 1} / {pages}</span>
          <button className="btn small icon" disabled={page >= pages - 1} onClick={() => setPage(page + 1)} aria-label={t("next")}><ChevronRight size={16} /></button>
        </nav>
      )}
    </div>
  );
}

export function Field({ label, children }) {
  return <label>{label}{children}</label>;
}

export function Msg({ error, ok }) {
  if (error) return <div className="alert err" role="alert"><AlertCircle size={17} aria-hidden /><span>{error}</span></div>;
  if (ok) return <div className="alert ok" role="status"><CheckCircle2 size={17} aria-hidden /><span>{ok}</span></div>;
  return null;
}

export function Note({ children }) {
  return <div className="alert info"><Info size={17} aria-hidden /><span>{children}</span></div>;
}

export function ExportBtn({ name }) {
  const { t } = useI18n();
  return <a className="btn small" href={`/api/export/${name}.csv`}><Download size={15} aria-hidden />{t("export")}</a>;
}
