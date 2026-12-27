import streamlit as st
from utils.setup import setup_page
setup_page("WBGT Calculator")

import pandas as pd
from datetime import datetime, time, timedelta, timezone
from meteostat import Point, daily, hourly, stations
import requests
from utils.api import get_location_coordinates, load_world_cup_cache, fetch_and_cache_world_cup_data
from utils.physics import calculate_wbgt_celsius, calculate_advanced_indices, color_wbgt, color_utci
import pvlib

st.title("WBGT Calculator")

tab1, tab2, tab3, tab4 = st.tabs([
    "Location Calculator",
    "Station Observations",
    "Manual Calculator",
    "FIFA World Cup 2026",
])

with tab1:
    with st.expander("ℹ️ Note on Data Source"):
        st.info("**Note on Data Source:** This calculator uses Open-Meteo's gridded weather models (Analysis and Forecasts). Because it requires advanced variables like Solar Radiation—which many physical weather stations lack—it simulates the average climate over a grid cell (e.g., 2km x 2km). As a result, the data guarantees 100% availability for the physical WBGT/UTCI calculations, but may differ slightly from exact point-observations at local weather stations.")
    st.write("Calculate physically-based Liljegren WBGT and UTCI using Open-Meteo data.")

    loc_input = st.text_input("Enter Location:", value="", placeholder="e.g., Copenhagen, Denmark", key="loc_input")

    lc1, lc2 = st.columns(2)
    with lc1:
        loc_start = st.date_input("Start Date", datetime.today().date(), key="loc_start")
    with lc2:
        loc_end = st.date_input("End Date", datetime.today().date() + timedelta(days=1), key="loc_end")

    if st.button("Calculate WBGT", key="loc_btn"):
        if not loc_input.strip():
            st.warning("Please enter a location.")
        else:
            with st.spinner("Fetching solar and meteorological data from Open-Meteo..."):
                lat, lon = get_location_coordinates(loc_input)
                if lat is None or lon is None:
                    st.error("Could not find coordinates for the given location.")
                else:
                    st.success(f"Location found: Latitude {lat}, Longitude {lon}")

                    url = "https://api.open-meteo.com/v1/forecast"
                    params = {
                        "latitude": lat,
                        "longitude": lon,
                        "start_date": loc_start.strftime("%Y-%m-%d"),
                        "end_date": loc_end.strftime("%Y-%m-%d"),
                        "hourly": "temperature_2m,relative_humidity_2m,surface_pressure,windspeed_10m,shortwave_radiation,direct_radiation,direct_normal_irradiance",
                        "timezone": "auto"
                    }

                    try:
                        response = requests.get(url, params=params, timeout=10)
                        if response.status_code == 200:
                            data = response.json()
                            hourly_data = data.get("hourly", {})

                            times = hourly_data.get("time", [])
                            temps = hourly_data.get("temperature_2m", [])
                            rhums = hourly_data.get("relative_humidity_2m", [])
                            pressures = hourly_data.get("surface_pressure", [])
                            winds = hourly_data.get("windspeed_10m", [])
                            shortwaves = hourly_data.get("shortwave_radiation", [])
                            directs = hourly_data.get("direct_radiation", [])
                            dnis = hourly_data.get("direct_normal_irradiance", [])

                            utc_offset_secs = data.get("utc_offset_seconds", 0)
                            
                            df_loc = pd.DataFrame({
                                "Time (Local)": pd.to_datetime(times),
                                "Time (UTC)": pd.to_datetime(times) - timedelta(seconds=utc_offset_secs),
                                "Temperature (°C)": temps,
                                "Relative Humidity (%)": rhums,
                                "Pressure (hPa)": pressures,
                                "Wind Speed (m/s)": [w * 1000 / 3600 if w is not None else 0 for w in winds],
                                "Shortwave Rad (W/m²)": shortwaves,
                                "Direct Rad (W/m²)": directs,
                                "DNI (W/m²)": dnis
                            })

                            df_loc = df_loc.dropna()

                            if df_loc.empty:
                                st.warning("No complete data returned for the selected dates.")
                            else:
                                df_loc["WBGT Simple (°C)"] = calculate_wbgt_celsius(
                                    df_loc["Temperature (°C)"],
                                    df_loc["Relative Humidity (%)"]
                                )

                                wbgt_lil, utci_calc = calculate_advanced_indices(
                                    df_loc["Temperature (°C)"],
                                    df_loc["Relative Humidity (%)"],
                                    df_loc["Pressure (hPa)"],
                                    df_loc["Wind Speed (m/s)"],
                                    df_loc["Shortwave Rad (W/m²)"],
                                    df_loc["Direct Rad (W/m²)"],
                                    df_loc["DNI (W/m²)"]
                                )
                                df_loc["WBGT Liljegren (°C)"] = wbgt_lil
                                df_loc["UTCI (°C)"] = utci_calc

                                st.subheader("Results")

                                legend_html = """
                                <div style="display: flex; gap: 10px; margin-bottom: 15px; flex-wrap: wrap; font-size: 0.9em;">
                                    <div style="background-color: #ffe83f; color: black; padding: 5px 10px; border-radius: 5px;">
                                        <b>Moderate</b> (WBGT > 25.6°C | UTCI > 26°C)
                                    </div>
                                    <div style="background-color: #ffa421; color: white; padding: 5px 10px; border-radius: 5px;">
                                        <b>Strong</b> (WBGT > 27.8°C | UTCI > 32°C)
                                    </div>
                                    <div style="background-color: #ff4b4b; color: white; padding: 5px 10px; border-radius: 5px;">
                                        <b>Very Strong</b> (WBGT > 29.5°C | UTCI > 38°C)
                                    </div>
                                    <div style="background-color: #8b0000; color: white; padding: 5px 10px; border-radius: 5px;">
                                        <b>Extreme</b> (WBGT > 32°C | UTCI > 46°C)
                                    </div>
                                </div>
                                """
                                st.markdown(legend_html, unsafe_allow_html=True)

                                display_df = df_loc[["Time (Local)", "Time (UTC)", "Temperature (°C)", "Relative Humidity (%)", "Wind Speed (m/s)", "Shortwave Rad (W/m²)", "WBGT Simple (°C)", "WBGT Liljegren (°C)", "UTCI (°C)"]].copy()

                                now_local = datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(seconds=utc_offset_secs)
                                
                                styled_loc = display_df.style.format({
                                    "Time (Local)": lambda t: t.strftime('%b %d, %H:%M') + ('*' if t > now_local else ''),
                                    "Time (UTC)": lambda t: t.strftime('%b %d, %H:%M'),
                                    "Temperature (°C)": "{:.1f}",
                                    "Relative Humidity (%)": "{:.0f}",
                                    "Wind Speed (m/s)": "{:.1f}",
                                    "Shortwave Rad (W/m²)": "{:.0f}",
                                    "WBGT Simple (°C)": "{:.1f}",
                                    "WBGT Liljegren (°C)": "{:.1f}",
                                    "UTCI (°C)": "{:.1f}"
                                }).map(color_wbgt, subset=['WBGT Simple (°C)', 'WBGT Liljegren (°C)']).map(color_utci, subset=['UTCI (°C)'])

                                st.dataframe(styled_loc, width="stretch", hide_index=True, height=600)

                                plot_df = df_loc.set_index("Time (Local)")[["WBGT Simple (°C)", "WBGT Liljegren (°C)", "UTCI (°C)"]].round(1)
                                plot_df.index = plot_df.index.strftime('%b %d, %H:%M')
                                st.line_chart(plot_df)

                                st.caption("Source: Data powered by Open-Meteo. WBGT and UTCI calculations via Thermofeel. (* Indicates forecast model data)")
                        else:
                            st.error(f"Failed to fetch data from Open-Meteo. Status code: {response.status_code}")
                    except Exception as e:
                        st.error(f"An error occurred: {e}")

with tab2:
    with st.expander("ℹ️ Disclaimer"):
        st.info("**Disclaimer:** This tool uses the Australian Bureau of Meteorology's simplified empirical estimation for WBGT based only on 2m temperature and relative humidity. It is an empirical screening estimate (no radiation/wind term), intended for moderate-to-warm outdoor conditions; it is not a substitute for a physically-based calculation where definitive accuracy matters.")
    st.write("Calculate the Wet Bulb Globe Temperature (WBGT) using weather data from Meteostat.")

    station_loc_input = st.text_input("Enter Location:", value="", placeholder="e.g., Copenhagen, Denmark", key="station_loc")

    col1, col2 = st.columns(2)
    with col1:
        start_date = st.date_input("Start Date", datetime.today().date(), key="station_start")
    with col2:
        end_date = st.date_input("End Date", datetime.today().date(), key="station_end")

    frequency = st.selectbox("Frequency", ["Daily", "Hourly"], key="station_freq")

    if st.button("Calculate WBGT", key="station_btn"):
        if not station_loc_input.strip():
            st.warning("Please enter a location.")
        else:
            with st.spinner("Fetching data..."):
                lat, lon = get_location_coordinates(station_loc_input)
                if lat is None or lon is None:
                    st.error("Could not find coordinates for the given location.")
                else:
                    st.success(f"Location found: Latitude {lat}, Longitude {lon}")

                    point = Point(lat, lon)
                    closest_stations = stations.nearby(point)

                    if closest_stations.empty:
                        st.error("No weather station found near this location.")
                    else:
                        station_id = closest_stations.index[0]
                        st.write(f"Using Weather Station: {closest_stations.iloc[0]['name']}")

                        start_dt = datetime.combine(start_date, time.min)
                        end_dt = datetime.combine(end_date, time.max)

                        if frequency == "Daily":
                            data = daily(station_id, start_dt, end_dt)
                        else:
                            data = hourly(station_id, start_dt, end_dt)

                        df = data.fetch()
                        
                        if df is None or df.empty:
                            st.warning("No weather data available for the selected dates.")
                        else:
                            temp_col = 'tavg' if frequency == "Daily" else 'temp'
                            rh_col = 'rhum'

                            if temp_col not in df.columns or rh_col not in df.columns:
                                st.error(f"Required data ({temp_col} or {rh_col}) is missing from the station's records.")
                            else:
                                df = df.dropna(subset=[temp_col, rh_col]).copy()
                                if df.empty:
                                    st.warning("Data is missing temperature or humidity values for the selected dates.")
                                else:
                                    df['WBGT (°C)'] = calculate_wbgt_celsius(df[temp_col], df[rh_col])

                                    st.subheader("Results")
                                    df_display = df[[temp_col, rh_col, 'WBGT (°C)']].rename(columns={temp_col: 'Temperature (°C)', rh_col: 'Relative Humidity (%)'})
                                    styled_df = df_display.style.format({
                                        "Temperature (°C)": "{:.1f}",
                                        "Relative Humidity (%)": "{:.0f}",
                                        "WBGT (°C)": "{:.1f}"
                                    }).map(color_wbgt, subset=['WBGT (°C)'])
                                    st.dataframe(styled_df, width="stretch", hide_index=True, height=600)

                                    st.line_chart(df['WBGT (°C)'])

                                    attribution = getattr(data, 'attribution', "Meteostat and its data providers")
                                    st.caption(f"Source: {attribution}")

with tab3:
    st.write("Manually calculate WBGT by entering specific weather parameters.")
    
    manual_mode = st.radio("Calculator Mode", ["Simple Mode", "Advanced Mode (Liljegren & UTCI)"], horizontal=True)
    
    st.divider()
    
    if manual_mode == "Simple Mode":
        st.info("Uses the simplified empirical estimation based only on temperature and humidity.")
        col_t, col_rh = st.columns(2)
        with col_t:
            manual_temp = st.number_input("Temperature (°C)", value=30.0, step=0.1, format="%.1f", key="simple_temp")
        with col_rh:
            manual_rh = st.number_input("Relative Humidity (%)", value=50, min_value=0, max_value=100, step=1, format="%d", key="simple_rh")
            
        if st.button("Calculate Simple WBGT", key="manual_simple_btn"):
            manual_wbgt = calculate_wbgt_celsius(manual_temp, manual_rh)
            if hasattr(manual_wbgt, 'item'):
                manual_wbgt = manual_wbgt.item()
                
            st.subheader("Result")
            if manual_wbgt > 32:
                st.error(f"### Extreme\n**WBGT: {manual_wbgt:.1f} °C**")
            elif manual_wbgt > 29.5:
                st.error(f"### Very Strong\n**WBGT: {manual_wbgt:.1f} °C**")
            elif manual_wbgt > 27.8:
                st.warning(f"### Strong\n**WBGT: {manual_wbgt:.1f} °C**")
            elif manual_wbgt > 25.6:
                st.warning(f"### Moderate\n**WBGT: {manual_wbgt:.1f} °C**")
            else:
                st.success(f"### Safe\n**WBGT: {manual_wbgt:.1f} °C**")

    else:
        st.info("Uses `pvlib` to estimate theoretical solar radiation based on your location, time, and cloud cover, then calculates the physically-based Liljegren WBGT and UTCI.")
        
        c1, c2, c3 = st.columns(3)
        with c1:
            adv_loc = st.text_input("Location", value="", placeholder="e.g., Miami, FL", key="adv_loc")
        with c2:
            adv_date = st.date_input("Date", datetime.today().date(), key="adv_date")
        with c3:
            adv_time = st.time_input("Time (Local)", time(12, 0), key="adv_time")
            
        st.write("---")
        
        c4, c5, c6 = st.columns(3)
        with c4:
            adv_temp = st.number_input("Temperature (°C)", value=30.0, step=0.5, format="%.1f", key="adv_temp")
            adv_wind = st.number_input(
                "Wind Speed at 10m (m/s)",
                value=2.0,
                step=0.5,
                min_value=0.0,
                format="%.1f",
                help="Standard meteorological wind speed at 10 m height (automatically scaled for WBGT).",
                key="adv_wind",
            )
        with c5:
            adv_rh = st.number_input("Relative Humidity (%)", value=50, min_value=0, max_value=100, step=1, format="%d", key="adv_rh")
            adv_pres = st.number_input("Pressure (hPa)", value=1013, step=1, key="adv_pres")
        with c6:
            adv_clouds = st.slider("Cloud Cover (%)", 0, 100, 0, key="adv_clouds")
            
        if st.button("Calculate Advanced WBGT", key="manual_adv_btn"):
            if not adv_loc.strip():
                st.warning("Please enter a location.")
            else:
                with st.spinner("Estimating solar radiation and calculating indices..."):
                    lat, lon = get_location_coordinates(adv_loc)
                    if lat is None or lon is None:
                        st.error("Could not find coordinates for that location.")
                    else:
                        # Construct timezone-aware datetime assuming local time (using crude approximation or localized if possible, but pvlib can take local tz if known. We'll use UTC for simplicity if we can't infer tz, but since we want solar position, tz matters. Let's assume the user enters local time, we can just use the longitude to approximate timezone offset, or simply feed it to pvlib as UTC if we assume they enter UTC, but they probably enter local time).
                        # A robust way is to just use standard longitude offset (15 degrees per hour)
                        offset_hours = round(lon / 15.0)
                        local_dt = datetime.combine(adv_date, adv_time)
                        utc_dt = local_dt - timedelta(hours=offset_hours)
                        
                        # Create pvlib location
                        loc = pvlib.location.Location(lat, lon)
                        
                        # Get clear sky irradiance (needs tz-aware DatetimeIndex)
                        times = pd.date_range(utc_dt, periods=1, freq='h', tz='UTC')
                        cs = loc.get_clearsky(times)
                        
                        ghi_clear = cs['ghi'].iloc[0]
                        dni_clear = cs['dni'].iloc[0]
                        dhi_clear = cs['dhi'].iloc[0]
                        
                        # Extremely simple cloud attenuation: 1 - 0.75 * (cloud_fraction^3.4) (Kasten & Czeplak, 1980)
                        cloud_frac = adv_clouds / 100.0
                        attenuation = 1.0 - 0.75 * (cloud_frac ** 3.4)
                        
                        ghi = ghi_clear * attenuation
                        dni = dni_clear * attenuation
                        
                        # direct_radiation (horizontal) = ghi - dhi_attenuated (approx)
                        # or more accurately, direct_rad = dni * cos(sza)
                        solar_pos = loc.get_solarposition(times)
                        zenith = solar_pos['zenith'].iloc[0]
                        import numpy as np
                        dir_rad = max(0, dni * np.cos(np.radians(zenith)))
                        
                        st.success(f"**Estimated Solar Radiation**: GHI = {ghi:.1f} W/m², DNI = {dni:.1f} W/m²")
                        
                        cossza_val = max(0.0, float(np.cos(np.radians(zenith))))
                        wbgt_vals, utci_vals = calculate_advanced_indices(
                            temp_c=[adv_temp],
                            rh=[adv_rh],
                            pres_hpa=[adv_pres],
                            wind_ms=[adv_wind],
                            sw_rad=[ghi],
                            dir_rad=[dir_rad],
                            dni=[dni],
                            cossza=[cossza_val],
                        )
                        
                        res_wbgt = wbgt_vals[0]
                        res_utci = utci_vals[0]
                        
                        col_res1, col_res2 = st.columns(2)
                        
                        with col_res1:
                            st.subheader("Liljegren WBGT")
                            if res_wbgt > 32:
                                st.error(f"### Extreme\n**WBGT: {res_wbgt:.1f} °C**")
                            elif res_wbgt > 29.5:
                                st.error(f"### Very Strong\n**WBGT: {res_wbgt:.1f} °C**")
                            elif res_wbgt > 27.8:
                                st.warning(f"### Strong\n**WBGT: {res_wbgt:.1f} °C**")
                            elif res_wbgt > 25.6:
                                st.warning(f"### Moderate\n**WBGT: {res_wbgt:.1f} °C**")
                            else:
                                st.success(f"### Safe\n**WBGT: {res_wbgt:.1f} °C**")
                                
                        with col_res2:
                            st.subheader("UTCI")
                            if res_utci > 46:
                                st.error(f"### Extreme Heat Stress\n**UTCI: {res_utci:.1f} °C**")
                            elif res_utci > 38:
                                st.error(f"### Very Strong Heat Stress\n**UTCI: {res_utci:.1f} °C**")
                            elif res_utci > 32:
                                st.warning(f"### Strong Heat Stress\n**UTCI: {res_utci:.1f} °C**")
                            elif res_utci > 26:
                                st.warning(f"### Moderate Heat Stress\n**UTCI: {res_utci:.1f} °C**")
                            else:
                                st.success(f"### No Thermal Stress\n**UTCI: {res_utci:.1f} °C**")

with tab4:
    with st.expander("ℹ️ Disclaimer"):
        st.info("**Disclaimer:** This tool uses the Australian Bureau of Meteorology's simplified empirical estimation for WBGT based only on 2m temperature and relative humidity. It is an empirical screening estimate (no radiation/wind term), intended for moderate-to-warm outdoor conditions; it is not a substitute for a physically-based calculation where definitive accuracy matters.")
    st.write("Analyze the Wet Bulb Globe Temperature (WBGT) for the 2026 FIFA World Cup matches.")

    if 'wc_data' not in st.session_state or 'wc_stations' not in st.session_state:
        cached = load_world_cup_cache()
        if cached is not None:
            df_wc_cached, df_stations_cached, fetched_at = cached
            st.session_state['wc_data'] = df_wc_cached
            st.session_state['wc_stations'] = df_stations_cached
            st.session_state['wc_fetched_at'] = fetched_at

    has_wc_cache = 'wc_data' in st.session_state and not st.session_state['wc_data'].empty
    fetched_at_label = st.session_state.get('wc_fetched_at')
    if fetched_at_label:
        st.caption(f"Showing cached tournament data (last updated: {fetched_at_label}).")
    elif not has_wc_cache:
        st.info("No cached tournament data found yet. Click the button below to fetch and save it.")

    btn_label = "Refresh Data" if has_wc_cache else "Fetch & Cache Data"
    if st.button(btn_label, key="wc_refresh_btn"):
        with st.spinner("Fetching matches and calculating WBGT (this may take a minute or two)..."):
            df_wc_new, df_stations_new, fetched_at_new = fetch_and_cache_world_cup_data()
            if df_wc_new is None:
                st.error("Could not fetch the match schedule. Is the tournament URL correct?")
            elif df_wc_new.empty and has_wc_cache:
                st.warning("No match weather data could be fetched; keeping previously cached results.")
            else:
                st.session_state['wc_data'] = df_wc_new
                st.session_state['wc_stations'] = df_stations_new
                st.session_state['wc_fetched_at'] = fetched_at_new
                if fetched_at_new:
                    st.success("World Cup data refreshed and saved to cache.")

    if 'wc_data' in st.session_state and 'wc_stations' in st.session_state:
        df_wc = st.session_state['wc_data']
        df_stations = st.session_state['wc_stations']

        if df_wc.empty:
            st.info("No matches have been played yet or no data could be fetched.")
        else:
            df_wc = df_wc.sort_values("Kickoff (UTC)", ascending=True).reset_index(drop=True)
            styled_wc = df_wc.style.format({
                "Temperature (°C)": "{:.1f}",
                "Relative Humidity (%)": "{:.0f}",
                "WBGT (°C)": "{:.1f}"
            }).map(color_wbgt, subset=['WBGT (°C)'])
            st.dataframe(styled_wc, width="stretch", hide_index=True, height=800)
            st.caption("Source: Meteostat and its data providers. Match schedule from openfootball.")

        st.subheader("Weather Stations Used")
        st.write("For played matches, weather data is fetched from the nearest active weather station to the stadium at the time of the kickoff.")
        st.dataframe(df_stations, width="stretch", hide_index=True, height=600)
