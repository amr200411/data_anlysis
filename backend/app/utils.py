import csv
import io
import math
from datetime import date, datetime

import numpy as np
import pandas as pd


def clean(v):
    """pandas/numpy değerlerini JSON'a uygun Python değerlerine çevirir."""
    if isinstance(v, dict):
        return {k: clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [clean(x) for x in v]
    if isinstance(v, pd.DataFrame):
        return clean(v.to_dict("records"))
    if v is None or v is pd.NaT:
        return None
    if isinstance(v, pd.Timestamp):
        return v.date().isoformat()
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, (np.floating, float)):
        return None if math.isnan(v) else round(float(v), 4)
    return v


def to_csv(rows: list[dict]) -> str:
    """CSV dışa aktarımı — CSV/Formül enjeksiyonuna karşı (=, +, -, @ ile başlayan metinler) korunur."""
    buf = io.StringIO()
    if not rows:
        return ""
    w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    w.writeheader()
    for r in rows:
        safe = {}
        for k, v in r.items():
            if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r"):
                v = "'" + v
            safe[k] = v
        w.writerow(safe)
    return "﻿" + buf.getvalue()
