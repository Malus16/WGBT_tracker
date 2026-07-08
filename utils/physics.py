import numpy as np
import thermofeel

def calculate_wbgt_celsius(temp_c, rh):
    temp_k = temp_c + 273.15
    # calculate_wbgt_simple expects numpy arrays or single floats, and returns the WBGT in Kelvin
    wbgt_k = thermofeel.calculate_wbgt_simple(temp_k, rh)
    return wbgt_k - 273.15

def calculate_advanced_indices(temp_c, rh, pres_hpa, wind_ms, sw_rad, dir_rad, dni):
    temp_c = np.array(temp_c, dtype=float)
    rh = np.array(rh, dtype=float)
    pres_hpa = np.array(pres_hpa, dtype=float)
    wind_ms = np.array(wind_ms, dtype=float)
    sw_rad = np.array(sw_rad, dtype=float)
    dir_rad = np.array(dir_rad, dtype=float)
    dni = np.array(dni, dtype=float)
    
    temp_k = temp_c + 273.15
    
    # Calculate fdir: fraction of direct radiation
    fdir = np.zeros_like(sw_rad)
    valid_sw = sw_rad > 0
    fdir[valid_sw] = dir_rad[valid_sw] / sw_rad[valid_sw]
    fdir = np.clip(fdir, 0.0, 1.0)
    
    # Calculate cossza: cosine of solar zenith angle
    cossza = np.zeros_like(dni)
    valid_dni = dni > 0
    cossza[valid_dni] = dir_rad[valid_dni] / dni[valid_dni]
    cossza = np.clip(cossza, 0.0, 1.0)
    
    # 1. WBGT Liljegren
    wbgt_k = thermofeel.calculate_wbgt_liljegren(
        t2_k=temp_k,
        rh=rh,
        pressure=pres_hpa,
        va=wind_ms,
        ssrd=sw_rad,
        fdir=fdir,
        cossza=cossza
    )
    
    # 2. UTCI
    # To calculate UTCI we need MRT (Mean Radiant Temperature). We can derive MRT from the 
    # Globe Temperature (bgt_k), which is solved internally in Liljegren's wbgt method.
    
    # Apply identical KNMI guards used in `thermofeel._liljegren_wbgt`
    fdir_clamped = np.clip(fdir, 0.0, 0.9)
    fdir_clamped = np.where(cossza < thermofeel.liljegren.CZA_MIN, 0.0, fdir_clamped)
    
    wind_10m = np.maximum(wind_ms, thermofeel.liljegren.MIN_WIND_10M)
    speed_2m = thermofeel.liljegren.wind_speed_2m(wind_10m, cossza, sw_rad)
    
    # Solve for Globe Temperature [degC]
    tg_c = thermofeel.liljegren.solve_globe(
        temp_k, rh / 100.0, pres_hpa, speed_2m, sw_rad, fdir_clamped, cossza
    )
    bgt_k = tg_c + 273.15
    
    # Compute MRT
    mrt_k = thermofeel.calculate_mrt_from_bgt(temp_k, bgt_k, wind_10m)
    
    # Compute Saturation Vapour Pressure for UTCI
    ehpa = thermofeel.calculate_saturation_vapour_pressure(temp_k) * (rh / 100.0)
    
    # Calculate UTCI
    utci_k = thermofeel.calculate_utci(temp_k, wind_10m, mrt_k, ehPa=ehpa)
    
    return wbgt_k - 273.15, utci_k - 273.15

def color_wbgt(val):
    try:
        val = float(val)
        if val > 32:
            return 'background-color: #8b0000; color: white' # Dark Red
        elif val > 29.5:
            return 'background-color: #ff4b4b; color: white' # Red
        elif val > 27.8:
            return 'background-color: #ffa421; color: white' # Orange
        elif val > 25.6:
            return 'background-color: #ffe83f; color: black' # Yellow
    except:
        pass
    return ''

def color_utci(val):
    try:
        val = float(val)
        if val > 46:
            return 'background-color: #8b0000; color: white' # Dark Red
        elif val > 38:
            return 'background-color: #ff4b4b; color: white' # Red
        elif val > 32:
            return 'background-color: #ffa421; color: white' # Orange
        elif val > 26:
            return 'background-color: #ffe83f; color: black' # Yellow
    except:
        pass
    return ''
