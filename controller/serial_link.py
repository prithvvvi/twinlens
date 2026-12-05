"""The USB serial link to the Uno, plus a stand-in that uses the Python signal model.

Both have the same three things: start(), send(line) and an on_line callback
that gets every line the Uno (or the model) prints.
"""

import glob
import threading
import time

import serial

from sim.signal_model import SignalModel

PORT_PATTERNS = ["/dev/cu.usbmodem*", "/dev/cu.usbserial*", "/dev/cu.wchusbserial*",
                 "/dev/ttyACM*", "/dev/ttyUSB*"]


def find_port():
    for pattern in PORT_PATTERNS:
        ports = sorted(glob.glob(pattern))
        if ports:
            return ports[0]
    return None


class SerialLink:
    def __init__(self, on_line, port=None, baud=115200):
        self.on_line = on_line
        self.port = port
        self.baud = baud
        self.ser = None
        self.lock = threading.Lock()
        self.connected = False

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _open(self):
        port = self.port or find_port()
        if not port:
            raise serial.SerialException("no Arduino found (is the USB cable in?)")
        ser = serial.Serial(port, self.baud, timeout=0.1)
        time.sleep(2.0)  # opening the port restarts the Uno, give it time to boot
        ser.reset_input_buffer()
        print(f"[serial] connected to {port}")
        return ser

    def _run(self):
        while True:
            try:
                with self.lock:
                    self.ser = self._open()
                    self.connected = True
                buffer = b""
                while True:
                    chunk = self.ser.read(64)
                    if chunk:
                        buffer += chunk
                        while b"\n" in buffer:
                            raw, buffer = buffer.split(b"\n", 1)
                            line = raw.decode("ascii", errors="replace").strip()
                            if line:
                                self.on_line(line)
            except (serial.SerialException, OSError) as e:
                self.connected = False
                print(f"[serial] {e}. Retrying in 2 s.")
                with self.lock:
                    if self.ser:
                        try:
                            self.ser.close()
                        except Exception:
                            pass
                    self.ser = None
                time.sleep(2.0)

    def send(self, line):
        with self.lock:
            if not self.ser:
                return False
            try:
                self.ser.write((line + "\n").encode("ascii"))
                return True
            except (serial.SerialException, OSError):
                return False


class ModelLink:
    """Pretends to be the Uno, using sim/signal_model.py. For testing without hardware."""

    def __init__(self, on_line):
        self.on_line = on_line
        self.model = SignalModel(now=time.time())
        self.lock = threading.Lock()
        self.connected = True

    def start(self):
        self.on_line("HELLO,TWINLENS,MODEL")
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        while True:
            with self.lock:
                lines = self.model.tick(time.time())
            for line in lines:
                self.on_line(line)
            time.sleep(0.02)

    def send(self, line):
        with self.lock:
            replies = self.model.handle(line, time.time())
        for r in replies:
            self.on_line(r)
        return True
