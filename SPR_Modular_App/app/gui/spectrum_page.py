from PyQt6.QtWidgets import (
    QWidget, QGridLayout, QLabel, QPushButton, QFormLayout, QLineEdit, QFrame, QMessageBox, QApplication,
    QGroupBox, QSpinBox, QDoubleSpinBox
)
from PyQt6.QtCore import QTimer, QThread, pyqtSignal, QObject
import pyqtgraph as pg
import numpy as np
import time

# Backend existente
from app.config import read_default_parameters
from app.hardware.arduino import ArduinoInterface, ArduinoSimulator
from app.hardware.spectrometer import ThorlabsCCS, SpectrometerSimulator
from app.io_utils.experiment import create_experiment_directory, save_spectrum_data, save_min_wavelength_data
from app.analysis.signal_processing import determine_min_wavelength


# --- Worker thread for interval sweep (moves motor + reads spectrum) ---
class IntervalWorker(QObject):
    progressed = pyqtSignal(int, object, object)   # channel, wavelengths(np.ndarray), intensities(np.ndarray)
    finished = pyqtSignal()
    statusMsg = pyqtSignal(str)

    def __init__(self, parent_ui):
        super().__init__()
        self.ui = parent_ui
        self._running = True

    def stop(self):
        self._running = False

    def run(self):
        try:
            self.statusMsg.emit("Status: Interval Motion Running...")
            while self._running:
                for ch in range(self.ui.num_intervals):
                    if not self._running:
                        self.finished.emit()
                        return

                    # MOVE interval steps
                    cmd = f"MOVE {self.ui.interval_steps}\n".encode()
                    self.ui.arduino.write(cmd)

                    # Wait for MOVED
                    while True:
                        resp = self.ui.arduino.readline().decode().strip()
                        if resp:
                            print("Arduino:", resp)
                        if resp == "MOVED":
                            break
                        if not self._running:
                            self.finished.emit()
                            return

                    self.statusMsg.emit(f"Status: Paused at Channel {ch+1}")
                    time.sleep(0.5)

                    # Read spectrum (average)
                    averages = self.ui.spin_averages.value()
                    wavelengths, intensities = self.ui.read_spectrum_avg(averages)
                    self.progressed.emit(ch, wavelengths, intensities)

                # Return to origin
                back = -self.ui.num_intervals * self.ui.interval_steps
                self.ui.arduino.write(f"MOVE {back}\n".encode())
                while True:
                    resp = self.ui.arduino.readline().decode().strip()
                    if resp:
                        print("Arduino:", resp)
                    if resp == "MOVED":
                        break
                    if not self._running:
                        self.finished.emit()
                        return

                self.statusMsg.emit("Status: Back at start position")
        finally:
            self.finished.emit()


class SpectrumPage(QWidget):
    # Emit detected minimum so tracking tab can consume it
    minDetected = pyqtSignal(int, float)  # (channel, min_wavelength_nm)

    def __init__(self):
        super().__init__()
        self._build_controls()
        self._build_plot()
        self._init_state()
        self.timer = None  # demo off

    # === control panel (left) ===
    def _build_controls(self):
        self.ctrl_frame = QFrame()
        root = QFormLayout(self.ctrl_frame)
        root.setHorizontalSpacing(12)
        root.setVerticalSpacing(10)
        root.setContentsMargins(12, 12, 12, 12)

        # Motor settings
        motor_group = QGroupBox("Motor")
        motor = QFormLayout(motor_group)
        motor.setHorizontalSpacing(8)
        motor.setVerticalSpacing(6)

        self.spin_initial_pos = QSpinBox()
        self.spin_initial_pos.setRange(-10_000_000, 10_000_000)
        self.spin_initial_pos.setSingleStep(100)
        self.spin_initial_pos.setToolTip("Initial step position for homing/zeroing.")

        self.spin_num_intervals = QSpinBox()
        self.spin_num_intervals.setRange(1, 64)
        self.spin_num_intervals.setSingleStep(1)
        self.spin_num_intervals.setToolTip("Number of channels/intervals to scan.")

        self.spin_steps_per_interval = QSpinBox()
        self.spin_steps_per_interval.setRange(1, 1_000_000)
        self.spin_steps_per_interval.setSingleStep(100)
        self.spin_steps_per_interval.setToolTip("Motor steps between channels.")

        motor.addRow("Initial Position (steps):", self.spin_initial_pos)
        motor.addRow("Number of Intervals:", self.spin_num_intervals)
        motor.addRow("Steps Per Interval:", self.spin_steps_per_interval)

        # Spectrometer settings
        spec_group = QGroupBox("Spectrometer")
        spec = QFormLayout(spec_group)
        spec.setHorizontalSpacing(8)
        spec.setVerticalSpacing(6)

        self.input_resource_name = QLineEdit()
        self.input_resource_name.setPlaceholderText("USB0::...::RAW")
        self.input_resource_name.setClearButtonEnabled(True)
        self.input_resource_name.setToolTip("Resource name or VISA address of the spectrometer.")

        self.spin_integration_ms = QDoubleSpinBox()
        self.spin_integration_ms.setRange(0.1, 10_000.0)
        self.spin_integration_ms.setDecimals(1)
        self.spin_integration_ms.setSingleStep(1.0)
        self.spin_integration_ms.setToolTip("Integration time in milliseconds.")

        self.spin_averages = QSpinBox()
        self.spin_averages.setRange(1, 100)
        self.spin_averages.setValue(10)
        self.spin_averages.setToolTip("Number of spectrum averages for noise reduction.")

        spec.addRow("Resource Name:", self.input_resource_name)
        spec.addRow("Integration Time (ms):", self.spin_integration_ms)
        spec.addRow("Averages:", self.spin_averages)

        root.addRow(motor_group)
        root.addRow(spec_group)

        # Status
        self.status_label = QLabel("Status: Idle")
        root.addRow(self.status_label)

    # === plot panel (right) ===
    def _build_plot(self):
        self.plot_frame = QFrame()
        grid = QGridLayout(self.plot_frame)
        grid.setContentsMargins(8, 8, 8, 8)

        self.plot_widget = pg.PlotWidget()
        self.plot_widget.setBackground(None)
        self.legend = self.plot_widget.addLegend(offset=(10, 10))  # ← ONLY ONE LEGEND
        self.plot_widget.showGrid(x=True, y=True, alpha=0.25)
        self.plot_widget.setMenuEnabled(False)
        self.plot_widget.setAntialiasing(True)
        self.plot_widget.setLabel('bottom', 'Wavelength (nm)')
        self.plot_widget.setLabel('left', 'Intensity (a.u.)')

        self.curve = self.plot_widget.plot()  # No initial name
        # Showy pen by default (contrasts in both themes)
        try:
            self.curve.setPen(pg.mkPen((0, 200, 255), width=2))  # cyan
        except Exception:
            pass
        self.current_channel_name = None  # To track current name
        # Vivid palettes by theme and current channel state
        self._current_theme = "dark"
        self._palette_dark = [
            (0, 200, 255),   # ch1 - cyan
            (255, 120, 0),   # ch2 - orange
            (50, 220, 90),   # ch3 - lime
            (255, 0, 150),   # ch4 - magenta
        ]
        self._palette_light = [
            (0, 120, 200),   # ch1 - deep blue
            (200, 80, 0),    # ch2 - burnt orange
            (0, 140, 70),    # ch3 - green
            (170, 0, 120),   # ch4 - purple
        ]
        self.last_channel = None
        # (Theme) Don't save current name or handlers
        self.min_marker = pg.ScatterPlotItem(size=8, brush='g', pen='g')
        self.plot_widget.addItem(self.min_marker)

        grid.addWidget(self.plot_widget, 0, 0)

        
    # === state and backend ===
    def _init_state(self):
        params = read_default_parameters()
        self.parameters = params
        self.serial_port = params.get("SERIAL_PORT", "COMx")
        self.baud_rate = 115200
        self.initial_position = int(params.get("INITIAL_POSITION", 0))
        self.num_intervals = int(params.get("NUMBER_OF_CHANNELS", 1))
        self.interval_steps = int(params.get("INTERVAL_DISTANCE", 100))
        self.spectrometer_resource_name = params.get("SPECTROMETER_RESOURCE_NAME", "")
        self.integration_time = float(params.get("INTEGRATION_TIME", 100))
        self.averages = int(params.get("AVERAGES", 10))
        self.simulate_hardware = params.get("SIMULATE_HARDWARE", "0") == "1"

        # UI defaults
        self.spin_initial_pos.setValue(self.initial_position)
        self.spin_steps_per_interval.setValue(self.interval_steps)
        self.spin_num_intervals.setValue(self.num_intervals)
        self.spin_integration_ms.setValue(self.integration_time)
        self.spin_averages.setValue(self.averages)

        # hw
        self.arduino = None
        self.spec = None

        # data / dirs
        self.experiment_dir = None
        self.spectrum_dir = None
        self.min_tracking_dir = None
        self.start_time = None

        # Tracking per channel
        self.tracked_min = {}  # channel -> list of min wavelengths

        # hilo
        self.thread = None
        self.worker = None

    # === public API for splitter ===
    def formPanel(self) -> QWidget:
        return self.ctrl_frame

    def plotPanel(self) -> QWidget:
        return self.plot_frame

    # === backend helpers ===
    def _init_arduino(self):
        if self.simulate_hardware:
            self.arduino = ArduinoSimulator()
            return
        try:
            self.arduino = ArduinoInterface(self.serial_port, self.baud_rate, timeout=1)
        except Exception as e:
            QMessageBox.information(self, "Info", f"Failed to connect to Arduino ({e}). Using simulator.")
            self.arduino = ArduinoSimulator()

    def _init_spectrometer(self):
        if self.simulate_hardware:
            self.spec = SpectrometerSimulator()
            return
        try:
            self.spec = ThorlabsCCS()
            rn = self.input_resource_name.text().encode('ascii')
            it_ms = float(self.spin_integration_ms.value())
            self.spec.init(rn, it_ms * 1e-3)
        except Exception as e:
            QMessageBox.information(self, "Info", f"Failed to init spectrometer ({e}). Using simulator.")
            self.spec = SpectrometerSimulator()

    def read_spectrum_avg(self, averages=10):
        """Read and average N spectra from active backend."""
        if self.spec is None:
            return None, None
        acc = None
        wref = None
        for i in range(averages):
            r = self.spec.start_scan()
            if r != 0:
                raise RuntimeError(f"Failed to start scan #{i+1} (error code: {r})")
            wl, intens = self.spec.get_scan()
            if acc is None:
                wref = wl
                acc = intens.astype(float)
            else:
                acc += intens
        return wref, acc / max(1, averages)

    # === UI slots ===
    def on_home(self):
        if not self.arduino:
            self._init_arduino()

        self.status_label.setText("Status: Homing...")
        self.arduino.write(b'HOME\n')
        # wait without blocking (brief polling)
        t0 = time.time()
        while True:
            resp = self.arduino.readline().decode().strip()
            if resp:
                print("Arduino:", resp)
            if resp == "HOMED":
                self.status_label.setText("Status: Homed")
                # Create experiment directory
                if create_experiment_directory(self):
                    self.start_time = time.time()
                return
            if time.time() - t0 > 30:
                QMessageBox.critical(self, "Error", "Homing timeout.")
                return
            QApplication.processEvents()

    def on_set_position(self):
        if not self.arduino:
            QMessageBox.critical(self, "Error", "Arduino is not connected.")
            return
        pos = int(self.spin_initial_pos.value())

        self.status_label.setText(f"Status: Moving to {pos}...")
        self.arduino.write(f"MOVE {pos}\n".encode())

        while True:
            resp = self.arduino.readline().decode().strip()
            if resp:
                print("Arduino:", resp)
            if resp == "MOVED":
                self.status_label.setText("Status: Ready for commands")
                QMessageBox.information(self, "Stepper Motor", f"Position set to zero at step {pos}.")
                break
            QApplication.processEvents()

    def on_start_interval(self):
        if not self.arduino:
            QMessageBox.critical(self, "Error", "Arduino is not connected.")
            return
        if not self.experiment_dir:
            QMessageBox.critical(self, "Error", "Please home the motor and set up the experiment directory first.")
            return
        self.num_intervals = int(self.spin_num_intervals.value())
        self.interval_steps = int(self.spin_steps_per_interval.value())
        if self.num_intervals <= 0 or self.interval_steps <= 0:
            QMessageBox.critical(self, "Error", "Please enter valid numbers for intervals and steps.")
            return

        # init spec (real or sim)
        self._init_spectrometer()

            # prepare thread
        self.worker = IntervalWorker(self)
        self.thread = QThread(self)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.progressed.connect(self._on_channel_acquired)
        self.worker.statusMsg.connect(self.status_label.setText)
        self.worker.finished.connect(self._on_worker_finished)
        self.thread.start()

    def on_stop_interval(self):
        if self.worker:
            self.worker.stop()

    def _on_worker_finished(self):
        self.status_label.setText("Status: Idle")
        if self.thread:
            self.thread.quit()
            self.thread.wait()
            self.thread = None
            self.worker = None

    def _set_curve_name(self, name: str):
        """Update curve label in legend replacing the previous one."""
        try:
            # If there's a previous name, remove it from legend
            if self.current_channel_name is not None and self.legend is not None:
                try:
                    self.legend.removeItem(self.current_channel_name)
                except:
                    pass
            
            # Update current name
            self.current_channel_name = name
            
            # Add curve with new name to legend
            if self.legend is not None:
                self.legend.addItem(self.curve, name)
                
        except Exception as e:
            print(f"Error updating curve name: {e}")
            # Fallback: recreate legend completely
            try:
                if self.legend is not None:
                    self.plot_widget.removeItem(self.legend)
                self.legend = self.plot_widget.addLegend(offset=(10, 10))
                self.legend.addItem(self.curve, name)
                self.current_channel_name = name
            except Exception as e2:
                print(f"Error recreating legend: {e2}")
                

    def _color_for_channel(self, ch: int):
        palette = self._palette_dark if (self._current_theme == "dark") else self._palette_light
        if ch is None:
            ch = 0
        return palette[ch % len(palette)]


    def _on_channel_acquired(self, channel, wavelengths, intensities):
        if wavelengths is None or intensities is None or len(wavelengths) == 0:
            self.status_label.setText(f"Status: No spectrum data read (Channel {channel+1})")
            return

        # Save spectrum
        save_spectrum_data(self, wavelengths, intensities, channel)

        # Detect minimum
        min_wl, _poly = determine_min_wavelength(np.array(wavelengths), np.array(intensities))
        if min_wl is None:
            self.status_label.setText(f"Status: No trough detected at Channel {channel+1}")
            return

        # Update curve name according to channel
        self._set_curve_name(f"Channel {channel+1}")

        # Plot
        # Set color according to channel and theme
        self.last_channel = channel
        try:
            col = self._color_for_channel(channel)
            self.curve.setPen(pg.mkPen(col, width=2))
            # minimum ALWAYS in green
            green = (0, 200, 0)
            self.min_marker.setPen(pg.mkPen(green))
            self.min_marker.setBrush(green)
        except Exception:
            pass

        self.curve.setData(wavelengths, intensities)
        idx = int(np.argmin(intensities))
        y_min = float(intensities[idx])
        self.min_marker.setData([float(min_wl)], [y_min])

        # Save minimum and emit signal
        if channel not in self.tracked_min:
            self.tracked_min[channel] = []
        self.tracked_min[channel].append(float(min_wl))
        save_min_wavelength_data(self, channel, float(min_wl))
        self.minDetected.emit(channel, float(min_wl))

        self.status_label.setText(f"Status: Channel {channel+1} - Min λ = {min_wl:.2f} nm")

    def apply_plot_theme(self, mode: str):
        # Save current theme
        self._current_theme = "light" if (mode == "light") else "dark"
        if self._current_theme == "light":
            self.plot_widget.setBackground("w")
            fg = (30, 30, 30)   # dark text/axes
        else:
            self.plot_widget.setBackground(None)  # inherit from Qt dark theme
            fg = (230, 230, 230)

        pi = self.plot_widget.getPlotItem()
        for name in ("left", "bottom"):
            ax = pi.getAxis(name)
            ax.setPen(fg)
            ax.setTextPen(fg)

        # Apply vivid colors according to current channel
        try:
            col = self._color_for_channel(self.last_channel)
            self.curve.setPen(pg.mkPen(col, width=2))
            # minimum ALWAYS in green
            green = (0, 200, 0)
            self.min_marker.setPen(pg.mkPen(green))
            self.min_marker.setBrush(green)
        except Exception:
            pass

        # refresco visual
        self.plot_widget.repaint()