import os
import sqlite3
import requests
import pandas as pd

DB_PATH = "railways_cloud.db"

def _query(sql: str, params: tuple = ()) -> pd.DataFrame:
    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql_query(sql, conn, params=params)


def search_train_by_name(query: str) -> list[dict]:
    """Search for Indian Railways trains by partial train name or number."""
    sql = """
        SELECT train_number, train_name, origin_station, dest_station
        FROM dim_trains
        WHERE train_name LIKE ? OR CAST(train_number AS TEXT) LIKE ?
        LIMIT 5
    """
    q = f"%{query}%"
    return _query(sql, (q, q)).to_dict(orient="records")


def get_train_summary(train_number: int) -> dict:
    """Get the historical delay summary and reliability badge for a specific train number."""
    df = _query("SELECT * FROM vw_train_summary_badge WHERE train_number = ?", (int(train_number),))
    if df.empty:
        return {"error": f"No data found for train {train_number}."}
    return df.iloc[0].to_dict()


def get_station_bottlenecks(train_number: int, top_n: int = 5) -> list[dict]:
    """Get the top delay-prone bottleneck stations along a train's route."""
    sql = """
        SELECT stop_seq, station_code, station_name, railway_zone,
               avg_arr_delay_mins, late_arrival_pct, bottleneck_rank
        FROM vw_station_bottlenecks
        WHERE train_number = ?
        ORDER BY bottleneck_rank ASC
        LIMIT ?
    """
    return _query(sql, (int(train_number), int(top_n))).to_dict(orient="records")


def get_day_of_week_delays(train_number: int) -> list[dict]:
    """Get average arrival delay broken down by day of the week for a train."""
    sql = """
        SELECT day_of_week, trips_observed, avg_delay_mins
        FROM vw_day_of_week_delays
        WHERE train_number = ?
        ORDER BY avg_delay_mins DESC
    """
    return _query(sql, (int(train_number),)).to_dict(orient="records")


def compare_trains_on_route(origin_code: str, dest_code: str) -> list[dict]:
    """Compare all trains running between two station codes, ranked by reliability."""
    sql = """
        SELECT
            s.train_number, s.train_name, s.reliability_badge,
            s.late_trip_pct, s.avg_dest_delay_mins,
            b1.avg_arr_delay_mins AS origin_avg_delay,
            b2.avg_arr_delay_mins AS dest_avg_delay
        FROM vw_station_bottlenecks b1
        INNER JOIN vw_station_bottlenecks b2
            ON b1.train_number = b2.train_number AND b1.stop_seq < b2.stop_seq
        INNER JOIN vw_train_summary_badge s
            ON b1.train_number = s.train_number
        WHERE b1.station_code = ? AND b2.station_code = ?
        ORDER BY s.late_trip_pct ASC, s.avg_dest_delay_mins ASC
        LIMIT 10
    """
    df = _query(sql, (origin_code.upper().strip(), dest_code.upper().strip()))
    if df.empty:
        return [{"message": f"No direct trains found from {origin_code} to {dest_code}."}]
    return df.to_dict(orient="records")


def get_zone_performance() -> list[dict]:
    """Get average delay and late-arrival percentage aggregated by Indian Railways Zone."""
    sql = """
        SELECT
            railway_zone,
            COUNT(DISTINCT station_code) AS total_stations,
            ROUND(AVG(avg_arr_delay_mins), 1) AS avg_zone_delay_mins,
            ROUND(AVG(late_arrival_pct), 1) AS avg_late_pct
        FROM vw_station_bottlenecks
        WHERE railway_zone <> 'UNKNOWN'
        GROUP BY railway_zone
        ORDER BY avg_zone_delay_mins DESC
    """
    return _query(sql).to_dict(orient="records")


def get_live_train_status(train_number: int) -> dict:
    """Fetch live running status of an Indian Railways train using api.irctc.dev."""
    api_key = os.getenv("IRCTC_API_KEY", "").strip()
    if not api_key:
        return {"status": "unavailable", "message": "Enter your irctc.dev API key in the sidebar."}
    url = f"https://api.irctc.dev/api/v1/live/{train_number}"
    try:
        resp = requests.get(url, headers={"x-api-key": api_key, "accept": "application/json"}, timeout=10)
        data = resp.json()
        if data.get("success") and "data" in data:
            d = data["data"]
            return {
                "train_no": d.get("trainNumber", train_number),
                "train_name": d.get("trainName"),
                "current_station": d.get("currentLocation"),
                "position": f"{d.get('locationStatus', '')} {d.get('currentLocation', '')}".strip(),
                "delay_minutes": d.get("currentDelayMin"),
                "delay_str": d.get("currentDelayStr"),
                "last_update": d.get("lastUpdated") or d.get("updatedAt"),
            }
        return {"status": "error", "message": data.get("error") or data.get("message") or "Could not fetch live status."}
    except Exception as e:
        return {"status": "error", "message": str(e)}


def check_seat_availability(
    train_number: int, from_station: str, to_station: str,
    travel_date: str, class_type: str = "3A", quota: str = "GN"
) -> dict:
    """Check real-time 14-day seat availability for a train using api.irctc.dev."""
    api_key = os.getenv("IRCTC_API_KEY", "").strip()
    if not api_key:
        return {"status": "unavailable", "message": "Enter your irctc.dev API key in the sidebar."}
    d_str = travel_date.strip()
    if len(d_str) == 10 and d_str[4] == "-":
        p = d_str.split("-")
        d_str = f"{p[2]}-{p[1]}-{p[0]}"
    url = f"https://api.irctc.dev/api/v1/trains/{train_number}/availability"
    params = {
        "from": from_station.upper().strip(), "to": to_station.upper().strip(),
        "date": d_str, "class": class_type.upper().strip(), "quota": quota.upper().strip(),
    }
    try:
        resp = requests.get(url, headers={"x-api-key": api_key, "accept": "application/json"}, params=params, timeout=10)
        data = resp.json()
        if data.get("success"):
            avail = data.get("availability") or (data.get("data", {}).get("availability") if isinstance(data.get("data"), dict) else data.get("data"))
            return {"status": "success", "availability": avail}
        return {"status": "error", "message": data.get("error") or data.get("message") or "Could not fetch seat availability."}
    except Exception as e:
        return {"status": "error", "message": str(e)}
