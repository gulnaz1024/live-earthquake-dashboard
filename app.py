import pandas as pd
import requests
import streamlit as st
import plotly.express as px

st.set_page_config(
    page_title="Live Earthquake Dashboard",
    page_icon="🌍",
    layout="wide"
)

st.title("🌍 Live Earthquake Dashboard")
st.markdown("Real-time earthquake data from the USGS GeoJSON feed.")

FEED_OPTIONS = {
    "Past hour": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_hour.geojson",
    "Past day": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson",
    "Past 7 days": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_week.geojson",
    "Past 30 days": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_month.geojson",
}

@st.cache_data(ttl=60)
def load_earthquake_data(url: str) -> pd.DataFrame:
    response = requests.get(url, timeout=30)
    response.raise_for_status()
    data = response.json()

    rows = []
    for feature in data.get("features", []):
        props = feature.get("properties", {})
        coords = feature.get("geometry", {}).get("coordinates", [None, None, None])

        rows.append({
            "place": props.get("place"),
            "magnitude": props.get("mag"),
            "time": pd.to_datetime(props.get("time"), unit="ms", errors="coerce"),
            "updated": pd.to_datetime(props.get("updated"), unit="ms", errors="coerce"),
            "detail_url": props.get("url"),
            "felt_reports": props.get("felt"),
            "alert": props.get("alert"),
            "status": props.get("status"),
            "tsunami": props.get("tsunami"),
            "longitude": coords[0],
            "latitude": coords[1],
            "depth_km": coords[2],
        })

    df = pd.DataFrame(rows)

    if not df.empty:
        df["magnitude"] = pd.to_numeric(df["magnitude"], errors="coerce")
        df["depth_km"] = pd.to_numeric(df["depth_km"], errors="coerce")
        df["felt_reports"] = pd.to_numeric(df["felt_reports"], errors="coerce")

    return df


# Sidebar
st.sidebar.header("Filters")

feed_name = st.sidebar.selectbox("Choose time range", list(FEED_OPTIONS.keys()), index=1)
feed_url = FEED_OPTIONS[feed_name]

df = load_earthquake_data(feed_url)

if df.empty:
    st.warning("No data available right now.")
    st.stop()

min_mag = float(df["magnitude"].fillna(0).min())
max_mag = float(df["magnitude"].fillna(0).max())

selected_mag = st.sidebar.slider(
    "Minimum magnitude",
    min_value=float(min(0, min_mag)),
    max_value=float(max(1, max_mag)),
    value=2.5,
    step=0.1
)

depth_limit = st.sidebar.slider(
    "Maximum depth (km)",
    min_value=0,
    max_value=int(max(10, df["depth_km"].fillna(0).max())),
    value=int(max(10, df["depth_km"].fillna(0).max()))
)

filtered_df = df[
    (df["magnitude"].fillna(-999) >= selected_mag) &
    (df["depth_km"].fillna(99999) <= depth_limit)
].copy()

# KPI section
col1, col2, col3, col4 = st.columns(4)

col1.metric("Total earthquakes", len(filtered_df))
col2.metric("Largest magnitude", round(filtered_df["magnitude"].max(), 2) if not filtered_df.empty else "N/A")
col3.metric("Average magnitude", round(filtered_df["magnitude"].mean(), 2) if not filtered_df.empty else "N/A")
col4.metric("Average depth (km)", round(filtered_df["depth_km"].mean(), 2) if not filtered_df.empty else "N/A")

st.divider()

# Map
st.subheader("Earthquake Map")
if not filtered_df.empty:
    map_df = filtered_df.dropna(subset=["latitude", "longitude"])
    fig_map = px.scatter_mapbox(
        map_df,
        lat="latitude",
        lon="longitude",
        size="magnitude",
        color="magnitude",
        hover_name="place",
        hover_data={
            "magnitude": True,
            "depth_km": True,
            "latitude": False,
            "longitude": False
        },
        zoom=1,
        height=500
    )
    fig_map.update_layout(mapbox_style="open-street-map", margin={"r":0, "t":0, "l":0, "b":0})
    st.plotly_chart(fig_map, use_container_width=True)
else:
    st.info("No earthquakes match the selected filters.")

# Charts
left, right = st.columns(2)

with left:
    st.subheader("Magnitude Distribution")
    fig_hist = px.histogram(
        filtered_df,
        x="magnitude",
        nbins=20,
        title="Magnitude Histogram"
    )
    st.plotly_chart(fig_hist, use_container_width=True)

with right:
    st.subheader("Depth vs Magnitude")

    scatter_df = filtered_df.copy()
    scatter_df["felt_reports"] = pd.to_numeric(scatter_df["felt_reports"], errors="coerce").fillna(1)
    scatter_df["felt_reports"] = scatter_df["felt_reports"].clip(lower=1)

    fig_scatter = px.scatter(
        scatter_df,
        x="depth_km",
        y="magnitude",
        hover_name="place",
        size="felt_reports",
        title="Depth vs Magnitude"
    )
    st.plotly_chart(fig_scatter, use_container_width=True)

# Time series
st.subheader("Earthquakes Over Time")
if not filtered_df.empty:
    time_df = (
        filtered_df
        .dropna(subset=["time"])
        .set_index("time")
        .resample("6H")
        .size()
        .reset_index(name="count")
    )

    fig_line = px.line(
        time_df,
        x="time",
        y="count",
        title="Number of Earthquakes Over Time"
    )
    st.plotly_chart(fig_line, use_container_width=True)

# Data table
st.subheader("Raw Data")
show_cols = [
    "time", "place", "magnitude", "depth_km",
    "felt_reports", "alert", "status", "tsunami", "detail_url"
]
st.dataframe(
    filtered_df[show_cols].sort_values("time", ascending=False),
    use_container_width=True
)

# Download button
csv_data = filtered_df.to_csv(index=False).encode("utf-8")
st.download_button(
    label="Download filtered data as CSV",
    data=csv_data,
    file_name="earthquakes_filtered.csv",
    mime="text/csv"
)