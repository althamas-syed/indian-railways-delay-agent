import os
import pandas as pd
import plotly.express as px
import streamlit as st
from google import genai
from google.genai import types

from db_tools import (
    search_train_by_name,
    get_train_summary,
    get_station_bottlenecks,
    get_day_of_week_delays,
    compare_trains_on_route,
    get_zone_performance,
    get_live_train_status,
    check_seat_availability,
)

st.set_page_config(page_title="Indian Railways Delay AI Agent", page_icon="🚆", layout="wide")
st.title("🚆 Indian Railways Delay Analytics Agent")
st.caption("Powered by SQL Server (`IndianRailwaysDB`) + irctc.dev Live API + Gemini Function Calling")

# --- SIDEBAR ---
with st.sidebar:
    st.header("🔑 API Keys")
    gemini_key = st.text_input("Gemini API Key", type="password", value=os.getenv("GEMINI_API_KEY", ""))
    irctc_key = st.text_input("irctc.dev API Key (Live Status & Seats)", type="password", value=os.getenv("IRCTC_API_KEY", ""))
    if irctc_key:
        os.environ["IRCTC_API_KEY"] = irctc_key

    st.divider()
    st.subheader("🚆 Quick Train Selector")
    selected_train = st.number_input("5-digit Train No.", min_value=1000, max_value=99999, value=12740, step=1)

# --- 3-TAB LAYOUT ---
tab1, tab2, tab3 = st.tabs(["📊 Train, Live Status & Seats", "🗺️ Route & Zone Analytics", "💬 AI Analytics Agent"])

# === TAB 1: TRAIN DASHBOARD + LIVE STATUS + SEAT AVAILABILITY ===
with tab1:
    summary = get_train_summary(selected_train)
    if "error" not in summary:
        st.subheader(f"Train {summary['train_number']} — {summary['train_name']} ({summary['origin_station']} → {summary['dest_station']})")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Reliability Badge", summary["reliability_badge"])
        c2.metric("Late Trips (>15m)", f"{summary['late_trips']} / {summary['total_trips']} ({summary['late_trip_pct']}%)")
        c3.metric("Avg Dest Delay", f"{summary['avg_dest_delay_mins']} min")
        c4.metric("Max Recorded Delay", f"{summary['max_delay_mins']} min")

        # Live Status Button
        if st.button("📡 Fetch Live Running Status"):
            with st.spinner("Fetching live status from irctc.dev..."):
                live = get_live_train_status(selected_train)
            if "current_station" in live and live["current_station"]:
                st.success(f"**Live:** {live['position']} | **Current Delay:** {live.get('delay_str') or str(live.get('delay_minutes')) + ' min'} (Updated: {live['last_update']})")
            else:
                st.warning(live.get("message", "Live status unavailable."))

        # Live Seat Availability Checker
        with st.expander("💺 Check Live Seat Availability (14-Day Calendar)"):
            col1, col2, col3, col4, col5 = st.columns(5)
            sa_from = col1.text_input("From", value=summary["origin_station"], key="sa_from")
            sa_to = col2.text_input("To", value=summary["dest_station"], key="sa_to")
            sa_date = col3.date_input("Date", key="sa_date")
            sa_class = col4.selectbox("Class", ["3A", "2A", "1A", "SL", "3E", "CC", "2S"], key="sa_class")
            sa_quota = col5.selectbox("Quota", ["GN", "TQ", "PT", "LD"], key="sa_quota")

            if st.button("Check Seats"):
                with st.spinner("Checking seat availability..."):
                    res = check_seat_availability(
                        selected_train, sa_from, sa_to, sa_date.strftime("%d-%m-%Y"), sa_class, sa_quota
                    )
                if res.get("status") == "success" and res.get("availability"):
                    st.dataframe(pd.DataFrame(res["availability"]), use_container_width=True)
                else:
                    st.warning(res.get("message", "Availability check failed."))

        # Bottleneck Bar Chart
        bottlenecks = get_station_bottlenecks(selected_train, top_n=8)
        if bottlenecks:
            df_b = pd.DataFrame(bottlenecks)
            fig = px.bar(
                df_b,
                x="station_code",
                y="avg_arr_delay_mins",
                color="railway_zone",
                hover_data=["station_name", "late_arrival_pct"],
                title=f"Top Bottleneck Stations — Train {selected_train}",
                labels={"station_code": "Station", "avg_arr_delay_mins": "Avg Delay (mins)"},
            )
            st.plotly_chart(fig, use_container_width=True)
    else:
        st.info(summary["error"])

# === TAB 2: ROUTE COMPARISON & ZONE BENCHMARKING ===
with tab2:
    st.subheader("🔍 Compare Trains on Any Route")
    col_a, col_b = st.columns(2)
    origin = col_a.text_input("Origin Station Code", value="SC")
    dest = col_b.text_input("Destination Station Code", value="VSKP")

    if st.button("Compare Trains"):
        route_data = compare_trains_on_route(origin, dest)
        st.dataframe(pd.DataFrame(route_data), use_container_width=True)

    st.divider()
    st.subheader("🇮🇳 Delay Performance by Railway Zone")
    zone_df = pd.DataFrame(get_zone_performance())
    fig_z = px.bar(
        zone_df,
        x="railway_zone",
        y="avg_zone_delay_mins",
        color="avg_late_pct",
        hover_data=["total_stations", "avg_late_pct"],
        title="Average Arrival Delay by Railway Zone (Sep 2024)",
        labels={"railway_zone": "Railway Zone", "avg_zone_delay_mins": "Avg Delay (mins)", "avg_late_pct": "Late %"},
    )
    st.plotly_chart(fig_z, use_container_width=True)

# === TAB 3: AI CHATBOT ===
with tab3:
    st.subheader("💬 Ask the Delay Analytics Agent")
    if "messages" not in st.session_state:
        st.session_state.messages = [
            {"role": "assistant", "content": "Ask me about live train status, seat availability, historical reliability, best trains between two stations, or worst railway zones."}
        ]

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    if prompt := st.chat_input("Ask about a train, route, seat availability, or railway zone..."):
        if not gemini_key:
            st.warning("Please enter your Gemini API Key in the left sidebar.")
            st.stop()

        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        client = genai.Client(api_key=gemini_key)
        system_instruction = (
            "You are an Indian Railways Data Analyst AI Agent. "
            "Always use your SQL database and live API tools to answer with exact numbers—never guess. "
            "When asked about a specific train, combine live status or seat availability (if requested/available) "
            "with a compact **Summary Badge** (Reliability, Late Trip %, Avg Delay, and Top Bottleneck Station). "
            "If the user gives a train name instead of a number, call search_train_by_name first."
        )

        with st.chat_message("assistant"):
            with st.spinner("Analyzing data..."):
                response = client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_instruction,
                        temperature=0.2,
                        tools=[
                            search_train_by_name,
                            get_train_summary,
                            get_station_bottlenecks,
                            get_day_of_week_delays,
                            compare_trains_on_route,
                            get_zone_performance,
                            get_live_train_status,
                            check_seat_availability,
                        ],
                    ),
                )
                answer = response.text
                st.markdown(answer)

        st.session_state.messages.append({"role": "assistant", "content": answer})
