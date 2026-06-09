import RPi.GPIO as GPIO
import time


class LEDAlert:
    """
    Non-blocking LED alert module.

    Wiring:
    Raspberry Pi physical pin 13 = GPIO27 -> resistor -> LED long leg
    LED short leg -> GND

    Modes:
    OFF
    TEMP_WARNING -> slow blink
    HIGH_TEMP    -> fast blink
    """

    def __init__(self, pin=27):
        GPIO.setwarnings(False)
        GPIO.setmode(GPIO.BCM)

        self.pin = pin
        GPIO.setup(self.pin, GPIO.OUT)
        GPIO.output(self.pin, GPIO.LOW)

        self.mode = "OFF"
        self.last_toggle_time = time.time()
        self.is_on = False

    def set_mode(self, mode):
        """
        Changes LED mode without blocking the main program.
        """

        if mode != self.mode:
            self.mode = mode
            self.last_toggle_time = time.time()
            self.is_on = False
            GPIO.output(self.pin, GPIO.LOW)

    def led_on(self):
        GPIO.output(self.pin, GPIO.HIGH)
        self.is_on = True

    def led_off(self):
        GPIO.output(self.pin, GPIO.LOW)
        self.is_on = False

    def update(self):
        """
        Must be called repeatedly inside main loop.
        It updates the LED without blocking sensor reading.
        """

        current_time = time.time()

        if self.mode == "OFF":
            self.led_off()
            return

        if self.mode == "TEMP_WARNING":
            on_time = 0.5
            off_time = 0.5

        elif self.mode == "HIGH_TEMP":
            on_time = 0.12
            off_time = 0.12

        else:
            self.led_off()
            return

        if self.is_on:
            if current_time - self.last_toggle_time >= on_time:
                self.led_off()
                self.last_toggle_time = current_time
        else:
            if current_time - self.last_toggle_time >= off_time:
                self.led_on()
                self.last_toggle_time = current_time

    def cleanup(self):
        self.led_off()