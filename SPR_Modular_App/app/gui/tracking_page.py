from PyQt6.QtWidgets import QWidget, QVBoxLayout, QLabel
import pyqtgraph as pg
import numpy as np
from collections import defaultdict

class TrackingPage(QWidget):
    """Página de tracking de mínimos por canal, con línea + puntos y leyenda."""
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)

        title = QLabel("Tracked Minimum Wavelength Over Time")
        layout.addWidget(title)

        self.plot = pg.PlotWidget()
        self.plot.setBackground(None)
        self.plot.showGrid(x=True, y=True, alpha=0.25)
        self.plot.setLabel('bottom', 'Measurement Index')
        self.plot.setLabel('left', 'Wavelength (nm)')
        self.plot.addLegend(offset=(10, 10))
        layout.addWidget(self.plot)

        # channel -> dict(curve, scatter, xs, ys)
        self.series = {}
        # for reproducible colors per channel
        self._color_cache = {}
        # More vivid palettes for both themes
        self._palette_dark = [
            (0, 200, 255),   # cyan
            (255, 120, 0),   # orange
            (50, 220, 90),   # lime
            (255, 0, 150),   # magenta
            (255, 220, 0),   # yellow
            (80, 160, 255),  # blue
            (180, 80, 255),  # violet
            (255, 80, 80),   # red
        ]
        self._palette_light = [
            (0, 120, 200),   # deep blue
            (200, 80, 0),    # burnt orange
            (0, 140, 70),    # green
            (170, 0, 120),   # purple
            (170, 140, 0),   # olive yellow
            (20, 90, 180),   # royal blue
            (130, 60, 170),  # violet
            (180, 40, 40),   # brick red
        ]
        self._current_theme = "dark"

                # more "integer" axes
        ax = self.plot.getAxis('bottom')
        ax.setTickSpacing(1, 1)  # ticks every 1

    def _color_for_channel(self, ch: int):
        palette = self._palette_dark if (self._current_theme == "dark") else self._palette_light
        if ch not in self._color_cache:
            self._color_cache[ch] = palette[ch % len(palette)]
        return self._color_cache[ch]

    def clear_all(self):
        """Clear all series (useful when starting new experiment)."""
        self.plot.clear()
        self.plot.setLabel('bottom', 'Measurement Index')
        self.plot.setLabel('left', 'Wavelength (nm)')
        self.plot.addLegend(offset=(10, 10))
        self.series.clear()
        self._color_cache.clear()

    def _ensure_channel(self, channel: int):
        if channel in self.series:
            return
        color = self._color_for_channel(channel)
        name = f"Channel {channel+1}"
        # line + points
        curve = self.plot.plot(pen=color, name=name)
        scatter = pg.ScatterPlotItem(brush=color, pen=color, size=6)
        self.plot.addItem(scatter)
        self.series[channel] = {
            "curve": curve,
            "scatter": scatter,
            "xs": [],
            "ys": []
        }

    def add_point(self, channel: int, wavelength_nm: float):
        """Add new point to channel and update curve and scatter."""
        self._ensure_channel(channel)
        s = self.series[channel]
        xs, ys = s["xs"], s["ys"]

        xs.append(len(xs))                  # integer index
        ys.append(float(wavelength_nm))

        s["curve"].setData(xs, ys)
        s["scatter"].setData(xs, ys)

        # Auto-range with small vertical padding
        y_min = min(ys)
        y_max = max(ys)
        yr = (y_max - y_min) or 1.0
        self.plot.setYRange(y_min - 0.05*yr, y_max + 0.05*yr, padding=0)

        # X axis from 0 to last index with margin
        self.plot.setXRange(-0.5, max(xs) + 0.5, padding=0)

    # (Theme) No handler; reverted to previous state

    def apply_plot_theme(self, mode: str):
        # Save current theme
        self._current_theme = "light" if (mode == "light") else "dark"
        if self._current_theme == "light":
            self.plot.setBackground("w")
            fg = (30, 30, 30)
        else:
            self.plot.setBackground(None)
            fg = (230, 230, 230)

        pi = self.plot.getPlotItem()
        for name in ("left", "bottom"):
            ax = pi.getAxis(name)
            ax.setPen(fg)
            ax.setTextPen(fg)

        # Recolor curves and points with vivid theme palette
        for ch, s in self.series.items():
            # update cache with current theme palette
            self._color_cache[ch] = self._color_for_channel(ch)
            color = self._color_cache[ch]
            try:
                s["curve"].setPen(pg.mkPen(color, width=2))
                s["scatter"].setPen(pg.mkPen(color, width=1))
                s["scatter"].setBrush(color)
            except Exception:
                pass

        self.plot.repaint()
