
# SPR Stepper + Spectrometer Controller (Modular)

This refactor splits your original single-file script into modules **without changing functionality**, and adds **optional simulators** for Arduino and the Thorlabs CCS spectrometer so you can run the GUI without hardware.

## Layout

```
app/
  __init__.py
  main.py                 # Tk bootstrap
  gui.py                  # StepperControlApp (UI + control flow)
  config.py               # Read Default_Parameters.txt
  hardware/
    __init__.py
    arduino.py            # ArduinoInterface + ArduinoSimulator
    spectrometer.py       # ThorlabsCCS + SpectrometerSimulator
  analysis/
    signal_processing.py  # Min detection + poly fit helpers
  io_utils/
    experiment.py         # Experiment folders + CSV writes
  plotting/
    __init__.py           # (placeholder for future split of plotting)
Default_Parameters.txt
requirements.txt
run.py                    # Entry point (python run.py)
```

## Simulators

- **Arduino simulator** emulates `HOME` and `MOVE N` with realistic timing and emits `HOMED` / `MOVED` lines.
- **Spectrometer simulator** returns synthetic spectra with a single dip around ~700 nm that drifts slightly across measurements to mimic SPR shifts.

### How to enable simulation
- Set `SIMULATE_HARDWARE=1` in `Default_Parameters.txt`, **or**
- Leave it at `0` and the app will try real devices; on failure, it falls back to simulators (you’ll get an info dialog).

## Run

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run.py
```

When you click **Home Motor**, you’ll be prompted to choose an experiment directory and name. The program writes CSVs into `spectrum/` and `minimum_tracking/` subfolders as before.

## Notes

- Thorlabs DLL (`TLCCS_64.dll`) is only loaded if available and if simulation is off.
- The **read_spectrum** function keeps the **averaging** behavior (default 10 acquisitions) as in your latest message.
- Plotting keeps the same style; we only reorganized code.
