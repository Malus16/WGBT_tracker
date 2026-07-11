import streamlit as st
from utils.setup import setup_page
setup_page("WBGT Calculator")

import pandas as pd
from datetime import datetime, time, timedelta
from meteostat import Point, daily, hourly, stations
import requests
from utils.api import get_location_coordinates, get_world_cup_matches, process_world_cup_data, process_upcoming_world_cup_data
from utils.physics import calculate_wbgt_celsius, calculate_advanced_indices, color_wbgt, color_utci

st.title("WBGT Calculator")

tab1, tab2, tab3, tab4 = st.tabs(["Custom Location", "FIFA World Cup 2026", "Beta Advanced Calculator", "Manual Calculator"])

with tab1:
    st.info("**Disclaimer:** This tool uses the Australian Bureau of Meteorology's simplified empirical estimation for WBGT based only on 2m temperature and relative humidity. It is an empirical screening estimate (no radiation/wind term), intended for moderate-to-warm outdoor conditions; it is not a substitute for a physically-based calculation where definitive accuracy matters.")
    st.write("Calculate the Wet Bulb Globe Temperature (WBGT) using weather data from Meteostat.")

    location_input = st.text_input("Enter Location (e.g., London, UK):", "London, UK")

    col1, col2 = st.columns(2)
    with col1:
        start_date = st.date_input("Start Date", datetime.today().date())
    with col2:
        end_date = st.date_input("End Date", datetime.today().date())

    frequency = st.selectbox("Frequency", ["Daily", "Hourly"])

    if st.button("Calculate WBGT"):
        with st.spinner("Fetching data..."):
            lat, lon = get_location_coordinates(location_input)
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

                    if df.empty:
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
                                st.dataframe(styled_df, use_container_width=True, hide_index=True, height=600)

                                st.line_chart(df['WBGT (°C)'])

                                attribution = getattr(data, 'attribution', "Meteostat and its data providers")
                                st.caption(f"Source: {attribution}")

with tab2:
    st.info("**Disclaimer:** This tool uses the Australian Bureau of Meteorology's simplified empirical estimation for WBGT based only on 2m temperature and relative humidity. It is an empirical screening estimate (no radiation/wind term), intended for moderate-to-warm outdoor conditions; it is not a substitute for a physically-based calculation where definitive accuracy matters.")
    st.write("Analyze the Wet Bulb Globe Temperature (WBGT) for the 2026 FIFA World Cup matches.")

    if st.button("Fetch Newest Data"):
        get_world_cup_matches.clear()
        process_world_cup_data.clear()

        with st.spinner("Fetching matches and calculating WBGT (this may take a minute or two)..."):
            matches = get_world_cup_matches()
            if not matches:
                st.error("Could not fetch the match schedule. Is the tournament URL correct?")
            else:
                df_wc, df_stations = process_world_cup_data(matches)
                df_forecast = process_upcoming_world_cup_data(matches)
                st.session_state['wc_data'] = df_wc
                st.session_state['wc_stations'] = df_stations
                st.session_state['wc_forecast'] = df_forecast

    if 'wc_data' in st.session_state and 'wc_stations' in st.session_state:
        df_wc = st.session_state['wc_data']
        df_stations = st.session_state['wc_stations']
        df_forecast = st.session_state.get('wc_forecast', pd.DataFrame())

        wc_tab1, wc_tab2 = st.tabs(["Played Matches", "Upcoming Matches"])

        with wc_tab1:
            if df_wc.empty:
                st.info("No matches have been played yet or no data could be fetched.")
            else:
                df_wc = df_wc.sort_values("Kickoff (UTC)", ascending=True).reset_index(drop=True)
                styled_wc = df_wc.style.format({
                    "Temperature (°C)": "{:.1f}",
                    "Relative Humidity (%)": "{:.0f}",
                    "WBGT (°C)": "{:.1f}"
                }).map(color_wbgt, subset=['WBGT (°C)'])
                st.dataframe(styled_wc, use_container_width=True, hide_index=True, height=800)
                st.caption("Source: Meteostat and its data providers. Match schedule from openfootball.")

            st.subheader("Weather Stations Used")
            st.write("For played matches, weather data is fetched from the nearest active weather station to the stadium at the time of the kickoff.")
            st.dataframe(df_stations, use_container_width=True, hide_index=True, height=600)

        with wc_tab2:
            if df_forecast.empty:
                st.info("No matches scheduled in the next 5 days, or forecast data unavailable.")
            else:
                df_forecast = df_forecast.sort_values("Kickoff (UTC)", ascending=True).reset_index(drop=True)
                styled_forecast = df_forecast.style.format({
                    "Temperature (°C)": "{:.1f}",
                    "Relative Humidity (%)": "{:.0f}",
                    "WBGT (°C)": "{:.1f}"
                }).map(color_wbgt, subset=['WBGT (°C)'])
                st.dataframe(styled_forecast, use_container_width=True, hide_index=True, height=800)
                st.caption("Source: Weather forecast data by [Open-Meteo.com](https://open-meteo.com/) (CC-BY 4.0). Match schedule from openfootball.")

with tab3:
    st.write("Test the physically-based Liljegren WBGT calculation using Open-Meteo solar radiation and wind data. Compare it directly with the Simple BOM approximation.")
    st.info("**Note on Data Source:** This calculator uses Open-Meteo's gridded weather models (Analysis and Forecasts). Because it requires advanced variables like Solar Radiation—which many physical weather stations lack—it simulates the average climate over a grid cell (e.g., 2km x 2km). As a result, the data guarantees 100% availability for the physical WBGT/UTCI calculations, but may differ slightly from exact point-observations at local weather stations.")

    beta_loc_input = st.text_input("Enter Location:", "London, UK", key="beta_loc")

    bc1, bc2 = st.columns(2)
    with bc1:
        beta_start = st.date_input("Start Date", datetime.today().date() - timedelta(days=7), key="beta_start")
    with bc2:
        beta_end = st.date_input("End Date", datetime.today().date(), key="beta_end")

    if st.button("Calculate Advanced WBGT", key="beta_btn"):
        with st.spinner("Fetching solar and meteorological data from Open-Meteo..."):
            lat, lon = get_location_coordinates(beta_loc_input)
            if lat is None or lon is None:
                st.error("Could not find coordinates for the given location.")
            else:
                st.success(f"Location found: Latitude {lat}, Longitude {lon}")

                url = "https://api.open-meteo.com/v1/forecast"
                params = {
                    "latitude": lat,
                    "longitude": lon,
                    "start_date": beta_start.strftime("%Y-%m-%d"),
                    "end_date": beta_end.strftime("%Y-%m-%d"),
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
                        
                        df_beta = pd.DataFrame({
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

                        df_beta = df_beta.dropna()

                        if df_beta.empty:
                            st.warning("No complete data returned for the selected dates.")
                        else:
                            df_beta["WBGT Simple (°C)"] = calculate_wbgt_celsius(
                                df_beta["Temperature (°C)"],
                                df_beta["Relative Humidity (%)"]
                            )

                            wbgt_lil, utci_calc = calculate_advanced_indices(
                                df_beta["Temperature (°C)"],
                                df_beta["Relative Humidity (%)"],
                                df_beta["Pressure (hPa)"],
                                df_beta["Wind Speed (m/s)"],
                                df_beta["Shortwave Rad (W/m²)"],
                                df_beta["Direct Rad (W/m²)"],
                                df_beta["DNI (W/m²)"]
                            )
                            df_beta["WBGT Liljegren (°C)"] = wbgt_lil
                            df_beta["UTCI (°C)"] = utci_calc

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

                            display_df = df_beta[["Time (Local)", "Time (UTC)", "Temperature (°C)", "Relative Humidity (%)", "Shortwave Rad (W/m²)", "WBGT Simple (°C)", "WBGT Liljegren (°C)", "UTCI (°C)"]].copy()

                            now_local = datetime.utcnow() + timedelta(seconds=utc_offset_secs)
                            
                            styled_beta = display_df.style.format({
                                "Time (Local)": lambda t: t.strftime('%b %d, %H:%M') + ('*' if t > now_local else ''),
                                "Time (UTC)": lambda t: t.strftime('%b %d, %H:%M'),
                                "Temperature (°C)": "{:.1f}",
                                "Relative Humidity (%)": "{:.0f}",
                                "Shortwave Rad (W/m²)": "{:.0f}",
                                "WBGT Simple (°C)": "{:.1f}",
                                "WBGT Liljegren (°C)": "{:.1f}",
                                "UTCI (°C)": "{:.1f}"
                            }).map(color_wbgt, subset=['WBGT Simple (°C)', 'WBGT Liljegren (°C)']).map(color_utci, subset=['UTCI (°C)'])

                            st.dataframe(styled_beta, use_container_width=True, hide_index=True, height=600)

                            plot_df = df_beta.set_index("Time (Local)")[["WBGT Simple (°C)", "WBGT Liljegren (°C)", "UTCI (°C)"]].round(1)
                            plot_df.index = plot_df.index.strftime('%b %d, %H:%M')
                            st.line_chart(plot_df)

                            st.caption("Source: Data powered by Open-Meteo. WBGT and UTCI calculations via Thermofeel. (* Indicates forecast model data)")
                    else:
                        st.error(f"Failed to fetch data from Open-Meteo. Status code: {response.status_code}")
                except Exception as e:
                    st.error(f"An error occurred: {e}")

with tab4:
    st.write("Manually calculate the Simple WBGT by entering a specific Temperature and Relative Humidity.")
    
    col_t, col_rh = st.columns(2)
    with col_t:
        manual_temp = st.number_input("Temperature (°C)", value=30.0, step=0.1, format="%.1f")
    with col_rh:
        manual_rh = st.number_input("Relative Humidity (%)", value=50, min_value=0, max_value=100, step=1, format="%d")
        
    if st.button("Calculate Manual WBGT"):
        manual_wbgt = calculate_wbgt_celsius(manual_temp, manual_rh)
        # Handle case where numpy array is returned (if thermofeel wraps the float)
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
