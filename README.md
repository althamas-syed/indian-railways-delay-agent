# Indian Railways Delay Analytics Agent

A conversational analytics app that answers train questions in plain English. It combines live train status and seat availability from a REST API with a database of historical delay records. Gemini Function Calling picks the right tool for each question, so answers come from API results or SQL queries, not from the model's memory.

**Live app:** https://indian-railways-delay-agent.streamlit.app/
**Author:** Syed Althamas ([GitHub](https://github.com/althamas-syed) | [Portfolio](https://syedalthamas.me))

## What it does

The app has three tabs:

- **Train, Live Status & Seats:** pick a 5-digit train number to see its reliability badge, late trips (over 15 minutes), average and maximum destination delay, a live running status button, and a 14-day seat availability checker.
- **Route & Zone Analytics:** station bottlenecks, day-of-week delay patterns, trains compared on a route, and railway zone performance.
- **AI Analytics Agent:** ask questions such as "How often is train 12740 late?" or "Which stations slow this train down?". Gemini chooses the tool, runs it, and explains the result.

## How the agent works

1. Gemini reads the question and the declared tool schemas.
2. It returns a structured function call with arguments (train number, station codes and so on).
3. Python runs the call: a parameterized SQL lookup on the delay database, or a live REST API request.
4. The result goes back to Gemini, which writes a short answer based only on that data.

| Question type | Tool used |
| --- | --- |
| Live running status | Live status REST API |
| Seat availability | Seat availability REST API |
| Historical delay and route reliability | SQL lookup on the delay database |
| Travel risk (live plus history) | Both, combined in one answer |

The tool functions are in `db_tools.py`: `search_train_by_name`, `get_train_summary`, `get_station_bottlenecks`, `get_day_of_week_delays`, `compare_trains_on_route`, `get_zone_performance`, `get_live_train_status`, `check_seat_availability`.

## Data

- **Historical delays:** `railways_cloud.db`, a SQLite file bundled in this repository. It holds precomputed tables and views: 3,892 trains, station-level bottleneck stats, and day-of-week delay stats. It was prepared from a SQL Server database (`IndianRailwaysDB`) so the app can run on Streamlit Cloud without a database server.
- **Live status and seats:** the `api.irctc.dev` REST API. It needs your own API key. Without a key, the live features show a message asking for one and the historical analytics still work.

## Tech stack

Python, Streamlit, pandas, Plotly, SQLite (SQL Server for data preparation), Google Gemini Function Calling (`google-genai`), `requests`, Streamlit Community Cloud.

## Repository

| File | Purpose |
| --- | --- |
| `app.py` | Streamlit interface, three tabs and the Gemini agent loop |
| `db_tools.py` | SQL and REST tool functions the agent can call |
| `railways_cloud.db` | SQLite database of historical delay data |
| `requirements.txt` | Python dependencies |

## Run locally

```bash
git clone https://github.com/althamas-syed/indian-railways-delay-agent.git
cd indian-railways-delay-agent
pip install -r requirements.txt
export GEMINI_API_KEY="your-gemini-key"
export IRCTC_API_KEY="your-irctc.dev-key"   # needed only for live status and seats
streamlit run app.py
```

You can also paste both keys into the sidebar. On Streamlit Community Cloud, store them in app Secrets. Keys are not stored in the repository.

## Notes and limits

- Live features depend on the external API (availability and rate limits). When it times out or returns nothing, the app shows a fallback message.
- Historical statistics describe the bundled dataset only.
- This is a learning and portfolio project, not an official railways tool.

## Possible next steps

Scheduled refresh of the delay tables, delay-distribution charts under chat answers, and multi-train route comparison that ranks trains by reliability and seat availability.
