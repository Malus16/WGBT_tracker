import streamlit as st
from utils.setup import setup_page
setup_page("Thermal Comfort Explorer")

import pandas as pd
import numpy as np
from datetime import datetime
import requests
from global_land_mask import globe
import reverse_geocoder as rg
import plotly.express as px
from utils.physics import calculate_advanced_indices

st.title("Thermal Comfort Explorer")
st.write("Explore UTCI comfort levels across Denmark.")

col1, col2 = st.columns(2)
with col1:
    start_date = st.date_input("Select Start Date", datetime(2026, 6, 1).date())
with col2:
    end_date = st.date_input("Select End Date", datetime(2026, 6, 30).date())
    
hour_range = st.slider("Select Analysis Hours (0-23 UTC)", 0, 23, (5, 20))
utci_range = st.slider("Target UTCI Comfort Range (°C)", -40, 50, (9, 26), step=1)
    
if st.button("Generate Heatmap"):
    with st.spinner("Generating Grid and filtering ocean points..."):
        lats = np.arange(54.5, 57.8, 0.1)
        lons = np.arange(8.0, 15.3, 0.1)
        
        initial_land_points = []
        for lat in lats:
            for lon in lons:
                if globe.is_land(lat, lon):
                    initial_land_points.append((lat, lon))
                    
        # Filter strictly by Denmark borders using reverse_geocoder
        rg_results = rg.search(initial_land_points)
        land_points = []
        for i, res in enumerate(rg_results):
            if res['cc'] == 'DK':
                land_points.append(initial_land_points[i])
    
    st.info(f"Generated {len(land_points)} valid land coordinates.")
    
    with st.spinner("Fetching data from Open-Meteo in batches..."):
        all_results = []
        chunk_size = 50
        chunks = [land_points[i:i + chunk_size] for i in range(0, len(land_points), chunk_size)]
        
        progress_bar = st.progress(0)
        failed_points = 0
        
        for i, chunk in enumerate(chunks):
            lats_str = ",".join([str(round(p[0], 2)) for p in chunk])
            lons_str = ",".join([str(round(p[1], 2)) for p in chunk])
            
            url = "https://archive-api.open-meteo.com/v1/archive"
            params = {
                "latitude": lats_str,
                "longitude": lons_str,
                "start_date": start_date.strftime("%Y-%m-%d"),
                "end_date": end_date.strftime("%Y-%m-%d"),
                "hourly": "temperature_2m,relative_humidity_2m,surface_pressure,windspeed_10m,shortwave_radiation,direct_radiation,direct_normal_irradiance",
                "timezone": "UTC"
            }
            
            max_retries = 5
            success = False
            for attempt in range(max_retries):
                try:
                    resp = requests.get(url, params=params, timeout=20)
                    if resp.status_code == 200:
                        data = resp.json()
                        if isinstance(data, list):
                            for loc_data in data:
                                all_results.append(loc_data)
                        else:
                            all_results.append(data)
                        success = True
                        break # Success, break out of retry loop
                    elif resp.status_code == 429: # Rate limit
                        import time
                        time.sleep((2 ** attempt) + 1) # Longer backoff
                    else:
                        break # Unrecoverable error (like 400 Bad Request), stop retrying
                except Exception as e:
                    import time
                    time.sleep(2) # Network error, wait and retry
            
            if not success:
                failed_points += len(chunk)
            
            progress_bar.progress((i + 1) / len(chunks))
            
        if failed_points > 0:
            st.error(f"Failed to fetch data for {failed_points} grid points after {max_retries} attempts due to API limits. These areas will be missing from the map.")

            
    with st.spinner("Calculating UTCI Comfort Scores..."):
        map_data = []
        
        for i, loc in enumerate(all_results):
            lat = land_points[i][0]
            lon = land_points[i][1]
            hourly = loc.get("hourly", {})
            
            times = hourly.get("time", [])
            if not times or len(times) == 0:
                continue
            
            try:
                # Convert to numpy arrays for vectorized calculation
                temp_c = np.array(hourly.get("temperature_2m"), dtype=float)
                rh = np.array(hourly.get("relative_humidity_2m"), dtype=float)
                pres_hpa = np.array(hourly.get("surface_pressure"), dtype=float)
                wind_kmh = np.array(hourly.get("windspeed_10m"), dtype=float)
                sw_rad = np.array(hourly.get("shortwave_radiation"), dtype=float)
                dir_rad = np.array(hourly.get("direct_radiation"), dtype=float)
                dni = np.array(hourly.get("direct_normal_irradiance"), dtype=float)
                
                if np.isnan(temp_c).any() or np.isnan(rh).any() or np.isnan(pres_hpa).any() or np.isnan(wind_kmh).any() or np.isnan(sw_rad).any() or np.isnan(dir_rad).any() or np.isnan(dni).any():
                    st.warning("Missing values detected in the data. Imputing with 0 or mean.")
                temp_c = np.nan_to_num(temp_c, nan=15.0)
                rh = np.nan_to_num(rh, nan=50.0)
                pres_hpa = np.nan_to_num(pres_hpa, nan=1013.25)
                wind_kmh = np.nan_to_num(wind_kmh, nan=0.0)
                sw_rad = np.nan_to_num(sw_rad, nan=0.0)
                dir_rad = np.nan_to_num(dir_rad, nan=0.0)
                dni = np.nan_to_num(dni, nan=0.0)
                
                wind_ms = wind_kmh / 3.6
                
                # Vectorized calculation
                _, utci = calculate_advanced_indices(temp_c, rh, pres_hpa, wind_ms, sw_rad, dir_rad, dni)
                
                # Filter by selected hours
                hours = np.array([int(t.split('T')[1].split(':')[0]) for t in times])
                valid_mask = (hours >= hour_range[0]) & (hours <= hour_range[1])
                valid_utci = utci[valid_mask]
                
                if len(valid_utci) > 0:
                    comfortable_hours = np.sum((valid_utci >= utci_range[0]) & (valid_utci <= utci_range[1]))
                    score = (comfortable_hours / len(valid_utci)) * 100
                else:
                    score = 0

                map_data.append({"lat": lat, "lon": lon, "score": score})
                
            except Exception as e:
                pass
                
        if map_data:
            st.success("Analysis complete!")
            st.session_state['comfort_map_df'] = pd.DataFrame(map_data)
            
if 'comfort_map_df' in st.session_state:
    map_df = st.session_state['comfort_map_df']
    
    st.markdown("---")
    st.subheader("Comfort Map")
    
    # UI Control for the map
    absolute_scale = st.checkbox("Use absolute 0-100% color scale", value=False)
    
    best = map_df.loc[map_df['score'].idxmax()]
    st.metric("Most Comfortable Location", f"Lat: {best['lat']:.2f}, Lon: {best['lon']:.2f}", f"{best['score']:.1f}% of hours in comfort zone")
    
    # Generate GeoJSON for 0.1 degree grid cells
    features = []
    cell_size = 0.1
    half = cell_size / 2.0
    for idx, row in map_df.iterrows():
        lat = row['lat']
        lon = row['lon']
        polygon = [[lon - half, lat - half], [lon + half, lat - half], 
                   [lon + half, lat + half], [lon - half, lat + half], [lon - half, lat - half]]
        features.append({
            "type": "Feature",
            "geometry": {"type": "Polygon", "coordinates": [polygon]},
            "id": str(idx)
        })
    geojson_grid = {"type": "FeatureCollection", "features": features}
    map_df['id'] = map_df.index.astype(str)
    
    fig = px.choropleth_mapbox(
        map_df, geojson=geojson_grid, locations='id', color='score',
        center=dict(lat=56.2, lon=11.5), zoom=6.5,
        mapbox_style="carto-positron",
        color_continuous_scale="Turbo",
        range_color=[0, 100] if absolute_scale else None,
        opacity=0.7,
        hover_data={'id': False, 'lat': ':.2f', 'lon': ':.2f', 'score': ':.1f'},
        title="Comfort Score (% of hours in No Thermal Stress)"
    )
    fig.update_layout(margin={"r":0,"t":40,"l":0,"b":0}, height=800)
    
    st.plotly_chart(fig, use_container_width=True, config={'scrollZoom': True})
    
    top_10 = map_df.sort_values(by="score", ascending=False).head(10).drop(columns=['id'])
    st.dataframe(top_10.style.format({"score": "{:.1f}", "lat": "{:.2f}", "lon": "{:.2f}"}))
