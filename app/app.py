import pandas as pd
import pydeck as pdk
import streamlit as st

from src.build_features.build_features import HORIZON
from src.db import get_engine
from src.ingestion.area import POLYGON

HALF = 0.25

st.set_page_config(page_title="Fishing zones", layout="wide")


@st.cache_data(ttl=300)
def load():
    query = """
        SELECT week, zone_lat, zone_lon, last_known_hours, predicted_hours, rank, method, model_version,
               pelagic_closed_share
        FROM dev.predictions ORDER BY rank
    """
    return pd.read_sql(query, get_engine())


try:
    data = load()
except Exception:
    st.error("Predictions are missing or in an old format. Run training_pipeline in Airflow.")
    st.stop()

week = pd.to_datetime(data["week"].iloc[0])
top = data[data["rank"] <= 10].copy()
top["polygon"] = [
    [[x - HALF, y - HALF], [x + HALF, y - HALF], [x + HALF, y + HALF], [x - HALF, y + HALF]]
    for x, y in zip(top["zone_lon"], top["zone_lat"])
]
top["label"] = top["rank"].astype(str)
share = top["pelagic_closed_share"]
top["closure"] = "unknown"
top.loc[share == 0, "closure"] = "no closure this week"
top.loc[share > 0, "closure"] = "partly closed"
top.loc[share == 1, "closure"] = "closed"
top["hours"] = top["predicted_hours"].round().astype(int)

method = data["method"].iloc[0]
by_model = method == "model"

st.title("Where will fishing concentrate?")
st.caption(
    f"Week from {week:%d %b %Y} to {week + pd.Timedelta(days=6):%d %b %Y}. "
    f"Last known week: {week - pd.Timedelta(weeks=HORIZON):%d %b %Y}. "
    "Zones of 0.5° x 0.5°."
)
if by_model:
    st.caption(f"Forecast made by the XGBoost model, version {data['model_version'].iloc[0]}.")
else:
    st.info(f"Forecast made by a simple baseline ({method}), because no model beats the best baseline.")

left, right = st.columns(2)
with left:
    st.pydeck_chart(
        pdk.Deck(
            map_style=None,
            initial_view_state=pdk.ViewState(latitude=28.5, longitude=-12.2, zoom=4),
            layers=[
                # covered area
                pdk.Layer("PolygonLayer", [{"polygon": POLYGON}], get_polygon="polygon", filled=False, stroked=True,
                          get_line_color=[37, 125, 224], line_width_min_pixels=2),
                pdk.Layer("PolygonLayer", top, get_polygon="polygon", get_fill_color=[214, 84, 46, 150],
                          get_line_color=[120, 40, 20], line_width_min_pixels=1, pickable=True),
                pdk.Layer("TextLayer", top, get_position=["zone_lon", "zone_lat"], get_text="label",
                          get_size=16, get_color=[255, 255, 255]),
            ],
            tooltip={"text": "Zone {rank}\nRanking score (hours): {hours}\nSmall pelagic fishery: {closure}"},
        ),
        height=620,
    )
    st.caption("Blue line: area covered by the forecast.")
with right:
    st.subheader("Top 10")
    st.dataframe(
        top[["rank", "zone_lat", "zone_lon", "closure", "predicted_hours", "last_known_hours"]].rename(columns={
            "rank": "Rank", "zone_lat": "Lat", "zone_lon": "Lon",
            "predicted_hours": "Ranking score (hours)", "last_known_hours": "Last known hours",
            "closure": "Small pelagics",
        }).round({"Ranking score (hours)": 1, "Last known hours": 1}),
        hide_index=True,
    )
    st.caption(
        "The ranking score is only meant to order the zones"
        + (": it underestimates the real fishing hours." if by_model else ".")
    )
    if (share > 0).any():
        st.warning(
            "Some of these zones are under a small pelagic closure (sardine, mackerel, anchovy). "
            "Other fisheries may stay open there."
        )
    st.caption("Closures come from press reports of official decisions. Unknown does not mean open.")
