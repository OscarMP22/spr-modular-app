from PyQt6.QtWidgets import QApplication
import sys

# Import compatible with both versions
try:
    import qdarktheme as qdt
except Exception:
    qdt = None

from app.gui.main_window import MainWindow

if __name__ == "__main__":
    app = QApplication(sys.argv)

    # Initial dark theme
    if qdt:
        if hasattr(qdt, "setup_theme"):
            qdt.setup_theme("dark")
        elif hasattr(qdt, "load_stylesheet"):
            app.setStyleSheet(qdt.load_stylesheet("dark"))

    win = MainWindow()
    win.show()
    sys.exit(app.exec())
