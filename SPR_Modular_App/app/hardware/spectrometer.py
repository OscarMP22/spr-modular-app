import os
import math
import numpy as np

from ctypes import cdll, c_int, c_double, byref, c_void_p

class ThorlabsCCS:
    """
    Minimal wrapper around TLCCS_64.dll used by original script.
    Only loaded/used when SIMULATE_HARDWARE=0 and DLL is present.
    """
    def __init__(self):
        self.lib = cdll.LoadLibrary("TLCCS_64.dll")
        self.ccs_handle = c_int(0)
        self.wavelengths = None

    def init(self, resource_name_ascii: bytes, integration_time_seconds: float):
        self.lib.tlccs_init(resource_name_ascii, 1, 1, byref(self.ccs_handle))
        self.lib.tlccs_setIntegrationTime(self.ccs_handle, c_double(integration_time_seconds))
        self.wavelengths = (c_double * 3648)()
        self.lib.tlccs_getWavelengthData(self.ccs_handle, 0, byref(self.wavelengths), c_void_p(None), c_void_p(None))

    def start_scan(self):
        return self.lib.tlccs_startScan(self.ccs_handle)

    def get_scan(self):
        data_array = (c_double * 3648)()
        self.lib.tlccs_getScanData(self.ccs_handle, byref(data_array))
        return np.array(self.wavelengths), np.array(data_array)

    def close(self):
        self.lib.tlccs_close(self.ccs_handle)

class SpectrometerSimulator:
    """
    Generates a synthetic spectrum with a dip around ~700 nm.
    The dip slightly drifts with each call to mimic dynamics.
    """
    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)
        self.call_idx = 0
        # Build a wavelength vector similar to CCS (3648 points, ~200-1000nm typical; we ensure 650-750 exists)
        self.wavelengths = np.linspace(200, 1000, 3648).astype(float)

    def init(self, *_args, **_kwargs):
        pass

    def start_scan(self):
        return 0

    def get_scan(self):
        self.call_idx += 1
        wl = self.wavelengths
        # base intensity
        y = 0.6 + 0.05 * np.sin(wl / 20.0)
        # moving dip centered around 700 nm +/- 3 nm
        center = 700 + 3.0 * np.sin(self.call_idx / 5.0)
        width = 6.0 + 1.0 * np.cos(self.call_idx / 7.0)
        dip = np.exp(-0.5 * ((wl - center) / width) ** 2)
        y = y - 0.3 * dip
        # Add small noise
        y += self.rng.normal(0, 0.003, size=wl.shape)
        return wl, y

    def close(self):
        pass
