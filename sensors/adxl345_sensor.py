import smbus
import math
import time


class ADXL345Sensor:
    """
    ADXL345 accelerometer module.

    Wiring:
    VCC -> 3.3V
    GND -> GND
    SDA -> Raspberry Pi physical pin 3 / GPIO2 SDA
    SCL -> Raspberry Pi physical pin 5 / GPIO3 SCL
    CS  -> 3.3V
    SDO -> GND

    I2C address:
    SDO -> GND gives address 0x53.
    """

    def __init__(self, bus_number=1, address=0x53):
        self.bus = smbus.SMBus(bus_number)
        self.address = address

        # Put ADXL345 in measurement mode
        self.bus.write_byte_data(self.address, 0x2D, 0x08)

        # Full resolution + +/-16g range
        self.bus.write_byte_data(self.address, 0x31, 0x0B)

        time.sleep(0.1)

    def read_raw_data(self, register):
        low = self.bus.read_byte_data(self.address, register)
        high = self.bus.read_byte_data(self.address, register + 1)

        value = (high << 8) | low

        if value > 32767:
            value -= 65536

        return value

    def read(self):
        raw_x = self.read_raw_data(0x32)
        raw_y = self.read_raw_data(0x34)
        raw_z = self.read_raw_data(0x36)

        # Full resolution scale factor: approx 0.004g per LSB
        x = raw_x * 0.004
        y = raw_y * 0.004
        z = raw_z * 0.004

        magnitude = math.sqrt((x * x) + (y * y) + (z * z))

        return {
            "x": round(x, 3),
            "y": round(y, 3),
            "z": round(z, 3),
            "magnitude": round(magnitude, 3)
        }

    def classify_impact(self, magnitude):
        """
        Normal still luggage is around 1g.
        Normal movement is ignored.
        Hard impact starts around 1.4g.
        Severe impact starts around 1.6g.
        """

        if magnitude >= 1.6:
            return {
                "event_type": "SEVERE_IMPACT",
                "severity": "CRITICAL",
                "ai_decision": "SEVERE_IMPACT",
                "reason": "Severe impact detected. Possible luggage damage."
            }

        elif magnitude >= 1.4:
            return {
                "event_type": "HARD_IMPACT",
                "severity": "HIGH",
                "ai_decision": "HARD_IMPACT",
                "reason": "Hard impact detected."
            }

        elif magnitude >= 1.2:
            return {
                "event_type": "STRONG_MOVEMENT",
                "severity": "LOW",
                "ai_decision": "MOVEMENT_ONLY",
                "reason": "Strong movement detected but ignored because it is not damage-level impact."
            }

        else:
            return {
                "event_type": "NORMAL_MOVEMENT",
                "severity": "LOW",
                "ai_decision": "SAFE",
                "reason": "Normal acceleration."
            }