import time
import threading

try:
    import serial
except Exception:
    serial = None

class ArduinoInterface:
    """Real Arduino over pyserial; minimal wrapper for this app."""
    def __init__(self, port, baudrate=115200, timeout=1):
        if serial is None:
            raise RuntimeError("pyserial not available")
        self._ser = serial.Serial(port, baudrate, timeout=timeout)

    def write(self, b):
        self._ser.write(b)

    def readline(self):
        return self._ser.readline()

    @property
    def is_open(self):
        return self._ser.is_open

    def close(self):
        self._ser.close()

class _FakeLineBuffer:
    def __init__(self):
        self._lines = []
        self._lock = threading.Lock()

    def push(self, line: str):
        with self._lock:
            self._lines.append(line.encode("utf-8"))

    def get(self):
        with self._lock:
            if self._lines:
                return self._lines.pop(0)
        return b""

class ArduinoSimulator:
    """
    Simple line-oriented simulator.
    Commands:
      HOME         -> after ~1s emits 'HOMED'
      MOVE {steps} -> after ~0.4s emits 'MOVED'
    """
    def __init__(self):
        self._buf = _FakeLineBuffer()
        self._pos = 0

    def _do_after(self, sec, line):
        def _worker():
            time.sleep(sec)
            self._buf.push(line)
        threading.Thread(target=_worker, daemon=True).start()

    def write(self, b):
        txt = b.decode("utf-8").strip()
        if txt == "HOME":
            self._do_after(1.0, "HOMED")
        elif txt.startswith("MOVE"):
            try:
                _, n = txt.split()
                self._pos += int(n)
            except Exception:
                pass
            self._do_after(0.4, "MOVED")
        else:
            self._buf.push("UNKNOWN")

    def readline(self):
        # poll quickly; GUI loop is already threaded
        time.sleep(0.05)
        return self._buf.get()

    @property
    def is_open(self):
        return True

    def close(self):
        pass
