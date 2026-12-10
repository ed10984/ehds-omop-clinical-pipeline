"""Interactive Streamlit dashboard connected directly to the local DuckDB OMOP CDM warehouse.

Displays:
1. Top-level KPIs (pseudonymized patients, valid visits, Type 2 Diabetes cohort, DQD quarantine).
2. HbA1c (LOINC 4548-4 / OMOP 3004410) distribution chart with ADA clinical thresholds.
3. Interactive explorer with filters for ``cdm.person``, ``cdm.visit_occurrence``,
   and ``marts_rwe.cohort_diabetes_t2``.

Run locally with:
    .venv/bin/streamlit run src/app_dashboard.py
"""

from __future__ import annotations

import os
from pathlib import Path

import altair as alt
import duckdb
import pandas as pd
import streamlit as st

DEFAULT_DB_PATH = Path(os.getenv("OMOP_DUCKDB_PATH", "data/warehouse/omop_cdm.duckdb"))

TABLE_OPTIONS: dict[str, tuple[str, str]] = {
    "cohort_diabetes_t2 (Gold RWE)": (
        "marts_rwe.cohort_diabetes_t2",
        "Coorte analítica de pacientes com Diabetes Tipo 2, última HbA1c e medicações ativas.",
    ),
    "person (OMOP CDM v5.4)": (
        "cdm.person",
        "Tabela core de pacientes pseudonimizados (zero PII — person_source_value em SHA-256).",
    ),
    "visit_occurrence (OMOP CDM v5.4)": (
        "cdm.visit_occurrence",
        "Consultas clínicas válidas após quarentena temporal OHDSI DQD.",
    ),
}


@st.cache_data(ttl=60)
def query_df(db_path_str: str, sql: str) -> pd.DataFrame:
    """Execute a read-only SQL query against the DuckDB warehouse."""
    con = duckdb.connect(db_path_str, read_only=True)
    try:
        return con.execute(sql).fetchdf()
    finally:
        con.close()


def load_kpis(db_path: Path) -> dict[str, int]:
    """Fetch top-level clinical and governance KPIs from DuckDB."""
    sql = """
        select
            (select count(*) from cdm.person) as total_patients,
            (select count(*) from cdm.visit_occurrence) as total_visits,
            (select count(*) from marts_rwe.cohort_diabetes_t2) as total_t2dm_cohort,
            (
                (select count(*) from quarantine.quarantine_invalid_visits)
                + (select count(*) from quarantine.quarantine_invalid_measurements)
            ) as total_quarantined
    """
    row = query_df(str(db_path), sql).iloc[0]
    return {
        "total_patients": int(row["total_patients"]),
        "total_visits": int(row["total_visits"]),
        "total_t2dm_cohort": int(row["total_t2dm_cohort"]),
        "total_quarantined": int(row["total_quarantined"]),
    }


def load_hba1c_data(db_path: Path, scope: str) -> pd.DataFrame:
    """Load valid HbA1c values either across all measurements or latest per T2DM patient."""
    if scope == "Última HbA1c da coorte Diabetes Tipo 2":
        sql = """
            select
                person_id,
                latest_hba1c_value as hba1c_pct,
                glycemic_control_category as grupo
            from marts_rwe.cohort_diabetes_t2
            where latest_hba1c_value is not null
        """
    else:
        sql = """
            select
                m.person_id,
                m.value_as_number as hba1c_pct,
                case
                    when c.person_id is not null then 'Diabetes Tipo 2'
                    else 'Sem diagnóstico DM2'
                end as grupo
            from cdm.measurement m
            left join marts_rwe.cohort_diabetes_t2 c
                on m.person_id = c.person_id
            where m.measurement_concept_id = 3004410
              and m.value_as_number is not null
        """
    return query_df(str(db_path), sql)


def build_hba1c_chart(df: pd.DataFrame) -> alt.LayerChart:
    """Build an Altair vertical histogram of HbA1c (%) with clinical ADA reference thresholds."""
    binned = df.copy()
    step = 0.5
    binned["bin_start"] = (binned["hba1c_pct"] // step) * step
    binned["bin_end"] = binned["bin_start"] + step
    agg = (
        binned.groupby(["bin_start", "bin_end", "grupo"], as_index=False)
        .size()
        .rename(columns={"size": "contagem"})
        .sort_values(["bin_start", "grupo"])
    )
    agg["y1"] = agg.groupby("bin_start")["contagem"].cumsum()
    agg["y0"] = agg["y1"] - agg["contagem"]
    agg["faixa"] = agg.apply(
        lambda r: f"{r['bin_start']:.1f}% – {r['bin_end']:.1f}%", axis=1
    )

    x_min = float(agg["bin_start"].min())
    x_max = float(agg["bin_end"].max())
    y_max = int(agg["y1"].max())

    histogram = (
        alt.Chart(agg)
        .mark_rect(opacity=0.88, stroke="white", strokeWidth=1)
        .encode(
            x=alt.X(
                "bin_start:Q",
                title="HbA1c (%)",
                scale=alt.Scale(domain=[x_min, x_max], nice=False),
            ),
            x2=alt.X2("bin_end:Q"),
            y=alt.Y(
                "y0:Q",
                title="Número de medições",
                scale=alt.Scale(domain=[0, y_max + 4]),
            ),
            y2=alt.Y2("y1:Q"),
            color=alt.Color("grupo:N", title="Estrato clínico"),
            tooltip=[
                alt.Tooltip("faixa:N", title="Faixa HbA1c"),
                alt.Tooltip("grupo:N", title="Estrato"),
                alt.Tooltip("contagem:Q", title="Medições"),
            ],
        )
    )

    thresholds_df = pd.DataFrame(
        [
            {"valor": 5.7, "referencia": "Pré-diabetes (5.7%)"},
            {"valor": 6.5, "referencia": "Diagnóstico DM2 (6.5%)"},
            {"valor": 7.0, "referencia": "Meta ADA (7.0%)"},
        ]
    )
    rules = (
        alt.Chart(thresholds_df)
        .mark_rule(strokeDash=[5, 4], strokeWidth=2, color="#d62728")
        .encode(
            x=alt.X("valor:Q"),
            tooltip=[alt.Tooltip("referencia:N", title="Referência clínica")],
        )
    )

    return (histogram + rules).properties(height=360)


def filter_person_table(df: pd.DataFrame) -> pd.DataFrame:
    """Interactive filters for cdm.person."""
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        genders = sorted(df["gender_source_value"].dropna().unique().tolist())
        sel_gender = st.multiselect("Gênero", options=genders, default=genders)
    with c2:
        races = sorted(df["race_source_value"].dropna().unique().tolist())
        sel_race = st.multiselect("Raça", options=races, default=races)
    with c3:
        min_yr, max_yr = int(df["year_of_birth"].min()), int(df["year_of_birth"].max())
        yr_range = st.slider(
            "Ano de nascimento", min_value=min_yr, max_value=max_yr, value=(min_yr, max_yr)
        )
    with c4:
        search_txt = st.text_input(
            "Buscar person_id ou hash",
            placeholder="Ex.: 12 ou c5db7d",
        ).strip()

    filtered = df[
        df["gender_source_value"].isin(sel_gender)
        & df["race_source_value"].isin(sel_race)
        & df["year_of_birth"].between(yr_range[0], yr_range[1])
    ]
    if search_txt:
        mask = filtered["person_id"].astype(str).str.contains(
            search_txt, case=False, na=False
        ) | filtered["person_source_value"].astype(str).str.contains(
            search_txt, case=False, na=False
        )
        filtered = filtered[mask]
    return filtered


def filter_visit_table(df: pd.DataFrame) -> pd.DataFrame:
    """Interactive filters for cdm.visit_occurrence."""
    df = df.copy()
    df["visit_start_date"] = pd.to_datetime(df["visit_start_date"]).dt.date

    c1, c2, c3 = st.columns(3)
    with c1:
        classes = sorted(df["visit_source_value"].dropna().unique().tolist())
        sel_classes = st.multiselect("Tipo de consulta", options=classes, default=classes)
    with c2:
        min_dt = df["visit_start_date"].min()
        max_dt = df["visit_start_date"].max()
        date_range = st.date_input(
            "Período da consulta",
            value=(min_dt, max_dt),
            min_value=min_dt,
            max_value=max_dt,
        )
    with c3:
        person_filter = st.text_input("Filtrar por person_id", placeholder="Ex.: 1").strip()

    filtered = df[df["visit_source_value"].isin(sel_classes)]
    if isinstance(date_range, tuple) and len(date_range) == 2:
        start_d, end_d = date_range
        filtered = filtered[
            (filtered["visit_start_date"] >= start_d) & (filtered["visit_start_date"] <= end_d)
        ]
    if person_filter:
        filtered = filtered[filtered["person_id"].astype(str) == person_filter]
    return filtered


def filter_cohort_table(df: pd.DataFrame) -> pd.DataFrame:
    """Interactive filters for marts_rwe.cohort_diabetes_t2."""
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        categories = sorted(df["glycemic_control_category"].dropna().unique().tolist())
        sel_cats = st.multiselect(
            "Controle glicêmico", options=categories, default=categories
        )
    with c2:
        htn_opt = st.selectbox("Hipertensão associada", ["Todos", "Sim", "Não"])
    with c3:
        min_val = float(df["latest_hba1c_value"].min())
        max_val = float(df["latest_hba1c_value"].max())
        hba1c_range = st.slider(
            "Última HbA1c (%)",
            min_value=round(min_val, 1),
            max_value=round(max_val, 1),
            value=(round(min_val, 1), round(max_val, 1)),
            step=0.1,
        )
    with c4:
        med_opt = st.selectbox(
            "Terapia ativa",
            ["Todos", "Metformina ativa", "Insulina ativa"],
        )

    filtered = df[
        df["glycemic_control_category"].isin(sel_cats)
        & df["latest_hba1c_value"].between(hba1c_range[0], hba1c_range[1])
    ]
    if htn_opt == "Sim":
        filtered = filtered[filtered["has_hypertension_comorbidity"]]
    elif htn_opt == "Não":
        filtered = filtered[~filtered["has_hypertension_comorbidity"]]

    if med_opt == "Metformina ativa":
        filtered = filtered[filtered["has_active_metformin"]]
    elif med_opt == "Insulina ativa":
        filtered = filtered[filtered["has_active_insulin"]]
    return filtered


def main() -> None:
    st.set_page_config(
        page_title="EHDS OMOP CDM v5.4 — Clinical RWE Dashboard",
        page_icon="🩺",
        layout="wide",
    )

    st.title("🩺 EHDS OMOP CDM v5.4 — Clinical RWE Dashboard")
    st.caption(
        "Conectado diretamente ao warehouse DuckDB local (`data/warehouse/omop_cdm.duckdb`) "
        "com dados pseudonimizados (RGPD/SHA-256) e validados por regras OHDSI DQD."
    )

    if not DEFAULT_DB_PATH.exists():
        st.error(
            f"Warehouse DuckDB não encontrado em `{DEFAULT_DB_PATH}`. "
            "Execute `make pipeline` para gerar os dados e construir o banco OMOP CDM."
        )
        st.stop()

    # 1. Top-level KPIs
    kpis = load_kpis(DEFAULT_DB_PATH)
    t2dm_pct = (
        (kpis["total_t2dm_cohort"] / kpis["total_patients"] * 100.0)
        if kpis["total_patients"] > 0
        else 0.0
    )

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Pacientes Pseudonimizados", f"{kpis['total_patients']:,}")
    k2.metric("Consultas Válidas (OMOP)", f"{kpis['total_visits']:,}")
    k3.metric(
        "Coorte Diabetes Tipo 2",
        f"{kpis['total_t2dm_cohort']:,}",
        delta=f"{t2dm_pct:.1f}% da população",
        delta_color="off",
    )
    k4.metric(
        "Isolados em Quarentena (DQD)",
        f"{kpis['total_quarantined']:,}",
        delta="0 perdas silenciosas",
        delta_color="off",
    )

    st.divider()

    # 2. HbA1c Distribution Chart
    st.subheader("Distribuição de Hemoglobina Glicada — HbA1c (LOINC 4548-4 / OMOP 3004410)")
    scope = st.radio(
        "Escopo do gráfico",
        options=[
            "Todas as medições válidas",
            "Última HbA1c da coorte Diabetes Tipo 2",
        ],
        horizontal=True,
    )
    hba1c_df = load_hba1c_data(DEFAULT_DB_PATH, scope=scope)

    chart_col, stats_col = st.columns([3, 1])
    with chart_col:
        st.altair_chart(build_hba1c_chart(hba1c_df), width="stretch")
    with stats_col:
        st.markdown("**Resumo estatístico (HbA1c %)**")
        st.metric("Medições válidas", f"{len(hba1c_df):,}")
        st.metric("Média", f"{hba1c_df['hba1c_pct'].mean():.2f}%")
        st.metric("Mediana", f"{hba1c_df['hba1c_pct'].median():.2f}%")
        st.metric(
            "Faixa observada",
            f"{hba1c_df['hba1c_pct'].min():.1f}% – {hba1c_df['hba1c_pct'].max():.1f}%",
        )

    st.divider()

    # 3. Interactive Table Explorer
    st.subheader("Explorador Interativo das Tabelas OMOP CDM & RWE")
    selected_label = st.selectbox("Selecione a tabela", options=list(TABLE_OPTIONS.keys()))
    table_fqn, table_desc = TABLE_OPTIONS[selected_label]
    st.caption(f"Tabela `{table_fqn}` — {table_desc}")

    raw_table_df = query_df(str(DEFAULT_DB_PATH), f"select * from {table_fqn}")

    if table_fqn == "cdm.person":
        filtered_df = filter_person_table(raw_table_df)
    elif table_fqn == "cdm.visit_occurrence":
        filtered_df = filter_visit_table(raw_table_df)
    else:
        filtered_df = filter_cohort_table(raw_table_df)

    st.write(f"Exibindo **{len(filtered_df):,}** de **{len(raw_table_df):,}** registros.")
    st.dataframe(filtered_df, width="stretch", hide_index=True)

    csv_bytes = filtered_df.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="Baixar seleção em CSV (pseudonimizado)",
        data=csv_bytes,
        file_name=f"{table_fqn.replace('.', '_')}_filtered.csv",
        mime="text/csv",
    )


if __name__ == "__main__":
    main()
