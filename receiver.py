#!/usr/bin/env python3
import time
import os
import sys
import serial
import RPi.GPIO as GPIO

SERIAL_PORT = "/dev/serial0"
SERIAL_BAUD = 9600

STATIONS = ["PICO1","PICO2"] 

TOKEN_INTERVAL_SEC = 1 
RESPONSE_TIMEOUT_SEC = 0.8

TEMP_LIMIT = 28.0
HUM_LIMIT = 70.0
STALE_SEC = 10

LED_PIN = 17      
BUZZER_PIN = 18   

BUZZER_ACTIVE_LOW = True  


RESTART_EVERY_GOOD = 100      
MAX_CONSEC_NO_RESP = 200      


def restart_program():
    try:
        GPIO.cleanup()
    except:
        pass
    time.sleep(0.2)
    os.execv(sys.executable, [sys.executable] + sys.argv)

def gpio_init():
    GPIO.setwarnings(False)
    GPIO.setmode(GPIO.BCM)
    GPIO.setup(LED_PIN, GPIO.OUT)
    GPIO.setup(BUZZER_PIN, GPIO.OUT)
    GPIO.output(LED_PIN, GPIO.LOW)
    
    if BUZZER_ACTIVE_LOW:
        GPIO.output(BUZZER_PIN, GPIO.HIGH)
    else:
        GPIO.output(BUZZER_PIN, GPIO.LOW)

def blink_led():
    GPIO.output(LED_PIN, GPIO.HIGH)
    time.sleep(0.04)
    GPIO.output(LED_PIN, GPIO.LOW)

def set_buzzer(on: bool):
    if BUZZER_ACTIVE_LOW:
        GPIO.output(BUZZER_PIN, GPIO.LOW if on else GPIO.HIGH)
    else:
        GPIO.output(BUZZER_PIN, GPIO.HIGH if on else GPIO.LOW)

def checksum_xor_ascii(s: str) -> int:
    c = 0
    for ch in s:
        c ^= ord(ch)
    return c & 0xFF

def build_token_frame(station_id: str, seq: int) -> bytes:
    return f"TK:{station_id};SEQ:{seq}\n".encode()

def in_alarm(temp: float, hum: float) -> bool:
    return (temp > TEMP_LIMIT) or (hum > HUM_LIMIT)

def parse_data_line(line: str):
    
    try:
        line = line.strip()
        if not line.startswith("DT:"):
            return None
        if ";CS:" not in line:
            return None

        base, cs_part = line.split(";CS:", 1)
        cs_part = cs_part.strip()
        if len(cs_part) < 2:
            return None

        cs_recv = int(cs_part[:2], 16)
        cs_calc = checksum_xor_ascii(base)
        if cs_recv != cs_calc:
            return None

        sid = None
        seq = None
        temp = None
        hum = None

        for p in base.split(";"):
            p = p.strip()
            if p.startswith("DT:"):
                sid = p[3:].strip()
            elif p.startswith("SEQ:"):
                seq = int(p[4:].strip())
            elif p.startswith("T:"):
                temp = float(p[2:].strip())
            elif p.startswith("H:"):
                hum = float(p[2:].strip())

        if not sid or seq is None or temp is None or hum is None:
            return None

        return sid, seq, temp, hum
    except:
        return None

class LineReader:
    
    def __init__(self, ser: serial.Serial, max_buf: int = 2048):
        self.ser = ser
        self.buf = bytearray()
        self.max_buf = max_buf

    def poll_line(self):
        data = self.ser.read(256)  
        if data:
            self.buf.extend(data)
            if len(self.buf) > self.max_buf:
                self.buf.clear()
                return None

        i = self.buf.find(b"\n")
        if i == -1:
            return None

        raw = self.buf[:i+1]
        
        del self.buf[:i+1]

        return raw.decode(errors="ignore").strip()

def any_alarm_fresh(last_by_station) -> bool:
    now = int(time.time())
    for d in last_by_station.values():
        if (now - d["ts"] <= STALE_SEC) and d["alarm"]:
            return True
    return False

def main():
    gpio_init()

    ser = serial.Serial(SERIAL_PORT, SERIAL_BAUD, timeout=0)
    try:
        ser.reset_input_buffer()
    except:
        pass

    lr = LineReader(ser, max_buf=2048)

    last_by_station = {}
    seq = 1
    idx = 0

    good_count = 0
    consec_no_resp = 0

    print("CENTRALA start.")
    print("Stacje:", STATIONS)
    print("Restart po poprawnych pomiarach:", RESTART_EVERY_GOOD)
    print("--------------------------------------------------")

    try:
        while True:
            target = STATIONS[idx]
            idx = (idx + 1) % len(STATIONS)

            token = build_token_frame(target, seq)
            ser.write(token)

            t0 = time.time()
            got = False

            while (time.time() - t0) < RESPONSE_TIMEOUT_SEC:
                line = lr.poll_line()
                if not line:
                    time.sleep(0.01)
                    continue

                parsed = parse_data_line(line)
                if not parsed:
                    continue

                sid, rseq, temp, hum = parsed
                if sid == target and rseq == seq:
                    alarm = in_alarm(temp, hum)
                    last_by_station[sid] = {
                        "temp": temp,
                        "hum": hum,
                        "ts": int(time.time()),
                        "alarm": alarm,
                        "seq": rseq
                    }

                    blink_led()
                    got = True

                    good_count += 1
                    consec_no_resp = 0

                    print(
                        f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] "
                        f"OK#{good_count} "
                        f"ID:{sid} SEQ:{rseq} "
                        f"T:{temp:.1f}C H:{hum:.1f}% "
                        f"ALARM:{'TAK' if alarm else 'NIE'}"
                    )
                    break

            if not got:
                consec_no_resp += 1
                print(
                    f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] "
                    f"ID:{target} BRAK ODPOWIEDZI (seria {consec_no_resp})"
                )

            set_buzzer(any_alarm_fresh(last_by_station))

            
            if good_count >= RESTART_EVERY_GOOD:
                print(f"*** AUTORESTART: osiągnięto {good_count} poprawnych pomiarów ***")
                try:
                    set_buzzer(False)
                except:
                    pass
                try:
                    ser.close()
                except:
                    pass
                time.sleep(0.5)
                restart_program()

            if consec_no_resp >= MAX_CONSEC_NO_RESP:
                print(f"*** AUTORESTART: {consec_no_resp} kolejnych BRAK ODPOWIEDZI ***")
                try:
                    set_buzzer(False)
                except:
                    pass
                try:
                    ser.close()
                except:
                    pass
                time.sleep(0.5)
                restart_program()
            

            seq += 1

            dt = time.time() - t0
            if dt < TOKEN_INTERVAL_SEC:
                time.sleep(TOKEN_INTERVAL_SEC - dt)

    except KeyboardInterrupt:
        print("Zamykanie...")

    finally:
        try:
            set_buzzer(False)
            ser.close()
        except:
            pass
        GPIO.cleanup()

if __name__ == "__main__":
    main()

