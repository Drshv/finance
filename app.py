from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

import db as dbm
from analytics import compute_stats, to_dataframe, totals_by_category, totals_by_category_all
from reports import build_report, export_pdf_bytes, export_txt_bytes


APP_TITLE = "Анализ доходов и расходов домохозяйства"
DB_PATH = Path(__file__).with_name("finance.sqlite3")


def _money_2(x: float) -> float:
    # Strict 2-decimal rounding, friendly for finance inputs
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _preset_period(preset: str) -> tuple[date, date]:
    today = date.today()
    if preset == "День":
        return today, today
    if preset == "Неделя":
        start = today - timedelta(days=today.weekday())
        end = start + timedelta(days=6)
        return start, end
    if preset == "Месяц":
        start = today.replace(day=1)
        if start.month == 12:
            next_month = start.replace(year=start.year + 1, month=1)
        else:
            next_month = start.replace(month=start.month + 1)
        end = next_month - timedelta(days=1)
        return start, end
    if preset == "Год":
        start = date(today.year, 1, 1)
        end = date(today.year, 12, 31)
        return start, end
    # По умолчанию: текущий месяц
    return _preset_period("Месяц")


def _fmt_money(x: float | None) -> str:
    if x is None:
        return "—"
    return f"{x:,.2f}".replace(",", " ")


def _txn_label(t: dbm.Transaction) -> str:
    kind = "Доход" if t.type == "income" else "Расход"
    return f"#{t.id} | {t.date} | {kind} | {t.category_name} | {_fmt_money(t.amount)}"


def main() -> None:
    st.set_page_config(page_title=APP_TITLE, layout="wide")
    st.title(APP_TITLE)

    dbm.init_db(DB_PATH)

    with st.sidebar:
        st.header("Период отчёта")
        preset = st.selectbox("Выбор периода", ["День", "Неделя", "Месяц", "Год", "Произвольно"])
        if preset == "Произвольно":
            d_from = st.date_input("Дата начала", value=date.today().replace(day=1))
            d_to = st.date_input("Дата окончания", value=date.today())
        else:
            d_from, d_to = _preset_period(preset)
            st.caption(f"{d_from.isoformat()} — {d_to.isoformat()}")

        st.divider()
        st.header("Категории")
        cats = dbm.list_categories(DB_PATH)
        cat_names = [c.name for c in cats]
        st.write("Предустановленные и пользовательские категории:")
        st.write(", ".join(cat_names) if cat_names else "—")
        with st.form("add_category_form", clear_on_submit=True):
            new_cat = st.text_input("Добавить категорию")
            add_cat_btn = st.form_submit_button("Добавить")
            if add_cat_btn:
                try:
                    dbm.add_category(DB_PATH, new_cat)
                    st.success("Категория добавлена.")
                    st.rerun()
                except Exception as e:
                    st.error(str(e))

    # Data slice
    txns = dbm.list_transactions(DB_PATH, date_from=d_from.isoformat(), date_to=d_to.isoformat())
    df = to_dataframe(txns)

    col_left, col_right = st.columns([1.05, 0.95], gap="large")

    with col_left:
        st.subheader("Ввод данных (доход/расход)")
        cats = dbm.list_categories(DB_PATH)
        cat_map = {c.name: c.id for c in cats}
        if not cats:
            st.warning("Сначала добавьте хотя бы одну категорию.")
        with st.form("add_txn_form", clear_on_submit=True):
            t_type_ru = st.radio("Тип", ["Доход", "Расход"], horizontal=True)
            t_type: dbm.TxnType = "income" if t_type_ru == "Доход" else "expense"
            t_date = st.date_input("Дата", value=date.today())
            t_cat_name = st.selectbox("Категория", options=list(cat_map.keys()))
            amount = st.number_input("Сумма", min_value=0.0, value=0.0, step=10.0, format="%.2f")
            note = st.text_input("Комментарий (необязательно)")
            submitted = st.form_submit_button("Добавить запись")
            if submitted:
                try:
                    dbm.add_transaction(
                        DB_PATH,
                        date=t_date.isoformat(),
                        type=t_type,
                        category_id=cat_map[t_cat_name],
                        amount=_money_2(float(amount)),
                        note=note.strip() or None,
                    )
                    st.success("Запись добавлена.")
                    st.rerun()
                except Exception as e:
                    st.error(str(e))

        st.divider()
        st.subheader("Редактирование / удаление")
        all_txns = dbm.list_transactions(DB_PATH, date_from=d_from.isoformat(), date_to=d_to.isoformat())
        if not all_txns:
            st.info("В выбранном периоде нет записей.")
        else:
            selected = st.selectbox(
                "Выберите запись",
                options=all_txns,
                format_func=_txn_label,
            )
            selected_full = dbm.get_transaction(DB_PATH, selected.id)
            if selected_full:
                with st.form("edit_txn_form"):
                    t_type_ru_e = st.radio(
                        "Тип (ред.)",
                        ["Доход", "Расход"],
                        horizontal=True,
                        index=0 if selected_full.type == "income" else 1,
                    )
                    t_type_e: dbm.TxnType = "income" if t_type_ru_e == "Доход" else "expense"
                    t_date_e = st.date_input("Дата (ред.)", value=datetime.fromisoformat(selected_full.date).date())
                    t_cat_e = st.selectbox(
                        "Категория (ред.)",
                        options=list(cat_map.keys()),
                        index=list(cat_map.keys()).index(selected_full.category_name)
                        if selected_full.category_name in cat_map
                        else 0,
                    )
                    amount_e = st.number_input(
                        "Сумма (ред.)",
                        min_value=0.0,
                        value=float(selected_full.amount),
                        step=10.0,
                        format="%.2f",
                    )
                    note_e = st.text_input("Комментарий (ред.)", value=selected_full.note or "")

                    c1, c2 = st.columns(2)
                    save_btn = c1.form_submit_button("Сохранить изменения")
                    del_btn = c2.form_submit_button("Удалить запись")

                    if save_btn:
                        try:
                            dbm.update_transaction(
                                DB_PATH,
                                txn_id=selected_full.id,
                                date=t_date_e.isoformat(),
                                type=t_type_e,
                                category_id=cat_map[t_cat_e],
                                amount=_money_2(float(amount_e)),
                                note=note_e.strip() or None,
                            )
                            st.success("Изменения сохранены.")
                            st.rerun()
                        except Exception as e:
                            st.error(str(e))

                    if del_btn:
                        try:
                            dbm.delete_transaction(DB_PATH, selected_full.id)
                            st.success("Запись удалена.")
                            st.rerun()
                        except Exception as e:
                            st.error(str(e))

    with col_right:
        st.subheader("Статистика за период")
        inc = compute_stats(df, "income")
        exp = compute_stats(df, "expense")
        balance = (inc.total - exp.total) if (inc.count + exp.count) > 0 else 0.0

        m1, m2, m3 = st.columns(3)
        m1.metric("Доходы (сумма)", _fmt_money(inc.total))
        m2.metric("Расходы (сумма)", _fmt_money(exp.total))
        m3.metric("Баланс", _fmt_money(balance))

        st.write(
            pd.DataFrame(
                [
                    {
                        "Тип": "Доход",
                        "Кол-во": inc.count,
                        "Среднее": _fmt_money(inc.avg),
                        "Медиана": _fmt_money(inc.med),
                        "Мода": _fmt_money(inc.mode),
                    },
                    {
                        "Тип": "Расход",
                        "Кол-во": exp.count,
                        "Среднее": _fmt_money(exp.avg),
                        "Медиана": _fmt_money(exp.med),
                        "Мода": _fmt_money(exp.mode),
                    },
                ]
            )
        )

        st.divider()
        st.subheader("Визуализация")

        inc_by_cat = totals_by_category(df, "income")
        exp_by_cat = totals_by_category(df, "expense")

        cpie1, cpie2 = st.columns(2)
        with cpie1:
            st.caption("Круговая диаграмма доходов")
            if inc_by_cat.empty:
                st.info("Нет данных по доходам.")
            else:
                fig = px.pie(inc_by_cat, names="category", values="total", hole=0.35)
                st.plotly_chart(fig, use_container_width=True)

        with cpie2:
            st.caption("Круговая диаграмма расходов")
            if exp_by_cat.empty:
                st.info("Нет данных по расходам.")
            else:
                fig = px.pie(exp_by_cat, names="category", values="total", hole=0.35)
                st.plotly_chart(fig, use_container_width=True)

        st.caption("Столбчатая диаграмма по категориям (доходы/расходы)")
        both = totals_by_category_all(df)
        if both.empty:
            st.info("Нет данных для диаграммы по категориям.")
        else:
            fig = px.bar(
                both,
                x="category",
                y="total",
                color="type",
                barmode="group",
                labels={"category": "Категория", "total": "Сумма", "type": "Тип"},
            )
            st.plotly_chart(fig, use_container_width=True)

        st.divider()
        st.subheader("Отчёт и экспорт")
        report = build_report(df, d_from, d_to)
        st.text_area("Предпросмотр отчёта (TXT)", value=report.text, height=260)

        txt_bytes = export_txt_bytes(report)
        try:
            pdf_bytes = export_pdf_bytes(report)
        except Exception as exc:
            pdf_bytes = None
            st.warning(f"Не удалось сформировать PDF: {exc}")

        e1, e2 = st.columns(2)
        e1.download_button(
            "Скачать TXT",
            data=txt_bytes,
            file_name=f"report_{d_from.isoformat()}_{d_to.isoformat()}.txt",
            mime="text/plain",
        )
        e2.download_button(
            "Скачать PDF",
            data=pdf_bytes or b"",
            file_name=f"report_{d_from.isoformat()}_{d_to.isoformat()}.pdf",
            mime="application/pdf",
            disabled=pdf_bytes is None,
        )

    st.divider()
    st.subheader("Данные (таблица)")
    if df.empty:
        st.info("Пока нет записей. Добавьте доход или расход слева.")
    else:
        st.dataframe(
            df.sort_values(["date", "id"], ascending=[False, False]),
            use_container_width=True,
            hide_index=True,
        )


if __name__ == "__main__":
    main()

