from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd
from fpdf import FPDF

from analytics import Stats, compute_stats, totals_by_category


@dataclass(frozen=True)
class Report:
    title: str
    period_from: date
    period_to: date
    text: str


def build_report(df: pd.DataFrame, period_from: date, period_to: date) -> Report:
    title = "Отчёт по доходам и расходам домохозяйства"

    income_stats: Stats = compute_stats(df, "income")
    expense_stats: Stats = compute_stats(df, "expense")

    inc_by_cat = totals_by_category(df, "income")
    exp_by_cat = totals_by_category(df, "expense")

    def _fmt_money(x: float | None) -> str:
        return "—" if x is None else f"{x:,.2f}".replace(",", " ")

    lines: list[str] = []
    lines.append(title)
    lines.append(f"Период: {period_from.isoformat()} — {period_to.isoformat()}")
    lines.append("")

    lines.append("Сводка по доходам:")
    lines.append(f"- Кол-во записей: {income_stats.count}")
    lines.append(f"- Сумма: {_fmt_money(income_stats.total)}")
    lines.append(f"- Среднее: {_fmt_money(income_stats.avg)}")
    lines.append(f"- Медиана: {_fmt_money(income_stats.med)}")
    lines.append(f"- Мода: {_fmt_money(income_stats.mode)}")
    lines.append("")

    lines.append("Сводка по расходам:")
    lines.append(f"- Кол-во записей: {expense_stats.count}")
    lines.append(f"- Сумма: {_fmt_money(expense_stats.total)}")
    lines.append(f"- Среднее: {_fmt_money(expense_stats.avg)}")
    lines.append(f"- Медиана: {_fmt_money(expense_stats.med)}")
    lines.append(f"- Мода: {_fmt_money(expense_stats.mode)}")
    lines.append("")

    balance = income_stats.total - expense_stats.total
    lines.append(f"Баланс (доходы − расходы): {_fmt_money(balance)}")
    lines.append("")

    def _section_table(df_cat: pd.DataFrame, header: str) -> None:
        lines.append(header)
        if df_cat.empty:
            lines.append("- (нет данных)")
            lines.append("")
            return
        for _, r in df_cat.iterrows():
            lines.append(f"- {r['category']}: {_fmt_money(float(r['total']))}")
        lines.append("")

    _section_table(inc_by_cat, "Доходы по категориям:")
    _section_table(exp_by_cat, "Расходы по категориям:")

    return Report(
        title=title,
        period_from=period_from,
        period_to=period_to,
        text="\n".join(lines).strip() + "\n",
    )


def export_txt_bytes(report: Report) -> bytes:
    return report.text.encode("utf-8")


def _normalize_pdf_text(text: str, *, ascii_only: bool) -> str:
    text = (
        text.replace("\u2014", "-")
        .replace("\u2212", "-")
        .replace("\u2013", "-")
        .replace("\u00a0", " ")
    )
    if ascii_only:
        text = text.encode("ascii", "replace").decode("ascii")
    return text


def _load_pdf_font(pdf: FPDF) -> bool:
    for candidate in (
        Path(r"C:\Windows\Fonts\arial.ttf"),
        Path(r"C:\Windows\Fonts\DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ):
        if not candidate.exists():
            continue
        try:
            pdf.add_font("main", "", str(candidate))
            pdf.set_font("main", size=11)
            return True
        except Exception:
            continue
    pdf.set_font("Helvetica", size=11)
    return False


def export_pdf_bytes(report: Report) -> bytes:
    pdf = FPDF(orientation="P", unit="mm", format="A4")
    pdf.set_margins(left=15, top=15, right=15)
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    font_loaded = _load_pdf_font(pdf)
    text = _normalize_pdf_text(report.text, ascii_only=not font_loaded)

    line_height = 6
    usable_width = pdf.w - pdf.l_margin - pdf.r_margin

    for line in text.splitlines():
        pdf.set_x(pdf.l_margin)
        if not line:
            pdf.ln(line_height)
            continue
        pdf.multi_cell(usable_width, line_height, line)

    out = pdf.output()
    if isinstance(out, (bytes, bytearray)):
        return bytes(out)
    return out.encode("latin-1", errors="ignore")

