import RPi.GPIO as GPIO


class RelayFan:
    """
    Relay-controlled fan module.

    Wiring:
    Relay SIG  -> Raspberry Pi GPIO22 / physical pin 15
    Relay VCC  -> Raspberry Pi 5V
    Relay GND  -> Raspberry Pi GND

    Fan power side:
    Battery + -> relay screw 1
    relay screw 2 -> fan red wire
    fan black wire -> battery -
    """

    def __init__(self, pin=22):
        GPIO.setwarnings(False)
        GPIO.setmode(GPIO.BCM)

        self.pin = pin
        self.is_on = False

        GPIO.setup(self.pin, GPIO.OUT)

        # Relay OFF at startup
        GPIO.output(self.pin, GPIO.LOW)

    def fan_on(self):
        GPIO.output(self.pin, GPIO.HIGH)
        self.is_on = True

    def fan_off(self):
        GPIO.output(self.pin, GPIO.LOW)
        self.is_on = False

    def set_fan(self, state):
        if state:
            self.fan_on()
        else:
            self.fan_off()

    def cleanup(self):
        self.fan_off()