import numpy as np
import thermofeel

# Standard outdoor land surface constants for Mean Radiant Temperature (UTCI)
SURFACE_ALBEDO = 0.20
SURFACE_EMISSIVITY = 0.97


def calculate_wbgt_celsius(temp_c, rh):
    temp_k = temp_c + 273.15
    # calculate_wbgt_simple expects numpy arrays or single floats, and returns the WBGT in Kelvin
    wbgt_k = thermofeel.calculate_wbgt_simple(temp_k, rh)
    return wbgt_k - 273.15


def calculate_advanced_indices(temp_c, rh, pres_hpa, wind_ms, sw_rad, dir_rad, dni, cossza=None):
    temp_c = np.array(temp_c, dtype=float)
    # Floor RH slightly above 0% to avoid log(0) NaN in thermofeel.liljegren.dew_point
    rh = np.clip(np.array(rh, dtype=float), 0.1, 100.0)
    pres_hpa = np.array(pres_hpa, dtype=float)
    wind_ms = np.array(wind_ms, dtype=float)
    sw_rad_pos = np.maximum(np.array(sw_rad, dtype=float), 0.0)
    dir_rad_pos = np.clip(np.array(dir_rad, dtype=float), 0.0, sw_rad_pos)
    dni_pos = np.maximum(np.array(dni, dtype=float), 0.0)

    temp_k = temp_c + 273.15

    # Direct-beam fraction of downward shortwave radiation [0, 1]
    fdir = np.zeros_like(sw_rad_pos)
    valid_sw = sw_rad_pos > 0
    fdir[valid_sw] = dir_rad_pos[valid_sw] / sw_rad_pos[valid_sw]
    fdir = np.clip(fdir, 0.0, 1.0)

    # Cosine of solar zenith angle [0, 1]
    if cossza is not None:
        cossza = np.clip(np.asarray(cossza, dtype=float), 0.0, 1.0)
    else:
        cossza = np.zeros_like(dni_pos)
        valid_dni = dni_pos > 0
        cossza[valid_dni] = dir_rad_pos[valid_dni] / dni_pos[valid_dni]
        cossza = np.clip(cossza, 0.0, 1.0)
        # Overcast daytime (diffuse shortwave > 0 but no direct beam):
        # use a small positive sentinel (< CZA_MIN) so wind_speed_2m selects
        # daytime stability without activating direct-beam solar geometry.
        cossza = np.where((~valid_dni) & (sw_rad_pos > 0), 1e-4, cossza)

    # 1. WBGT Liljegren (expects 10 m wind, RH %, pressure hPa)
    wbgt_k = thermofeel.calculate_wbgt_liljegren(
        t2_k=temp_k,
        rh=rh,
        pressure=pres_hpa,
        va=wind_ms,
        ssrd=sw_rad_pos,
        fdir=fdir,
        cossza=cossza,
    )

    # 2. UTCI via Di Napoli et al. (2020) human Mean Radiant Temperature
    # (avoids the 50.8 mm vs 150 mm globe mismatch and redundant solve_globe pass)
    emis_sky = thermofeel.liljegren.emis_atm(temp_k, rh / 100.0)
    strd = emis_sky * thermofeel.liljegren.STEFANB * (temp_k ** 4)
    lur = SURFACE_EMISSIVITY * thermofeel.liljegren.STEFANB * (temp_k ** 4)
    strr = strd - lur
    ssr = sw_rad_pos * (1.0 - SURFACE_ALBEDO)
    # Guard DNI below the 89.5 deg horizon threshold to match Liljegren
    dni_eff = np.where(cossza > thermofeel.liljegren.CZA_MIN, dni_pos, 0.0)

    mrt_k = thermofeel.calculate_mean_radiant_temperature(
        ssrd=sw_rad_pos,
        ssr=ssr,
        dsrp=dni_eff,
        strd=strd,
        fdir=dir_rad_pos,
        strr=strr,
        cossza=cossza,
    )

    # Clamp 10 m wind to the UTCI polynomial validity range [0.5, 17.0] m/s
    wind_utci = np.clip(wind_ms, 0.5, 17.0)
    ehpa = thermofeel.calculate_saturation_vapour_pressure(temp_k) * (rh / 100.0)
    utci_k = thermofeel.calculate_utci(temp_k, wind_utci, mrt_k, ehPa=ehpa)

    return wbgt_k - 273.15, utci_k - 273.15


def color_wbgt(val):
    try:
        val = float(val)
        if val > 32:
            return 'background-color: #8b0000; color: white'  # Dark Red
        elif val > 29.5:
            return 'background-color: #ff4b4b; color: white'  # Red
        elif val > 27.8:
            return 'background-color: #ffa421; color: white'  # Orange
        elif val > 25.6:
            return 'background-color: #ffe83f; color: black'  # Yellow
    except (TypeError, ValueError):
        pass
    return ''


def color_utci(val):
    try:
        val = float(val)
        if val > 46:
            return 'background-color: #8b0000; color: white'  # Dark Red
        elif val > 38:
            return 'background-color: #ff4b4b; color: white'  # Red
        elif val > 32:
            return 'background-color: #ffa421; color: white'  # Orange
        elif val > 26:
            return 'background-color: #ffe83f; color: black'  # Yellow
    except (TypeError, ValueError):
        pass
    return ''
