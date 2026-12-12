"""Yapay zekâ / akıllı analiz modülü — tamamen yerel çalışır, finansal veri dışarı gönderilmez
(gizlilik ve güvenlik gereği). İçerik:
1) Olağandışı işlem tespiti: sağlam (robust) z-skoru (medyan + MAD), yinelenen ödeme ve kur sapması kuralları
2) Nakit akışı tahmini: son ayların doğrusal regresyonu + bilinen kredi vadeleri + açık alacak takvimi
3) Uyarılar: geciken alacak, vadesi geçen kredi, kredi limiti aşımı, takılı kalan sevkiyat, dağıtılmamış para
4) Finansal durumun sade dille özeti (Türkçe / Arapça)"""
import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from . import analytics as an
from . import finance as f

MONEY = "${:,.0f}"


def _robust_z(x: pd.Series) -> pd.Series:
    med = x.median()
    mad = (x - med).abs().median()
    if mad == 0 or np.isnan(mad):
        return pd.Series(0.0, index=x.index)
    return 0.6745 * (x - med) / mad


# ---------------------------------------------------------------- 1) anomaliler
def anomalies(db: Session) -> list[dict]:
    out: list[dict] = []
    bl = f.bills(db)
    exp = bl[bl.kind == "expense"].copy()
    exp["z"] = exp.groupby("category").amount_usd.transform(lambda s: _robust_z(np.log1p(s)))
    for r in exp[exp.z.abs() > 3.5].itertuples():
        med = exp[exp.category == r.category].amount_usd.median()
        out.append({"type": "expense_outlier", "severity": "high" if abs(r.z) > 5 else "medium",
                    "reference": r.ref, "party": r.party, "shipment_ref": r.shipment_ref, "amount_usd": round(r.amount_usd, 2),
                    "score": round(float(r.z), 2),
                    "reason": f"{r.category}: {MONEY.format(r.amount_usd)} vs median {MONEY.format(med)}"})

    pay = f.payments(db)
    p = pay[pay.kind.isin(["client_receipt", "vendor_payment"])].copy()
    p["z"] = p.groupby("party_id").amount_usd.transform(
        lambda s: _robust_z(np.log1p(s)) if len(s) >= 5 else pd.Series(0.0, index=s.index))
    for r in p[(p.z.abs() > 3.5) & (p.amount_usd > 10000)].itertuples():
        med = p[p.party_id == r.party_id].amount_usd.median()
        out.append({"type": "payment_outlier", "severity": "medium", "reference": f"PAY-{r.payment_id}",
                    "party": r.counterparty, "amount_usd": round(r.amount_usd, 2), "score": round(float(r.z), 2),
                    "reason": f"{r.direction} {r.method}: {MONEY.format(r.amount_usd)} vs usual {MONEY.format(med)}"})

    # Yinelenen ödeme şüphesi: aynı taraf, aynı yön, aynı tutar, 7 gün içinde
    s = pay.sort_values(["party_id", "direction", "amount_usd", "payment_date"])
    prev = s.groupby(["party_id", "direction", "amount_usd"]).payment_date.shift()
    dup = s[(s.payment_date - prev).dt.days.le(7)]
    for r in dup.itertuples():
        out.append({"type": "possible_duplicate", "severity": "high", "reference": f"PAY-{r.payment_id}",
                    "party": r.counterparty, "amount_usd": round(r.amount_usd, 2), "score": None,
                    "reason": "Same party, direction and amount within 7 days"})

    # Büyük nakit çıkışları (kara para / suistimal riski için kontrol)
    for r in pay[(pay.method == "cash") & (pay.direction == "out") & (pay.amount_usd >= 50000)].itertuples():
        out.append({"type": "large_cash_out", "severity": "medium", "reference": f"PAY-{r.payment_id}",
                    "party": r.counterparty, "amount_usd": round(r.amount_usd, 2), "score": None,
                    "reason": "Cash payment of $50k or more: requires a receipt and second approval"})

    # Kur sapması: belgedeki kur, o haftanın piyasa kurundan %3'ten fazla farklı
    fx = f._df(db, "SELECT rate_date, currency, units_per_usd FROM fx_rates", ["rate_date"]).sort_values("rate_date")
    inv = f.invoices(db)
    nonusd = inv[inv.currency != "USD"].sort_values("invoice_date")
    if len(nonusd) and len(fx):
        m = pd.merge_asof(nonusd, fx, left_on="invoice_date", right_on="rate_date", by="currency")
        m["dev"] = (m.fx_rate / m.units_per_usd - 1).abs()
        for r in m[m.dev > 0.03].itertuples():
            out.append({"type": "fx_deviation", "severity": "medium", "reference": r.invoice_ref, "party": r.client,
                        "amount_usd": round(r.amount_usd, 2), "score": round(float(r.dev) * 100, 2),
                        "reason": f"FX {r.fx_rate:,.2f} vs market {r.units_per_usd:,.2f} ({r.dev:.1%})"})

    for r in f.shipment_pnl(db).query("margin_pct < -0.15").itertuples():
        out.append({"type": "loss_shipment", "severity": "high" if r.margin_pct < -0.3 else "medium",
                    "reference": r.shipment_ref, "party": r.carrier, "amount_usd": round(r.gross_margin_usd, 2),
                    "score": round(r.margin_pct * 100, 1),
                    "reason": f"Margin {r.margin_pct:.0%}: cost {MONEY.format(r.direct_cost_usd)} > revenue {MONEY.format(r.revenue_usd)}"})
    rank = {"high": 0, "medium": 1, "low": 2}
    return sorted(out, key=lambda a: (rank[a["severity"]], -abs(a["amount_usd"] or 0)))


# ---------------------------------------------------------------- 2) tahmin
def forecast(db: Session, months: int = 3, lookback: int = 6) -> dict:
    cash = f.cash_box(db)
    hist = cash["monthly"].copy()
    this_month = pd.Period(f.as_of(), "M")
    # Yalnızca tamamlanmış aylar öğrenmeye girer; tahmin içinde bulunulan aydan başlar
    hist = hist[hist.year_month < str(this_month)].tail(lookback).reset_index(drop=True)
    x = np.arange(len(hist))

    def trend(col: str) -> np.ndarray:
        if len(hist) < 2:
            return np.repeat(hist[col].mean() if len(hist) else 0, months)
        k, b = np.polyfit(x, hist[col], 1)
        fut = np.arange(len(hist), len(hist) + months)
        # Eğilimi ortalamaya doğru yumuşat (aşırı uç tahminleri önlemek için)
        return np.clip(0.5 * (k * fut + b) + 0.5 * hist[col].mean(), 0, None)

    t_in, t_out = trend("in_usd"), trend("out_usd")
    ln = f.loans(db)
    inv = f.invoices(db)
    chased = inv[(inv.balance_usd > f.EPS) & ~inv.excluded_from_chasing]
    hist_inv = inv[~inv.excluded_from_chasing]
    collection_rate = float(hist_inv.amount_paid_usd.sum() / max(hist_inv.amount_usd.sum(), 1))
    rows, bal = [], cash["balance_usd"]
    for i in range(months):
        per = this_month + i
        start, end = per.start_time, per.end_time
        loans_due = ln[(ln.outstanding_usd > 0) & (ln.due_date <= end) & ((ln.due_date >= start) | (i == 0))]
        rec_due = chased[(chased.due_date <= end) & ((chased.due_date >= start) | (i == 0))]
        proj_in = float(t_in[i])
        proj_out = float(t_out[i]) + float(loans_due.outstanding_usd.sum())
        bal += proj_in - proj_out
        rows.append({"year_month": str(per), "projected_in_usd": round(proj_in, 2),
                     "projected_out_usd": round(proj_out, 2), "loans_due_usd": round(float(loans_due.outstanding_usd.sum()), 2),
                     "receivables_due_usd": round(float(rec_due.balance_usd.sum()), 2),
                     "expected_collection_usd": round(float(rec_due.balance_usd.sum()) * collection_rate, 2),
                     "projected_net_usd": round(proj_in - proj_out, 2), "projected_balance_usd": round(bal, 2)})
    return {"method": f"Linear trend of last {len(hist)} months (smoothed) + scheduled loan maturities",
            "collection_rate": round(collection_rate, 4), "history": hist.round(2).to_dict("records"),
            "forecast": rows}


# ---------------------------------------------------------------- 3) uyarılar
def alerts(db: Session) -> list[dict]:
    out = []
    inv = f.invoices(db)
    for r in inv[(inv.days_overdue > 0) & ~inv.excluded_from_chasing].sort_values("days_overdue", ascending=False).itertuples():
        out.append({"kind": "overdue_invoice", "severity": "high" if r.days_overdue > 60 else "medium",
                    "title": f"{r.invoice_ref} · {r.client}", "amount_usd": r.balance_usd, "days": int(r.days_overdue)})
    ln = f.loans(db)
    for r in ln[ln.days_past_due > 0].sort_values("days_past_due", ascending=False).itertuples():
        out.append({"kind": "loan_past_due", "severity": "high" if r.days_past_due > 30 else "medium",
                    "title": f"LOAN-{r.loan_id} · {r.financier}", "amount_usd": r.outstanding_usd,
                    "days": int(r.days_past_due)})
    soon = ln[(ln.outstanding_usd > 0) & (ln.due_date > f.as_of()) & ((ln.due_date - f.as_of()).dt.days <= 30)]
    for r in soon.itertuples():
        out.append({"kind": "loan_due_soon", "severity": "low", "title": f"LOAN-{r.loan_id} · {r.financier}",
                    "amount_usd": r.outstanding_usd, "days": int((r.due_date - f.as_of()).days)})
    acc = f.account_summary(db)
    for r in acc[acc.over_credit_limit_usd > 0].itertuples():
        out.append({"kind": "over_credit_limit", "severity": "high", "title": r.counterparty,
                    "amount_usd": r.over_credit_limit_usd, "days": int(r.days_since_oldest_unpaid)})
    ev = f._df(db, "SELECT shipment_id, MAX(event_date) AS last_event FROM shipment_events GROUP BY shipment_id",
               ["last_event"])
    sh = f._df(db, "SELECT id AS shipment_id, ref_code, current_stage FROM shipments").merge(ev, on="shipment_id")
    sh["idle"] = (f.as_of() - sh.last_event).dt.days
    for r in sh[(sh.current_stage != "delivered") & (sh.idle > 21)].itertuples():
        out.append({"kind": "shipment_stuck", "severity": "medium", "title": f"{r.ref_code} · {r.current_stage}",
                    "amount_usd": None, "days": int(r.idle)})
    pay = f.payments(db)
    un = pay[(pay.kind == "client_receipt") & (pay.unapplied_usd > f.EPS)].groupby("counterparty").unapplied_usd.sum()
    for name, amt in un.items():
        out.append({"kind": "unapplied_money", "severity": "low", "title": name, "amount_usd": round(amt, 2), "days": None})
    rank = {"high": 0, "medium": 1, "low": 2}
    return sorted(out, key=lambda a: (rank[a["severity"]], -(a["days"] or 0)))


# ---------------------------------------------------------------- 4) özet
def summary(db: Session, lang: str = "tr") -> dict:
    k = an.kpis(db)
    al = alerts(db)
    an_list = anomalies(db)
    fc = forecast(db)
    top = an.top_clients(db, 3)
    debtors = sorted([c for c in an.top_clients(db, 50)], key=lambda c: -c["balance_usd"])[:3]
    cities = an.margin_by_city(db)
    best_city, worst_city = cities[0], cities[-1]
    no_chase_share = k["no_chase_receivables_usd"] / max(k["open_receivables_usd"], 1) * 100
    n_high = sum(a["severity"] == "high" for a in al)
    neg_months = [m["year_month"] for m in fc["forecast"] if m["projected_net_usd"] < 0]
    # Arapça metinde sayı/para yönünü korumak için Unicode yön yalıtımı (LRI ... PDI)
    M = (lambda v: "\u2066" + MONEY.format(v) + "\u2069") if lang == "ar" else MONEY.format  # noqa: E731

    if lang == "ar":
        health = "جيد" if k["margin_pct"] > 20 and no_chase_share < 50 else "يحتاج إلى انتباه"
        paras = [
            f"الوضع المالي العام: {health}. حتى تاريخ {k['as_of']} بلغت قيمة الفواتير {M(k['total_invoiced_usd'])}، "
            f"تم تحصيل {M(k['collected_usd'])} منها، ويبقى {M(k['open_receivables_usd'])} ديوناً على العملاء.",
            f"هامش الربح الإجمالي {M(k['gross_margin_usd'])} ({k['margin_pct']:.1f}٪) من {k['shipments_total']} شحنة، "
            f"منها {k['loss_making_shipments']} شحنة خاسرة. أفضل وجهة ربحاً {best_city['destination_city']} "
            f"وأضعفها {worst_city['destination_city']}.",
            f"تنبيه: {no_chase_share:.0f}٪ من الديون المفتوحة ({M(k['no_chase_receivables_usd'])}) على عملاء موثوقين لا تتم ملاحقتهم؛ "
            f"هذه مخاطرة تركّز يجب مراقبتها. أكبر المدينين: " + "، ".join(f"{d['counterparty']} ({M(d['balance_usd'])})" for d in debtors) + ".",
            f"الأموال تبقى محجوزة في كل شحنة بمتوسط {k['avg_cash_gap_days']:.0f} يوماً (الأسوأ {k['worst_cash_gap_days']} يوماً). "
            f"القروض القائمة {M(k['loans_outstanding_usd'])}، منها {k['loans_past_due']} قرضاً متأخراً عن موعده.",
            f"هناك {n_high} تنبيهاً عالي الخطورة و{len(an_list)} معاملة غير معتادة تحتاج مراجعة. "
            + (f"التوقع يشير إلى تدفق نقدي سالب في: {', '.join(neg_months)}." if neg_months else
               "التوقع لا يُظهر تدفقاً نقدياً سالباً في الأشهر الثلاثة القادمة."),
        ]
        actions = ["ملاحقة الفواتير المتأخرة لدى العملاء العاديين أولاً",
                   "سداد القروض المتأخرة أو إعادة جدولتها لتجنّب الرسوم",
                   "وضع سقف ائتماني للعملاء الموثوقين (no_chase) لتقليل التركّز",
                   "مراجعة الشحنات الخاسرة وتكاليف مرحلة الجمارك والعبور"]
    else:
        health = "iyi" if k["margin_pct"] > 20 and no_chase_share < 50 else "dikkat gerektiriyor"
        paras = [
            f"Genel finansal durum: {health}. {k['as_of']} itibarıyla toplam {M(k['total_invoiced_usd'])} faturalandı, "
            f"{M(k['collected_usd'])} tahsil edildi; müşterilerden {M(k['open_receivables_usd'])} alacak bulunuyor.",
            f"{k['shipments_total']} sevkiyattan brüt kâr {M(k['gross_margin_usd'])} (%{k['margin_pct']:.1f}); "
            f"{k['loss_making_shipments']} sevkiyat zarar etti. En kârlı varış noktası {best_city['destination_city']}, "
            f"en zayıfı {worst_city['destination_city']}.",
            f"Dikkat: açık alacakların %{no_chase_share:.0f}'i ({M(k['no_chase_receivables_usd'])}) takip edilmeyen güvenilir "
            f"müşterilerde; bu bir yoğunlaşma riskidir. En büyük borçlular: "
            + ", ".join(f"{d['counterparty']} ({M(d['balance_usd'])})" for d in debtors) + ".",
            f"Para her sevkiyatta ortalama {k['avg_cash_gap_days']:.0f} gün bağlı kalıyor (en kötü {k['worst_cash_gap_days']} gün). "
            f"Açık kredi borcu {M(k['loans_outstanding_usd'])}; {k['loans_past_due']} kredinin vadesi geçti.",
            f"{n_high} yüksek öncelikli uyarı ve incelenmesi gereken {len(an_list)} olağandışı işlem var. "
            + (f"Tahmin şu aylarda negatif nakit akışı gösteriyor: {', '.join(neg_months)}." if neg_months else
               "Önümüzdeki 3 ay için negatif nakit akışı öngörülmüyor."),
        ]
        actions = ["Önce standart müşterilerin vadesi geçmiş faturalarını takip edin",
                   "Vadesi geçen kredileri kapatın veya yeniden yapılandırın",
                   "Takip edilmeyen (no_chase) müşterilere kredi limiti koyun",
                   "Zarar eden sevkiyatları ve gümrük/geçiş aşaması maliyetlerini inceleyin"]
    return {"lang": lang, "paragraphs": paras, "actions": actions, "top_clients": top,
            "high_alerts": n_high, "anomalies": len(an_list)}
