import numpy as np
from scipy.optimize import fsolve
from scipy.signal import find_peaks, savgol_filter

# --- Helper functions for min detection and fitting ---

def mask(x, y, v1, v2):
    mask = (x >= v1) & (x <= v2)
    return x[mask], y[mask]

def calculate_snr_db(y_true, y_pred):
    signal = np.mean(y_true)
    noise = np.std(y_true - y_pred)
    if noise == 0:
        return float('inf')  # Prevent division by zero
    snr = signal / noise
    return 10 * np.log10(snr)

def polynomial_fit_expression(x_values, y_values, degree):
    coefficients = np.polyfit(x_values, y_values, degree)
    polynomial = np.poly1d(coefficients)
    terms = []
    for power, coeff in enumerate(reversed(coefficients)):
        if coeff != 0:
            term = f"{coeff:.2f}x^{power}" if power > 0 else f"{coeff:.2f}"
            terms.append(term)
    expression = " + ".join(terms)
    return expression, polynomial, coefficients

def opt_deg(x, y, min_snr_db=25, max_deg=9):
    for i in range(1, max_deg+1):
        _, poly, _ = polynomial_fit_expression(x, y, i)
        j = calculate_snr_db(y, poly(x))
        if j > min_snr_db:
            break
    return i

def find_polynomial_minimum(polynomial, coefficients, x_values):
    def polynomial_derivative(x):
        derivative_coefficients = np.polyder(coefficients)
        return np.polyval(derivative_coefficients, x)

    initial_guesses = np.linspace(min(x_values), max(x_values), len(coefficients) * 2)
    critical_points = fsolve(polynomial_derivative, initial_guesses)

    critical_points = np.unique(critical_points)
    critical_values = polynomial(critical_points)

    min_value = np.min(critical_values)
    min_point = critical_points[np.argmin(critical_values)]
    return min_value, min_point

def determine_min_wavelength(wavelengths, intensities):
    """
    Keep the same logic:
    - Focus on 650-750 nm
    - Smooth with Savitzky-Golay
    - Find main trough, nearest left/right peaks
    - Fit polynomial around approx min in [t-2, t+2]
    - Return (x_min, polynomial)
    """
    mask_rng = (wavelengths >= 650) & (wavelengths <= 750)
    wavelengths = wavelengths[mask_rng]
    intensities = intensities[mask_rng]

    smoothed = savgol_filter(intensities, window_length=101, polyorder=3)
    peaks, _ = find_peaks(smoothed)
    troughs, _ = find_peaks(-smoothed)
    if len(troughs) == 0:
        print("No trough detected.")
        return None, None

    main_trough = troughs[np.argmin(smoothed[troughs])]
    left_peaks = peaks[peaks < main_trough]
    right_peaks = peaks[peaks > main_trough]
    if len(left_peaks) == 0 or len(right_peaks) == 0:
        print("Unable to find peaks on both sides of the trough.")
        return None, None

    closest_left_peak = left_peaks[np.argmax(smoothed[left_peaks])]
    closest_right_peak = right_peaks[np.argmax(smoothed[right_peaks])]

    a = wavelengths[closest_right_peak]
    b = wavelengths[closest_left_peak]

    wl_subset, X_subset = mask(wavelengths, smoothed, b, a)
    approx_min = np.min(X_subset)
    index = np.where(X_subset == approx_min)[0]
    t = wl_subset[index[0]] if len(index) > 0 else wl_subset[0]

    x_values, y_values = mask(wavelengths, smoothed, t - 2, t + 2)
    m = opt_deg(x_values, y_values)
    _, polynomial, coeff = polynomial_fit_expression(x_values, y_values, m)

    _, x_min = find_polynomial_minimum(polynomial, coeff, x_values)
    return x_min, polynomial
