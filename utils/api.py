import streamlit as st
import pandas as pd
from datetime import datetime, time, timedelta, timezone
import geopy.geocoders
from meteostat import Point, daily, hourly, stations
import requests
import json
import os
from pathlib import Path
import re
import time as pytime
from utils.physics import calculate_wbgt_celsius

WORLD_CUP_CACHE_PATH = Path(__file__).resolve().parent.parent / "data" / "world_cup_2026_cache.json"

WORLD_CUP_GROUNDS = {
    'Atlanta': (33.7554, -84.4006),
    'Boston (Foxborough)': (42.0909, -71.2643),
    'Dallas (Arlington)': (32.7473, -97.0945),
    'Guadalajara (Zapopan)': (20.6817, -103.4626),
    'Houston': (29.6847, -95.4107),
    'Kansas City': (39.0489, -94.4839),
    'Los Angeles (Inglewood)': (33.9534, -118.3387),
    'Mexico City': (19.3029, -99.1505),
    'Miami (Miami Gardens)': (25.9580, -80.2389),
    'Monterrey (Guadalupe)': (25.6644, -100.2443),
    'New York/New Jersey (East Rutherford)': (40.8128, -74.0745),
    'Philadelphia': (39.9012, -75.1675),
    'San Francisco Bay Area (Santa Clara)': (37.4032, -121.9698),
    'Seattle': (47.5952, -122.3316),
    'Toronto': (43.6332, -79.4186),
    'Vancouver': (49.2768, -123.1120)
}

@st.cache_data
def get_location_coordinates(location_name):
    if not location_name or not str(location_name).strip():
        return None, None
    location_name = str(location_name).strip()
    if location_name in WORLD_CUP_GROUNDS:
        return WORLD_CUP_GROUNDS[location_name]
    try:
        pytime.sleep(1.1)
        geolocator = geopy.geocoders.Nominatim(user_agent="wbgt_app_mikke", timeout=10)
        location = geolocator.geocode(location_name)
        if location:
            return location.latitude, location.longitude
    except Exception as e:
        pass
    return None, None

@st.cache_data
def get_world_cup_matches():
    url = "https://raw.githubusercontent.com/openfootball/worldcup.json/master/2026/worldcup.json"
    response = requests.get(url)
    if response.status_code == 200:
        data = response.json()
        return data.get("matches", [])
    return []

@st.cache_data
def process_world_cup_data(matches):
    results = []
    stations_used = {}
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    
    for match in matches:
        date_str = match.get("date")
        time_full_str = match.get("time")
        ground = match.get("ground")
        team1 = match.get("team1")
        team2 = match.get("team2")
        
        if not date_str or not time_full_str or not ground:
            continue
            
        match_re = re.match(r'(\d{2}:\d{2})\s*UTC([+-]\d+)', time_full_str)
        if match_re:
            time_str, offset = match_re.groups()
            dt_local = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
            offset_hours = int(offset)
            dt_utc = dt_local - timedelta(hours=offset_hours)
        else:
            try:
                dt_local = datetime.strptime(f"{date_str} {time_full_str}", "%Y-%m-%d %H:%M")
                dt_utc = dt_local
            except:
                continue
                
        if dt_utc > now:
            continue
            
        lat, lon = get_location_coordinates(ground)
        if lat is None or lon is None:
            continue
            
        point = Point(lat, lon)
        closest_stations = stations.nearby(point)
        if closest_stations.empty:
            continue
            
        station_id = closest_stations.index[0]
        start_fetch = dt_utc.replace(minute=0, second=0, microsecond=0)
        end_fetch = start_fetch + timedelta(hours=1)
        
        data = hourly(station_id, start_fetch, end_fetch).fetch()
        
        if data is not None and not data.empty and 'temp' in data.columns and 'rhum' in data.columns:
            row = data.iloc[0]
            temp = row['temp']
            rhum = row['rhum']
            if pd.isna(temp) or pd.isna(rhum):
                continue
            
            wbgt_c = calculate_wbgt_celsius(temp, rhum)
            
            if ground not in stations_used:
                station_row = closest_stations.iloc[0]
                stations_used[ground] = {
                    "Stadium/City": ground,
                    "Station ID": station_id,
                    "Station Name": station_row.get('name', 'Unknown'),
                    "Station Latitude": station_row.get('latitude', lat),
                    "Station Longitude": station_row.get('longitude', lon)
                }
            
            results.append({
                "Kickoff (UTC)": dt_utc.strftime("%Y-%m-%d %H:%M"),
                "Match": f"{team1} vs {team2}",
                "Stadium/City": ground,
                "Temperature (°C)": temp,
                "Relative Humidity (%)": rhum,
                "WBGT (°C)": round(float(wbgt_c), 2)
            })
            
    df_stations = pd.DataFrame(list(stations_used.values()))
    return pd.DataFrame(results), df_stations

@st.cache_data(ttl=3600)
def process_upcoming_world_cup_data(matches):
    results = []
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    five_days_from_now = now + timedelta(days=5)
    
    for match in matches:
        date_str = match.get("date")
        time_full_str = match.get("time")
        ground = match.get("ground")
        team1 = match.get("team1")
        team2 = match.get("team2")
        
        if not date_str or not time_full_str or not ground:
            continue
            
        match_re = re.match(r'(\d{2}:\d{2})\s*UTC([+-]\d+)', time_full_str)
        if match_re:
            time_str, offset = match_re.groups()
            dt_local = datetime.strptime(f"{date_str} {time_str}", "%Y-%m-%d %H:%M")
            offset_hours = int(offset)
            dt_utc = dt_local - timedelta(hours=offset_hours)
        else:
            try:
                dt_local = datetime.strptime(f"{date_str} {time_full_str}", "%Y-%m-%d %H:%M")
                dt_utc = dt_local
            except:
                continue
                
        if dt_utc <= now or dt_utc > five_days_from_now:
            continue
            
        lat, lon = get_location_coordinates(ground)
        if lat is None or lon is None:
            continue
            
        url = "https://api.open-meteo.com/v1/forecast"
        params = {
            "latitude": lat,
            "longitude": lon,
            "hourly": "temperature_2m,relative_humidity_2m",
            "models": "best_match"
        }
        
        try:
            response = requests.get(url, params=params, timeout=10)
            if response.status_code == 200:
                data = response.json()
                times = data.get("hourly", {}).get("time", [])
                temps = data.get("hourly", {}).get("temperature_2m", [])
                rhums = data.get("hourly", {}).get("relative_humidity_2m", [])
                
                target_time_str = dt_utc.strftime("%Y-%m-%dT%H:00")
                
                if target_time_str in times:
                    idx = times.index(target_time_str)
                    temp = temps[idx]
                    rhum = rhums[idx]
                    
                    if temp is not None and rhum is not None:
                        wbgt_c = calculate_wbgt_celsius(temp, rhum)
                        results.append({
                            "Kickoff (UTC)": dt_utc.strftime("%Y-%m-%d %H:%M"),
                            "Match": f"{team1} vs {team2}",
                            "Stadium/City": ground,
                            "Temperature (°C)": temp,
                            "Relative Humidity (%)": rhum,
                            "WBGT (°C)": round(float(wbgt_c), 2)
                        })
        except Exception as e:
            continue
            
    return pd.DataFrame(results)

def load_world_cup_cache():
    if not WORLD_CUP_CACHE_PATH.exists():
        return None
    try:
        payload = json.loads(WORLD_CUP_CACHE_PATH.read_text(encoding="utf-8"))
        if (
            isinstance(payload, dict)
            and isinstance(payload.get("matches"), list)
            and isinstance(payload.get("stations"), list)
        ):
            return (
                pd.DataFrame(payload["matches"]),
                pd.DataFrame(payload["stations"]),
                payload.get("fetched_at"),
            )
    except (OSError, json.JSONDecodeError):
        return None
    return None

def save_world_cup_cache(df_wc, df_stations):
    WORLD_CUP_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    fetched_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    payload = {
        "fetched_at": fetched_at,
        "matches": json.loads(df_wc.to_json(orient="records")),
        "stations": json.loads(df_stations.to_json(orient="records")),
    }
    tmp_path = WORLD_CUP_CACHE_PATH.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    os.replace(tmp_path, WORLD_CUP_CACHE_PATH)
    return fetched_at

def fetch_and_cache_world_cup_data():
    get_world_cup_matches.clear()
    process_world_cup_data.clear()
    matches = get_world_cup_matches()
    if not matches:
        return None, None, None
    df_wc, df_stations = process_world_cup_data(matches)
    if not df_wc.empty:
        fetched_at = save_world_cup_cache(df_wc, df_stations)
        return df_wc, df_stations, fetched_at
    return df_wc, df_stations, None
