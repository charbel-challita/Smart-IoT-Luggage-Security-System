import RPi.GPIO as GPIO
import time


class BuzzerAlert:
    """
    Non-blocking buzzer module.

    Wiring:
    Buzzer VCC -> Raspberry Pi 3.3V
    Buzzer IO  -> Raspberry Pi physical pin 16 = GPIO23
    Buzzer GND -> Raspberry Pi GND

    Modes:
    OFF
    MEDIUM_DISTANCE  -> slow beep pattern
    FAR_DISTANCE     -> fast beep pattern
    SUSPICIOUS_OPENING -> continuous beep
    """

    def __init__(self, pin=23):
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
        Changes buzzer mode without blocking the main program.
        """

        if mode != self.mode:
            self.mode = mode
            self.last_toggle_time = time.time()
            self.is_on = False
            GPIO.output(self.pin, GPIO.LOW)

    def buzzer_on(self):
        GPIO.output(self.pin, GPIO.HIGH)
        self.is_on = True

    def buzzer_off(self):
        GPIO.output(self.pin, GPIO.LOW)
        self.is_on = False

    def update(self):
        """
        Must be called repeatedly inside main loop.
        It updates the buzzer without using blocking sleep.
        """

        current_time = time.time()

        if self.mode == "OFF":
            self.buzzer_off()
            return

        if self.mode == "SUSPICIOUS_OPENING":
            # Continuous beep
            self.buzzer_on()
            return

        if self.mode == "MEDIUM_DISTANCE":
            on_time = 0.15
            off_time = 0.12

        elif self.mode == "FAR_DISTANCE":
            on_time = 0.08
            off_time = 0.04

        else:
            self.buzzer_off()
            return

        if self.is_on:
            if current_time - self.last_toggle_time >= on_time:
                self.buzzer_off()
                self.last_toggle_time = current_time
        else:
            if current_time - self.last_toggle_time >= off_time:
                self.buzzer_on()
                self.last_toggle_time = current_time

    def cleanup(self):
        self.buzzer_off()