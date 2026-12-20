# utils/family_charts.py
import pandas as pd
import sqlite3
from pathlib import Path
import plotly.express as px
import streamlit as st
from datetime import datetime, timedelta
from itertools import cycle

from utils.father_chart_theme import style_father_chart

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "daily_jobs.db"


# -----------------------------------------------------------
# 🔍 Load 1-year CM/PM + department
# -----------------------------------------------------------
def load_family_year_data(family_tags, days_back=365):
    date_to = datetime.today().date()
    date_from = date_to - timedelta(days=days_back)

    placeholders = ",".join(["?"] * len(family_tags))
    params = family_tags + [str(date_from), str(date_to)]

    query = f"""
        SELECT Object_Tag, job_type, department
        FROM job_reports
        WHERE Object_Tag IN ({placeholders})
        AND date BETWEEN ? AND ?
    """

    try:
        with sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True) as conn:
            df = pd.read_sql_query(query, conn, params=params)
    except:
        return pd.DataFrame()

    df["job_type"] = df["job_type"].astype(str).str.upper()
    df["department"] = df["department"].astype(str).fillna("Unknown")
    return df


# -----------------------------------------------------------
# 📊 Render Family Charts (CM/PM) stacked by department
# -----------------------------------------------------------
def render_family_cm_pm_charts(family_tags):
    df = load_family_year_data(family_tags)

    if df.empty:
        st.warning("No CM/PM records found for the last 12 months.")
        return

    # Aggregate PM & CM counts grouped by department
    df_grouped = (
        df.groupby(["Object_Tag", "job_type", "department"])
        .size()
        .reset_index(name="Count")
    )

    # Determine top 7 tags by total activity
    total_counts = (
        df_grouped.groupby("Object_Tag")["Count"].sum().sort_values(ascending=False)
    )
    top7_tags = total_counts.head(7).index.tolist()

    df_grouped = df_grouped[df_grouped["Object_Tag"].isin(top7_tags)]

    departments = sorted(df_grouped["department"].unique())
    colors = dict(zip(departments, cycle(px.colors.qualitative.Dark24)))
    st.caption("Job counts by department for up to seven family tags with the most activity.")

    for column, job_type, title in zip(
        st.columns(2), ("PM", "CM"), ("Preventive Maintenance", "Corrective Maintenance")
    ):
        with column:
            records = df_grouped[df_grouped["job_type"] == job_type]
            if records.empty:
                st.info(f"No {job_type} records for this family.")
                continue
            fig = px.bar(
                records,
                x="Object_Tag",
                y="Count",
                color="department",
                color_discrete_map=colors,
                category_orders={"Object_Tag": top7_tags, "department": departments},
                labels={"Object_Tag": "Family Tag", "Count": "Job Count", "department": "Department"},
                barmode="stack",
                text="Count",
            )
            style_father_chart(fig, title)
            fig.update_layout(uniformtext=dict(minsize=10, mode="hide"))
            fig.update_traces(
                textposition="inside",
                hovertemplate="<b>%{x}</b><br>%{fullData.name}: %{y:,d} jobs<extra></extra>",
            )
            st.plotly_chart(fig, use_container_width=True)
