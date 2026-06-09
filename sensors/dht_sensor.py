import RPi.GPIO as GPIO
import dht11


class DHTSensor:
    """
    DHT temperature and humidity sensor module.

    Wiring:
    DHT VCC  -> Raspberry Pi 3.3V
    DHT DATA -> Raspberry Pi physical pin 7 = GPIO4
    DHT GND  -> Raspberry Pi GND
    """

    def __init__(self, pin=4):
        GPIO.setwarnings(False)
        GPIO.setmode(GPIO.BCM)

        self.pin = pin
        self.sensor = dht11.DHT11(pin=self.pin)

    def read(self):
        """
        Reads temperature and humidity from the DHT sensor.

        Returns a dictionary:
        {
            "valid": True/False,
            "temperature": value,
            "humidity": value,
            "error_code": error
        }
        """

        result = self.sensor.read()

        if result.is_valid():
            return {
                "valid": True,
                "temperature": float(result.temperature),
                "humidity": float(result.humidity),
                "error_code": None
            }

        return {
            "valid": False,
            "temperature": None,
            "humidity": None,
            "error_code": result.error_code
        }