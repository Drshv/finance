from __future__ import annotations

from dataclasses import dataclass
from statistics import mean, median, multimode

import pandas as pd


@dataclass(frozen=True)
class Stats:
    count: int
    total: float
    avg: float | None
    med: float | None
    mode: float | None


def _safe_stats(amounts: list[float]) -> Stats:
    if not amounts:
        return Stats(count=0, total=0.0, avg=None, med=None, mode=None)
    modes = multimode(amounts)
    mode_value = None if len(modes) != 1 else float(modes[0])
    return Stats(
        count=len(amounts),
        total=float(sum(amounts)),
        avg=float(mean(amounts)),
        med=float(median(amounts)),
        mode=mode_value,
    )


def to_dataframe(transactions: list[dict] | list[object]) -> pd.DataFrame:
    """
    Accepts list of db.Transaction dataclasses or dict-like objects.
    Required fields: date, type, category_name, amount.
    """
    if not transactions:
        return pd.DataFrame(columns=["id", "date", "type", "category", "amount", "note"])

    rows = []
    for t in transactions:
        if isinstance(t, dict):
            rows.append(
                {
                    "id": t.get("id"),
                    "date": t.get("date"),
                    "type": t.get("type"),
                    "category": t.get("category_name") or t.get("category"),
                    "amount": float(t.get("amount", 0)),
                    "note": t.get("note"),
                }
            )
        else:
            rows.append(
                {
                    "id": getattr(t, "id", None),
                    "date": getattr(t, "date"),
                    "type": getattr(t, "type"),
                    "category": getattr(t, "category_name", getattr(t, "category", None)),
                    "amount": float(getattr(t, "amount")),
                    "note": getattr(t, "note", None),
                }
            )

    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df


def compute_stats(df: pd.DataFrame, txn_type: str) -> Stats:
    part = df[df["type"] == txn_type]
    amounts = part["amount"].astype(float).round(2).tolist()
    return _safe_stats(amounts)


def totals_by_category(df: pd.DataFrame, txn_type: str) -> pd.DataFrame:
    part = df[df["type"] == txn_type].copy()
    if part.empty:
        return pd.DataFrame(columns=["category", "total"])
    out = (
        part.groupby("category", as_index=False)["amount"]
        .sum()
        .rename(columns={"amount": "total"})
        .sort_values("total", ascending=False)
    )
    out["total"] = out["total"].round(2)
    return out


def totals_by_category_all(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=["type", "category", "total"])
    out = (
        df.groupby(["type", "category"], as_index=False)["amount"]
        .sum()
        .rename(columns={"amount": "total"})
        .sort_values(["type", "total"], ascending=[True, False])
    )
    out["total"] = out["total"].round(2)
    return out

