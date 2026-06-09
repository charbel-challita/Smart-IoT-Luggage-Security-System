import RPi.GPIO as GPIO


class MC38Sensor:
    """
    MC-38 magnetic open/close sensor module.

    Wiring:
    MC38 wire 1 -> Raspberry Pi physical pin 11 = GPIO17
    MC38 wire 2 -> Raspberry Pi GND

    We use the Raspberry Pi internal pull-up resistor.

    Logic:
    Magnet close  -> GPIO reads LOW  -> CLOSED
    Magnet away   -> GPIO reads HIGH -> OPENED
    """

    def __init__(self, pin=17):
        GPIO.setwarnings(False)
        GPIO.setmode(GPIO.BCM)

        self.pin = pin

        # Internal pull-up:
        # When switch is closed, GPIO is connected to GND -> LOW
        # When switch is open, GPIO is pulled HIGH
        GPIO.setup(self.pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)

    def read(self):
        """
        Reads the magnetic sensor state.

        Returns:
        {
            "is_open": True/False,
            "status": "OPENED" / "CLOSED",
            "raw_value": 1/0
        }
        """

        value = GPIO.input(self.pin)

        if value == GPIO.HIGH:
            return {
                "is_open": True,
                "status": "OPENED",
                "raw_value": value
            }

        else:
            return {
                "is_open": False,
                "status": "CLOSED",
                "raw_value": value
            }