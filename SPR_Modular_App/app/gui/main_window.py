from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QStatusBar,
    QTabWidget, QSplitter, QMessageBox, QToolButton, QHBoxLayout, QLabel, QFrame
)
from PyQt6.QtCore import Qt, pyqtSignal, QUrl, QSize
from PyQt6.QtGui import QDesktopServices, QIcon

# Theme compatibility (new/old API)
try:
    import qdarktheme as qdt
except Exception:
    qdt = None

# Modern FontAwesome icons if available
try:
    import qtawesome as qta
except Exception:
    qta = None

from .spectrum_page import SpectrumPage
from .tracking_page import TrackingPage


class MainWindow(QMainWindow):
    themeToggled = pyqtSignal(str)

    
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SPR Controller")
        self.resize(1280, 780)

        # Tabs and pages
        # (The toolbar is created after instantiating the pages)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.setTabPosition(QTabWidget.TabPosition.North)
        self.tabs.setMovable(False)
        self.tabs.setDocumentMode(True)

        # --- Page 1: Settings & Spectrum with splitter ---
        self.page_spectrum = QWidget()
        sp_layout = QVBoxLayout(self.page_spectrum)
        sp_layout.setContentsMargins(8, 8, 8, 8)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.spectrum_page = SpectrumPage()
        splitter.addWidget(self.spectrum_page.formPanel())
        splitter.addWidget(self.spectrum_page.plotPanel())
        splitter.setSizes([360, 1000])
        splitter.setChildrenCollapsible(False)
        sp_layout.addWidget(splitter)
        self.tabs.addTab(self.page_spectrum, "Settings & Spectrum")

        # --- Page 2: Tracking ---
        self.tracking_page = TrackingPage()
        self.tabs.addTab(self.tracking_page, "Minimum Tracking")

        # Connect: when SpectrumPage detects a minimum, add point to tracking
        self.spectrum_page.minDetected.connect(
            lambda ch, wl: self.tracking_page.add_point(ch, wl)
        )

        # Central
        central = QWidget()
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        # Step bar (simple and guided)
        self._build_steps_bar()
        lay.addWidget(self.steps_frame)
        lay.addWidget(self.steps_help)
        lay.addWidget(self.tabs)
        self.setCentralWidget(central)

        # Status bar
        self.setStatusBar(QStatusBar())

            # Fine QSS styling
        self.setStyleSheet("""
        QTabWidget::pane { border: 0px; }
        QTabBar::tab { padding: 8px 14px; }
        """)

    # (Classic toolbar deactivated to simplify UI)

            # Initial theme
        self._theme = "dark"   # or "light" if you prefer
        # Connect theme changes to pages (AFTER creating them)
        self.themeToggled.connect(self.spectrum_page.apply_plot_theme)
        self.themeToggled.connect(self.tracking_page.apply_plot_theme)

        # Apply and propagate initial theme (so plots update)
        self.apply_theme(self._theme)
        self.themeToggled.emit(self._theme)

    # Theme compatible
    def apply_theme(self, mode: str):
        """Apply 'dark' or 'light' according to installed qdarktheme version."""
        if not qdt:
            return

        if hasattr(qdt, "setup_theme"):  # Modern API (pyqtdarktheme)
            qdt.setup_theme(mode)
        elif hasattr(qdt, "load_stylesheet"):  # Old API (qdarktheme)
            # update stylesheet across entire app
            from PyQt6.QtWidgets import QApplication
            QApplication.instance().setStyleSheet(qdt.load_stylesheet(mode))

    def toggle_theme(self):
        """Toggle between light and dark mode."""
        self._theme = "light" if self._theme == "dark" else "dark"
        self.apply_theme(self._theme)
        self.themeToggled.emit(self._theme)

    # ====== Modern and guided UI ======
    def _fa_icon(self, name: str, color: str = "#09c") -> QIcon:
        if qta:
            try:
                return qta.icon(name, color=color)
            except Exception:
                pass
        return QIcon()

    def _build_steps_bar(self):
        self.steps_frame = QFrame()
        self.steps_frame.setObjectName("stepsFrame")
        self.steps_frame.setStyleSheet(
            "#stepsFrame { border-bottom: 1px solid rgba(127,127,127,0.25); }"
        )
        h = QHBoxLayout(self.steps_frame)
        h.setContentsMargins(8, 6, 8, 6)
        h.setSpacing(12)

        def mk_btn(text: str, icon: QIcon) -> QToolButton:
            b = QToolButton()
            b.setText(text)
            b.setIcon(icon)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setIconSize(QSize(28, 28))
            b.setMinimumWidth(110)
            return b

        self.btn_home = mk_btn("1. Home", self._fa_icon("fa.home"))
        self.btn_setpos = mk_btn("2. Set Pos", self._fa_icon("fa.map-marker"))
        self.btn_start = mk_btn("3. Start", self._fa_icon("fa.play", "#10b981"))
        self.btn_stop = mk_btn("Stop", self._fa_icon("fa.stop", "#ef4444"))
        self.btn_folder = mk_btn("Open Folder", self._fa_icon("fa.folder-open"))
        self.btn_theme = mk_btn("Theme", self._fa_icon("fa.adjust"))

        h.addWidget(self.btn_home)
        h.addWidget(self.btn_setpos)
        h.addWidget(self.btn_start)
        h.addWidget(self.btn_stop)
        h.addStretch(1)
        h.addWidget(self.btn_folder)
        h.addWidget(self.btn_theme)

        # Quick help
        self.steps_help = QLabel("Steps: 1) Home motor → 2) Set position → 3) Start interval. Use Stop to end.")
        self.steps_help.setStyleSheet("color: rgba(127,127,127,0.9); padding: 0 8px 6px 12px;")

        # Initial states
        self.btn_start.setEnabled(False)  # until experiment_dir exists
        self.btn_stop.setEnabled(False)

        # Connections
        self.btn_home.clicked.connect(self._ui_home)
        self.btn_setpos.clicked.connect(self._ui_setpos)
        self.btn_start.clicked.connect(self._ui_start)
        self.btn_stop.clicked.connect(self._ui_stop)
        self.btn_folder.clicked.connect(self._open_experiment_folder)
        self.btn_theme.clicked.connect(self.toggle_theme)

    def _ui_home(self):
        self.spectrum_page.on_home()
        # If homing created experiment folder, enable Start
        if getattr(self.spectrum_page, "experiment_dir", None):
            self.btn_start.setEnabled(True)

    def _ui_setpos(self):
        self.spectrum_page.on_set_position()

    def _ui_start(self):
        self.spectrum_page.on_start_interval()
        self.btn_start.setEnabled(False)
        self.btn_stop.setEnabled(True)

    def _ui_stop(self):
        self.spectrum_page.on_stop_interval()
        self.btn_start.setEnabled(True)
        self.btn_stop.setEnabled(False)

    # ====== Actions and Menus (kept for compat, not used) ======

    def _open_experiment_folder(self):
        path = getattr(self.spectrum_page, "experiment_dir", None)
        if not path:
            QMessageBox.information(self, "Experiment Folder", "No experiment folder yet. Home the motor first.")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path))