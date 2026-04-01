import machine
import utime
import dht


STATION_ID = "PICO1"   

PIN_DHT = 16
PIN_LED = 14

UART_ID = 0
UART_BAUD = 9600
UART_TX = 0
UART_RX = 1

MIN_MEAS_GAP_MS = 800   
MAX_BUF = 256           


uart = machine.UART(
    UART_ID,
    UART_BAUD,
    tx=machine.Pin(UART_TX),
    rx=machine.Pin(UART_RX)
)

led = machine.Pin(PIN_LED, machine.Pin.OUT)
sensor = dht.DHT11(machine.Pin(PIN_DHT))

last_meas_ms = 0



def blink(n=1, on=60, off=60):
    for _ in range(n):
        led.value(1)
        utime.sleep_ms(on)
        led.value(0)
        utime.sleep_ms(off)


def checksum_xor_ascii(s: str) -> int:
    c = 0
    for ch in s:
        c ^= ord(ch)
    return c & 0xFF


def build_data_frame(sid: str, seq: int, t: float, h: float) -> str:
    base = "DT:{};SEQ:{};T:{:.1f};H:{:.1f}".format(sid, seq, t, h)
    cs = checksum_xor_ascii(base)
    return "{};CS:{:02X}\n".format(base, cs)


def parse_token(line: str):
    
    try:
        line = line.strip()
        if not line.startswith("TK:"):
            return None

        sid = None
        seq = None

        for p in line.split(";"):
            p = p.strip()
            if p.startswith("TK:"):
                sid = p[3:].strip()
            elif p.startswith("SEQ:"):
                seq = int(p[4:].strip())

        if not sid or seq is None:
            return None

        return sid, seq
    except:
        return None


class LineReader:
    def __init__(self, uart):
        self.uart = uart
        self.buf = bytearray()

    def poll_line(self):
        n = self.uart.any()
        if n:
            data = self.uart.read(n)
            if data:
                self.buf.extend(data)

                
                if len(self.buf) > MAX_BUF:
                    self.buf = bytearray()
                    return None

        i = self.buf.find(b"\n")
        if i == -1:
            return None

        raw = bytes(self.buf[:i+1])
        self.buf = self.buf[i+1:]

        try:
            return raw.decode("utf-8", "ignore").strip()
        except:
            return None


def measure_dht11():
    for _ in range(3):
        try:
            sensor.measure()
            return True, float(sensor.temperature()), float(sensor.humidity())
        except OSError:
            utime.sleep_ms(200)
    return False, 0.0, 0.0



print("STACJA start:", STATION_ID)
blink(2, 80, 80)


try:
    sensor.measure()
    utime.sleep_ms(300)
except:
    pass

lr = LineReader(uart)


while True:
    line = lr.poll_line()

    if line:
        tok = parse_token(line)

        if tok:
            sid, seq = tok

            if sid == STATION_ID:
                now = utime.ticks_ms()

                if utime.ticks_diff(now, last_meas_ms) < MIN_MEAS_GAP_MS:
                    utime.sleep_ms(5)
                    continue

                last_meas_ms = now

                blink(1, 30, 0)

                ok, t, h = measure_dht11()

                frame = build_data_frame(
                    STATION_ID,
                    seq,
                    t if ok else 0.0,
                    h if ok else 0.0
                )

                uart.write(frame)
                print("TX:", frame.strip())

    utime.sleep_ms(5)


