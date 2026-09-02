"""Create and remove PM routes.

Routes are stored in the database as one row per object tag.  Creating a
route therefore inserts one row for every selected tag; removing a route
deletes all rows belonging to its route code.
"""

import sqlite3
import time
from pathlib import Path
from urllib.parse import urlencode, quote

import pandas as pd
import streamlit as st

from utils.auth import get_user_info
from utils.left_navigation_bar_lock import lock_navigation_bar
from utils.top_bar import display_top_bar


st.set_page_config(page_title="Route Management", layout="wide")
lock_navigation_bar()


def qp_first(key: str, default: str = "") -> str:
    value = st.query_params.get(key, default)
    if isinstance(value, list):
        return value[0] if value else default
    return value or default


def db_path() -> Path:
    return Path(__file__).resolve().parents[1] / "data" / "daily_jobs.db"


def read_query(sql: str, params=()) -> pd.DataFrame:
    for attempt in range(3):
        try:
            with sqlite3.connect(db_path(), timeout=5) as conn:
                conn.execute("PRAGMA busy_timeout = 5000")
                return pd.read_sql_query(sql, conn, params=params)
        except sqlite3.OperationalError as exc:
            if "locked" not in str(exc).lower() or attempt == 2:
                raise
            time.sleep(0.5)
    return pd.DataFrame()


def create_route(route_code: str, route_desc: str, standard_job: str, tags: list[str]) -> None:
    """Insert all tag rows for a new route in one transaction."""
    with sqlite3.connect(db_path(), timeout=5) as conn:
        conn.execute("PRAGMA busy_timeout = 5000")
        conn.executemany(
            """
            INSERT INTO routes
                (PMRoute_Code, PMRoute_Desc, Object_Tag, StandardJob_Desc)
            VALUES (?, ?, ?, ?)
            """,
            [(route_code, route_desc, tag, standard_job) for tag in tags],
        )
        conn.commit()


def remove_route(route_code: str) -> int:
    with sqlite3.connect(db_path(), timeout=5) as conn:
        conn.execute("PRAGMA busy_timeout = 5000")
        cursor = conn.execute("DELETE FROM routes WHERE PMRoute_Code = ?", (route_code,))
        conn.commit()
        return cursor.rowcount


def main() -> None:
    username = qp_first("username", "Unknown")
    name = qp_first("name")
    department = qp_first("department")
    display_top_bar(name, department)

    user = get_user_info(username) if username and username != "Unknown" else None
    if not user:
        st.warning("⚠️ You should log in first.")
        return
    if not bool(user.get("is_admin", 0)):
        st.error("⛔ Only administrators can create or remove routes.")
        return

    st.title("🛠️ Route Management")
    st.caption(
        "Each route is saved once per object tag. Select all tags that belong to "
        "the route when creating it."
    )

    try:
        tag_df = read_query("SELECT Object_Tag FROM objects ORDER BY Object_Tag")
        available_tags = tag_df["Object_Tag"].dropna().astype(str).tolist()
        route_df = read_query(
            """
            SELECT PMRoute_Code, MIN(PMRoute_Desc) AS PMRoute_Desc,
                   MIN(StandardJob_Desc) AS StandardJob_Desc,
                   COUNT(*) AS Tag_Count
            FROM routes
            GROUP BY PMRoute_Code
            ORDER BY PMRoute_Code
            """
        )
    except Exception as exc:
        st.error(f"❌ Could not load route data: {exc}")
        return

    with st.expander("➕ Create a new route", expanded=True):
        with st.form("create_route_form", clear_on_submit=True):
            route_code = st.text_input("Route code", placeholder="e.g. CBM-VIB-2W-U108")
            route_desc = st.text_input("Route description")
            standard_job = st.text_input("Standard job description")
            selected_tags = st.multiselect(
                "Object tags",
                available_tags,
                help="At least one tag is required because routes are stored per tag.",
            )
            submitted = st.form_submit_button("Create route")

        if submitted:
            route_code = route_code.strip()
            route_desc = route_desc.strip()
            standard_job = standard_job.strip()
            if not route_code or not route_desc or not standard_job:
                st.warning("Please enter the route code, route description, and standard job description.")
            elif not selected_tags:
                st.warning("Select at least one object tag.")
            elif route_code in set(route_df["PMRoute_Code"].astype(str)):
                st.error(f"Route **{route_code}** already exists.")
            else:
                try:
                    create_route(route_code, route_desc, standard_job, selected_tags)
                    st.success(f"✅ Route **{route_code}** created with {len(selected_tags)} tag(s).")
                    st.rerun()
                except sqlite3.Error as exc:
                    st.error(f"❌ Could not create route: {exc}")

    st.markdown("---")
    st.subheader("🗑️ Remove an existing route")
    if route_df.empty:
        st.info("No routes are available.")
        return

    route_options = route_df["PMRoute_Code"].astype(str).tolist()
    route_to_remove = st.selectbox("Route", route_options)
    selected_row = route_df[route_df["PMRoute_Code"].astype(str) == route_to_remove].iloc[0]
    st.info(
        f"**{selected_row['PMRoute_Desc']}** · "
        f"{selected_row['Tag_Count']} tag(s) · "
        f"{selected_row['StandardJob_Desc']}"
    )
    confirm = st.checkbox(
        "I understand that this removes every tag row for the selected route.",
        key="confirm_remove_route",
    )
    if st.button("Remove route", type="secondary"):
        if not confirm:
            st.warning("Confirm the deletion before removing the route.")
        else:
            try:
                deleted = remove_route(route_to_remove)
                st.success(f"🗑️ Route **{route_to_remove}** removed ({deleted} tag row(s)).")
                st.rerun()
            except sqlite3.Error as exc:
                st.error(f"❌ Could not remove route: {exc}")


if __name__ == "__main__":
    main()
