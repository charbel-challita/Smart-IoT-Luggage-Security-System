import subprocess
import re


class WiFiSensor:
    """
    Wi-Fi signal strength sensor.

    The Raspberry Pi checks the Wi-Fi RSSI signal strength.
    It does not calculate exact distance.
    It classifies the owner's phone/hotspot as:
    NEAR, MEDIUM, or FAR.
    """

    def __init__(self, interface="wlan0"):
        self.interface = interface
        self.previous_signal = None

    def get_signal_strength(self):
        """
        Reads Wi-Fi signal strength using iwconfig.

        Example RSSI values:
        -40 dBm = strong signal
        -65 dBm = medium signal
        -80 dBm = weak signal
        """

        try:
            output = subprocess.check_output(
                ["iwconfig", self.interface],
                stderr=subprocess.STDOUT
            ).decode("utf-8")

            match = re.search(r"Signal level=(-?\d+)", output)

            if match:
                return int(match.group(1))

            return None

        except Exception:
            return None

    def classify_distance(self):
        signal = self.get_signal_strength()

        if signal is None:
            return {
                "signal_strength": None,
                "distance": "FAR",
                "movement_trend": "UNKNOWN",
                "status": "No Wi-Fi signal detected. Owner may be far."
            }

        if signal >= -55:
            distance = "NEAR"
            status = "Strong Wi-Fi signal. Owner is near."

        elif signal >= -70:
            distance = "MEDIUM"
            status = "Medium Wi-Fi signal. Owner is at medium distance."

        else:
            distance = "FAR"
            status = "Weak Wi-Fi signal. Owner may be far."

        movement_trend = "STABLE"

        if self.previous_signal is not None:
            difference = signal - self.previous_signal

            if difference >= 5:
                movement_trend = "MOVING_CLOSER"
            elif difference <= -5:
                movement_trend = "MOVING_AWAY"

        self.previous_signal = signal

        return {
            "signal_strength": signal,
            "distance": distance,
            "movement_trend": movement_trend,
            "status": status
        }