import pandas as pd
import pydeck as pdk
import streamlit as st

from src.db import get_engine

HALF = 0.25

st.set_page_config(page_title="Zones de pêche", layout="wide")


@st.cache_data(ttl=300)
def load():
    query = """
        SELECT week, zone_lat, zone_lon, last_known_hours, predicted_hours, rank, model_version
        FROM dev.predictions ORDER BY rank
    """
    return pd.read_sql(query, get_engine())


try:
    data = load()
except Exception:
    st.error("Prédictions absentes ou dans un ancien format. Lance training_pipeline dans Airflow.")
    st.stop()

week = pd.to_datetime(data["week"].iloc[0])
top = data[data["rank"] <= 10].copy()
top["polygon"] = [
    [[x - HALF, y - HALF], [x + HALF, y - HALF], [x + HALF, y + HALF], [x - HALF, y + HALF]]
    for x, y in zip(top["zone_lon"], top["zone_lat"])
]
top["label"] = top["rank"].astype(str)
top["hours"] = top["predicted_hours"].round().astype(int)

st.title("Où la pêche va-t-elle se concentrer ?")
st.caption(
    f"Semaine du {week:%d/%m/%Y} au {week + pd.Timedelta(days=6):%d/%m/%Y}. "
    f"Zones de 0,5° x 0,5°, modèle version {data['model_version'].iloc[0]}."
)

left, right = st.columns([3, 2])
with left:
    st.pydeck_chart(
        pdk.Deck(
            map_style=None,
            initial_view_state=pdk.ViewState(latitude=32.6, longitude=-11.5, zoom=5),
            layers=[
                pdk.Layer("PolygonLayer", top, get_polygon="polygon", get_fill_color=[214, 84, 46, 150],
                          get_line_color=[120, 40, 20], line_width_min_pixels=1, pickable=True),
                pdk.Layer("TextLayer", top, get_position=["zone_lon", "zone_lat"], get_text="label",
                          get_size=16, get_color=[255, 255, 255]),
            ],
            tooltip={"text": "Zone {rank}\nHeures prévues : {hours}"},
        ),
        height=620,
    )
with right:
    st.subheader("Top 10")
    st.dataframe(
        top[["rank", "zone_lat", "zone_lon", "predicted_hours", "last_known_hours"]].rename(columns={
            "rank": "Rang", "zone_lat": "Latitude", "zone_lon": "Longitude",
            "predicted_hours": "Heures prévues", "last_known_hours": "Dernière connue",
        }).round({"Heures prévues": 1, "Dernière connue": 1}),
        hide_index=True,
    )
