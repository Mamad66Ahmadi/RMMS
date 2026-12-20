#other_trains_comparison.py

import sqlite3
import pandas as pd
import plotly.graph_objects as go
from plotly.colors import qualitative
import streamlit as st
from datetime import datetime, timedelta
from pathlib import Path

import re

from utils.standby_comparison import get_standby_variants   # ← USE YOUR FUNCTION
from utils.father_chart_theme import style_father_chart

DB_PATH = Path(__file__).resolve().parents[1] / "data" / "daily_jobs.db"


def get_typical_family(active_tag: str):
    """
    Build full typical family:
      - use get_standby_variants(active_tag)
      - find typical trains for active tag + each standby
      - stop when next train does NOT exist
      - return sorted unique list of real tags in objects table
    """

    # -----------------------------------------
    # Helper: extract parts needed for variants
    # -----------------------------------------
    def extract_train_info(tag: str):
        """
        Return (prefix, train_number, suffix, tail)
        prefix:   "104-KM-"
        train_number: "301"
        suffix:   "A"
        tail:     "-AM1A" or "" if nothing after train block
        """
        parts = tag.split("-")
        if len(parts) < 3:
            return None

        block = parts[2]  # e.g., "301A", "101B", "101AM1A"

        m = re.match(r"(\d{3})(.*)", block)
        if not m:
            return None

        number_block = m.group(1)      # "301"
        suffix = m.group(2)            # "A"
        prefix = "-".join(parts[:2]) + "-"
        tail = "-" + "-".join(parts[3:]) if len(parts) > 3 else ""

        return prefix, number_block, suffix, tail

    # -----------------------------------------
    # Load full prefix group from DB once
    # -----------------------------------------
    parts = active_tag.split("-")
    prefix_main = "-".join(parts[:2]) + "-"

    db_uri = f"file:{DB_PATH}?mode=ro"

    try:
        with sqlite3.connect(db_uri, uri=True, timeout=5) as conn:
            conn.execute("PRAGMA busy_timeout = 5000")
            df = pd.read_sql_query(
                "SELECT Object_Tag FROM objects WHERE Object_Tag LIKE ?",
                conn,
                params=[prefix_main + "%"],
            )
    except Exception:
        return []

    existing = set(df["Object_Tag"].astype(str).tolist())

    # -----------------------------------------
    # Collect standbys using your existing function
    # -----------------------------------------
    standbys = get_standby_variants(active_tag)

    # The set of tags we will return
    result = set()
    result.add(active_tag)
    result.update(standbys)

    # -----------------------------------------
    # Generate typical trains for a tag
    # -----------------------------------------
    def generate_typicals(tag):
        info = extract_train_info(tag)
        if not info:
            return []

        prefix, num_block, suffix, tail = info

        typicals = []
        miss_count = 0   # count consecutive missing trains

        # Check trains 1 through 6
        for t in range(1, 7):
            new_train_block = f"{t}{num_block[1:]}"
            candidate = f"{prefix}{new_train_block}{suffix}{tail}"

            if candidate in existing:
                typicals.append(candidate)
                miss_count = 0   # reset misses
            else:
                miss_count += 1
                if miss_count >= 2:  # stop after TWO consecutive failures
                    break

        return typicals


    # -----------------------------------------
    # Apply typical generation for active + standby
    # -----------------------------------------
    for t in [active_tag] + standbys:
        for variant in generate_typicals(t):
            result.add(variant)
    return sorted(result)


# --------------------------------------------------------------##################################
#            Charts and stats 
# --------------------------------------------------------------#################################

def render_typical_trains_comparison(active_tag: str, *, get_group_members=None):
    """
    Build two stacked bar charts (PM and CM) + summary statistics
    for related tags or father groups across the last 12 months.
    """

    # ===============================================
    # 1️⃣ Load all typical family tags
    # ===============================================
    tags = get_typical_family(active_tag)
    job_tags = tags
    comparison_title = f"Typical Family of {active_tag}"
    comparison_scope = "in its typical family"
    if get_group_members is not None:
        members = []
        for father in tags:
            family = get_group_members(father)
            if family:
                members.extend((tag, father) for tag in set(family) | {father})
        groups = pd.DataFrame(members, columns=["Object_Tag", "Father"])
        tags = groups["Father"].unique().tolist()
        job_tags = groups["Object_Tag"].unique().tolist()
        comparison_scope = "across the compared father groups"

    if len(tags) < 2:
        message = ("No comparable father tags found." if get_group_members is not None
                   else "No typical family found for this tag.")
        st.info(f"⚠️ {message}")
        return

    if get_group_members is not None:
        st.caption("Monthly job counts for the last 12 months. Each group includes the father tag and all its descendants.")

    max_tags = 10

    # ===============================================
    # 2️⃣ Prepare date range (last 12 months)
    # ===============================================
    today = datetime.today().date()
    year_ago = today - timedelta(days=365)
    months = pd.date_range(start=year_ago.replace(day=1), end=today, freq="MS").strftime("%Y-%m")

    # ===============================================
    # 3️⃣ Single DB query for ALL statistics
    # ===============================================
    db_uri = f"file:{DB_PATH}?mode=ro"

    try:
        with sqlite3.connect(db_uri, uri=True, timeout=5) as conn:
            conn.execute("PRAGMA busy_timeout = 5000")

            df = pd.read_sql_query(
                f"""
                SELECT Object_Tag, job_type, date
                FROM job_reports
                WHERE Object_Tag IN ({','.join(['?'] * len(job_tags))})
                AND date >= ? AND date < ?
                """,
                conn,
                params=job_tags + [year_ago.isoformat(), (today + timedelta(days=1)).isoformat()],
            )

    except Exception as e:
        st.error(f"Database error: {e}")
        return

    if df.empty:
        st.info("No job records found for these tags in the last year.")
        return

    if get_group_members is not None:
        df = df.merge(groups, on="Object_Tag").drop(columns="Object_Tag").rename(columns={"Father": "Object_Tag"})

    # Preprocessing
    df["date"] = pd.to_datetime(df["date"])
    df["month"] = df["date"].dt.strftime("%Y-%m")
    df["job_type"] = df["job_type"].str.upper()

    # ===============================================
    # 4️⃣ Pivot tables (PM / CM monthly)
    # ===============================================
    pm_pivot = (
        df[df["job_type"] == "PM"]
        .groupby(["month", "Object_Tag"]).size()
        .unstack(fill_value=0)
        .reindex(months, fill_value=0)
    )

    cm_pivot = (
        df[df["job_type"] == "CM"]
        .groupby(["month", "Object_Tag"]).size()
        .unstack(fill_value=0)
        .reindex(months, fill_value=0)
    )

    pm_counts = pm_pivot.reindex(columns=tags, fill_value=0).sum()
    cm_counts = cm_pivot.reindex(columns=tags, fill_value=0).sum()
    total_counts = (pm_counts + cm_counts).sort_values(ascending=False)
    total_all = total_counts.sum()
    if not total_all:
        st.info("No PM/CM records found in the last 12 months.")
        return

    # ===============================================
    # 5️⃣ Charts (show only if at least one tag has data)
    # ===============================================

    # --- CM Chart (only if any CM exists) ---
    if cm_pivot.sum().sum() > 0:      # <── checks if any CM count exists
        fig_cm = go.Figure()
        for tag in total_counts[cm_counts > 0].head(max_tags).index:
            fig_cm.add_trace(go.Bar(x=months, y=cm_pivot[tag], name=tag))

        fig_cm.update_layout(
            title=f"CM Jobs per Month ({comparison_title})",
            barmode="stack",
            xaxis_title="Month",
            yaxis_title="CM Count",
            showlegend=True,
            height=400,
        )
    else:
        fig_cm = None


    # --- PM Chart (only if any PM exists) ---
    if pm_pivot.sum().sum() > 0:      # <── checks if any PM count exists
        fig_pm = go.Figure()
        for tag in total_counts[pm_counts > 0].head(max_tags).index:
            fig_pm.add_trace(go.Bar(x=months, y=pm_pivot[tag], name=tag))

        fig_pm.update_layout(
            title=f"PM Jobs per Month ({comparison_title})",
            barmode="stack",
            xaxis_title="Month",
            yaxis_title="PM Count",
            height=400,
        )
    else:
        fig_pm = None

    if get_group_members is not None:
        chart_names = {trace.name for fig in (fig_pm, fig_cm) if fig is not None for trace in fig.data}
        colors = dict(zip(total_counts.index[total_counts.index.isin(chart_names)], qualitative.Dark24))
        colors[active_tag] = "#18734D"

        for fig, title in ((fig_pm, "Preventive Maintenance"), (fig_cm, "Corrective Maintenance")):
            if fig is None:
                continue
            style_father_chart(fig, title)
            fig.update_xaxes(
                title_text=None,
                tickvals=months,
                ticktext=pd.to_datetime(months).strftime("%b '%y"),
            )
            for trace in fig.data:
                trace.update(
                    marker_color=colors[trace.name],
                    hovertemplate="<b>%{fullData.name}</b><br>%{x}: %{y:,d} jobs<extra></extra>",
                )

    # ===============================================
    # Display charts dynamically
    # ===============================================
    col1, col2 = st.columns(2)

    with col1:
        if fig_pm:
            st.plotly_chart(fig_pm, use_container_width=True)
        else:
            st.markdown("No PM data.")

    with col2:
        if fig_cm:
            st.plotly_chart(fig_cm, use_container_width=True)
        else:
            st.markdown("No CM data.")

    # ===============================================
    # 6️⃣ Summary statistics (using SAME df)
    # ===============================================
    st.markdown("<hr style='border:none; border-top:2px solid #888;'>",
                unsafe_allow_html=True)

    active_total = total_counts.at[active_tag]
    active_share = active_total / total_all * 100
    family_jobs = "job" if total_all == 1 else "jobs"
    st.markdown(
        f"🔹 **{active_tag}** accounted for **{active_total} of {total_all}** "
        f"{family_jobs} (PM + CM) {comparison_scope} over the last 12 months ({active_share:.1f}%)."
    )

    pm_rates = pm_counts.div(total_counts[total_counts > 0]).mul(100)
    for label, values, unit in (
        ("Most jobs overall", total_counts, "job"),
        ("Most corrective jobs", cm_counts, "job"),
        ("Highest PM rate", pm_rates, "%"),
    ):
        highest = values.max()
        if highest > 0:
            leaders = values.index[values == highest].sort_values()
            names = ", ".join(leaders)
            amount = f"{highest:.1f}%" if unit == "%" else f"{highest} job{'s' if highest != 1 else ''}"
            tie = " each" if len(leaders) > 1 else ""
            st.markdown(f"🔹 **{label}:** {names} ({amount}{tie}).")
