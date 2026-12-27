import streamlit as st
from utils.setup import setup_page
setup_page("ARCO-ERA5 Sandbox")

import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import plotly.express as px
import plotly.graph_objects as go
import thermofeel

st.title("ARCO-ERA5 Sandbox")
with st.expander("ℹ️ About this Sandbox"):
    st.write("""
    This sandbox demonstrates live streaming of multi-petabyte climate data directly from the **Copernicus ARCO-ERA5** Zarr store hosted on Google Cloud Storage. 

    Instead of downloading files, we lazily slice chunks of the raw dataset, load them into memory, and calculate WBGT on the fly. 

    *(Restricted to small bounding boxes to prevent memory overloads in the web server).*
    """)

st.markdown("---")

col1, col2 = st.columns(2)
with col1:
    st.subheader("Time Slice")
    start_date = st.date_input("Start Date", datetime(2023, 7, 10).date(), min_value=datetime(1940, 1, 1).date(), max_value=datetime(2024, 1, 1).date())
    days = st.number_input("Duration (Days)", min_value=1, max_value=14, value=7, help="Restricted to 14 days to prevent Streamlit memory crash.")
    end_date = start_date + timedelta(days=days)
    
with col2:
    st.subheader("Bounding Box (Lat/Lon)")
    st.write("Default is Denmark")
    lat_max = st.number_input("Max Latitude (North)", value=57.8, step=0.1)
    lat_min = st.number_input("Min Latitude (South)", value=54.5, step=0.1)
    lon_min = st.number_input("Min Longitude (West)", value=8.0, step=0.1)
    lon_max = st.number_input("Max Longitude (East)", value=15.3, step=0.1)

if st.button("Fetch & Compute from Cloud"):
    try:
        import xarray as xr
        import zarr
        import gcsfs
        import dask
    except ImportError:
        st.error("Missing required dependencies. Run: pip install xarray zarr gcsfs dask")
        st.stop()
        
    with st.spinner("Connecting to Google Cloud ARCO-ERA5 Zarr store..."):
        try:
            # The public Google Cloud bucket for ARCO ERA5
            # We use anonymous access
            # fs = gcsfs.GCSFileSystem(token='anon')
            # mapper = fs.get_mapper('gs://gcp-public-data-arco-era5/ar/1959-2022-1h-240x121_equiangular_with_poles_conservative.zarr')
            # Wait, that is an older format. Let's use the standard single-level
            # gs://gcp-public-data-arco-era5/co/single-level-reanalysis.zarr
            chunks = "geo" # or "time"

            store_url = f"https://arco.datastores.ecmwf.int/cadl-arco-{chunks}-007/arco/reanalysis_era5_land/sfc-2m-temperature/{chunks}Chunked.zarr"
            
            # Open dataset lazily, explicitly telling xarray to use anonymous access
            ds = xr.open_zarr(store_url, consolidated=True, storage_options={"headers": {"Authorization": f"Bearer 76d8e8fb-1f41-43c0-9972-c9769901e1ed"}})
            
            # Ensure slicing goes in the correct direction based on coordinate ordering
            # ERA5 latitudes are usually sorted descending (90 to -90)
            
            st.info("Dataset connected. Slicing region and time...")
            
            # Prepare time strings
            t_start = pd.to_datetime(start_date).strftime('%Y-%m-%d')
            t_end = pd.to_datetime(end_date).strftime('%Y-%m-%d')
            
            # Slice the dataset
            # Note: ECMWF ARCO latitudes are sorted ascending (-90 to 90)
            lat_slice = slice(lat_min, lat_max)
            lon_slice = slice(lon_min, lon_max)
            time_slice = slice(t_start, t_end)
            
            subset = ds[['t2m', 'd2m']].sel(
                latitude=lat_slice,
                longitude=lon_slice,
                time=time_slice
            )
            
            st.info(f"Triggering Dask to download chunks into memory. Fetching {subset.time.size} hours for {subset.latitude.size * subset.longitude.size} grid points...")
            
            # Compute to bring into memory
            subset.load()
            
            st.success("Data successfully fetched from the cloud!")
            
            with st.expander("View Raw xarray Dataset Metadata"):
                st.text(str(subset))
                
            with st.spinner("Calculating Relative Humidity and WBGT..."):
                # Temperatures from ARCO are usually in Kelvin
                t2m_k = subset['t2m'].values
                d2m_k = subset['d2m'].values
                
                # Convert to Celsius
                t2m_c = t2m_k - 273.15
                d2m_c = d2m_k - 273.15
                
                # Calculate Relative Humidity (%) using thermofeel's built-in function
                rh = thermofeel.calculate_relative_humidity_percent(t2m_k, d2m_k)
                
                # Calculate WBGT Simple
                wbgt_k = thermofeel.calculate_wbgt_simple(t2m_k, rh)
                wbgt = wbgt_k - 273.15
                
                # Aggregate across the spatial dimensions to get a time series
                wbgt_timeseries = np.nanmean(wbgt, axis=(1, 2))
                
                # Prepare plotting dataframe
                plot_df = pd.DataFrame({
                    "Time": subset.time.values,
                    "Average WBGT (°C)": wbgt_timeseries
                })
                
            st.subheader(f"Average WBGT over selected Bounding Box")
            
            fig = px.line(plot_df, x="Time", y="Average WBGT (°C)", title="Historical WBGT from ARCO-ERA5")
            # Add safe thresholds
            fig.add_hline(y=25.6, line_dash="dash", line_color="yellow", annotation_text="Moderate Risk")
            fig.add_hline(y=27.8, line_dash="dash", line_color="orange", annotation_text="Strong Risk")
            fig.update_layout(xaxis_title="Date", yaxis_title="WBGT (°C)")
            st.plotly_chart(fig, width="stretch")
            
            st.markdown("---")
            st.subheader("Spatial Distribution (Time-Averaged WBGT)")
            
            # Aggregate across the time dimension (axis=0) to get a 2D spatial grid
            wbgt_spatial = np.nanmean(wbgt, axis=0)
            
            # Extract coordinates and flatten
            lats = subset.latitude.values
            lons = subset.longitude.values
            lon_grid, lat_grid = np.meshgrid(lons, lats)
            
            spatial_df = pd.DataFrame({
                "lat": lat_grid.flatten(),
                "lon": lon_grid.flatten(),
                "Average WBGT (°C)": wbgt_spatial.flatten()
            })
            
            # Drop NaNs (e.g. ocean points in ERA5-Land)
            spatial_df = spatial_df.dropna()
            
            fig_map = px.scatter_map(
                spatial_df,
                lat="lat",
                lon="lon",
                color="Average WBGT (°C)",
                color_continuous_scale="Turbo",
                map_style="carto-positron",
                zoom=5,
                center={"lat": lat_grid.mean(), "lon": lon_grid.mean()},
                opacity=0.8,
                title="Average WBGT Map"
            )
            fig_map.update_layout(margin={"r":0,"t":40,"l":0,"b":0})
            st.plotly_chart(fig_map, width="stretch")
            
        except Exception as e:
            st.error(f"Error processing ARCO data: {e}")
            st.exception(e)
