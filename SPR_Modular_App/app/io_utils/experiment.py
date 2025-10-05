import os
import time
import csv
from tkinter import filedialog, simpledialog, messagebox

def create_experiment_directory(state):
    """
    Ask path + experiment name, then create directories:
    - {experiment}/spectrum
    - {experiment}/minimum_tracking
    Saves paths on state: state.experiment_dir, state.spectrum_dir, state.min_tracking_dir
    """
    file_path = filedialog.askdirectory(title="Select Directory to Save Data")
    if not file_path:
        messagebox.showerror("Error", "No directory selected.")
        return False

    experiment_name = simpledialog.askstring("Experiment Name", "Enter the experiment name:")
    if not experiment_name:
        messagebox.showerror("Error", "No experiment name provided.")
        return False

    current_date = time.strftime("%Y%m%d")
    state.experiment_dir = os.path.join(file_path, f"{current_date}_{experiment_name}")
    os.makedirs(state.experiment_dir, exist_ok=True)

    state.spectrum_dir = os.path.join(state.experiment_dir, "spectrum")
    state.min_tracking_dir = os.path.join(state.experiment_dir, "minimum_tracking")
    os.makedirs(state.spectrum_dir, exist_ok=True)
    os.makedirs(state.min_tracking_dir, exist_ok=True)

    messagebox.showinfo("Directory Created", f"Experiment directory created at: {state.experiment_dir}")
    return True

def save_spectrum_data(state, wavelengths, intensities, channel):
    """Save the spectrum data for each channel in a separate file."""
    file_path = os.path.join(state.spectrum_dir, f'spectrum_data_channel_{channel + 1}.csv')
    write_header = not os.path.exists(file_path)
    with open(file_path, mode='a', newline='') as f:
        writer = csv.writer(f)
        if write_header:
            writer.writerow(['Wavelength (nm)', 'Intensity'])
        for wl, it in zip(wavelengths, intensities):
            writer.writerow([wl, it])
        writer.writerow([])  # blank line between measurements

def save_min_wavelength_data(state, channel, min_wavelength):
    """Save the tracked minimum wavelength data for the specified channel to its CSV file."""
    elapsed_time = time.time() - state.start_time  # seconds
    file_path = os.path.join(state.min_tracking_dir, f'tracked_min_wavelength_channel_{channel + 1}.csv')
    write_header = not os.path.exists(file_path)
    with open(file_path, mode='a', newline='') as f:
        writer = csv.writer(f)
        if write_header:
            writer.writerow(['elapsed_time_sec', 'min_wavelength_nm'])
        writer.writerow([elapsed_time, min_wavelength])
