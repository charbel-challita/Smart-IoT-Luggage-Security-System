import time
import json
import os
import csv
import sys
import select
from datetime import datetime
import RPi.GPIO as GPIO

from sensors.dht_sensor import DHTSensor
from sensors.mc38_sensor import MC38Sensor
from sensors.wifi_sensor import WiFiSensor
from sensors.adxl345_sensor import ADXL345Sensor

from actuators.led_alert import LEDAlert
from actuators.buzzer_alert import BuzzerAlert
from actuators.relay_fan import RelayFan

from ai.camera_security_ai import CameraSecurityAI


# =========================
# FILE CONFIGURATION
# =========================

LOGS_FOLDER = "logs"
CSV_LOG_FILE = os.path.join(LOGS_FOLDER, "events.csv")
JSON_STATUS_FILE = os.path.join(LOGS_FOLDER, "latest_status.json")

COMMANDS_FOLDER = "commands"
CONTROL_SETTINGS_FILE = os.path.join(COMMANDS_FOLDER, "control_settings.json")

CONFIG_FOLDER = "config"
THRESHOLDS_FILE = os.path.join(CONFIG_FOLDER, "thresholds.json")


# =========================
# TIMING CONFIGURATION
# =========================

DHT_READ_INTERVAL = 2.0
WIFI_READ_INTERVAL = 0.5
ACCEL_READ_INTERVAL = 0.1
JSON_SAVE_INTERVAL = 1.0
PRINT_INTERVAL = 1.0
MAIN_LOOP_DELAY = 0.05

SETTINGS_READ_INTERVAL = 0.5
THRESHOLDS_READ_INTERVAL = 1.0

WARNING_INTERVAL_SECONDS = 20
MAX_WARNING_COUNT = 3

IMPACT_COOLDOWN_SECONDS = 5


# =========================
# DEFAULT SETTINGS
# =========================

DEFAULT_CONTROL_SETTINGS = {
    "fan_mode": "AUTO",
    "buzzer_muted": False,
    "distance_alarm_enabled": True,
    "alert_acknowledged": False
}

DEFAULT_THRESHOLDS = {
    "optimal_temp": 25.0,
    "warning_temp": 28.0,
    "high_temp": 32.0
}


# =========================
# FILE SETUP FUNCTIONS
# =========================

def setup_logs():
    if not os.path.exists(LOGS_FOLDER):
        os.makedirs(LOGS_FOLDER)

    if not os.path.exists(CSV_LOG_FILE):
        with open(CSV_LOG_FILE, mode="w", newline="") as file:
            writer = csv.writer(file)
            writer.writerow([
                "timestamp",
                "event_type",
                "sensor",
                "value",
                "severity",
                "ai_decision"
            ])


def setup_dashboard_files():
    if not os.path.exists(COMMANDS_FOLDER):
        os.makedirs(COMMANDS_FOLDER)

    if not os.path.exists(CONFIG_FOLDER):
        os.makedirs(CONFIG_FOLDER)

    if not os.path.exists(CONTROL_SETTINGS_FILE):
        save_control_settings(DEFAULT_CONTROL_SETTINGS)

    if not os.path.exists(THRESHOLDS_FILE):
        save_thresholds(DEFAULT_THRESHOLDS)


def log_event(event_type, sensor, value, severity, ai_decision):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    with open(CSV_LOG_FILE, mode="a", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([
            timestamp,
            event_type,
            sensor,
            value,
            severity,
            ai_decision
        ])

    print("EVENT LOGGED:", event_type)


def save_json_status(status):
    with open(JSON_STATUS_FILE, mode="w") as file:
        json.dump(status, file, indent=4)


def safe_read_json(file_path, default_data):
    try:
        if not os.path.exists(file_path):
            return default_data.copy()

        with open(file_path, "r") as file:
            data = json.load(file)

        if not isinstance(data, dict):
            return default_data.copy()

        result = default_data.copy()
        result.update(data)

        return result

    except Exception:
        return default_data.copy()


def save_control_settings(settings):
    if not os.path.exists(COMMANDS_FOLDER):
        os.makedirs(COMMANDS_FOLDER)

    with open(CONTROL_SETTINGS_FILE, "w") as file:
        json.dump(settings, file, indent=4)


def read_control_settings():
    settings = safe_read_json(CONTROL_SETTINGS_FILE, DEFAULT_CONTROL_SETTINGS)

    fan_mode = str(settings.get("fan_mode", "AUTO")).upper()

    if fan_mode not in ["ON", "OFF", "AUTO"]:
        fan_mode = "AUTO"

    return {
        "fan_mode": fan_mode,
        "buzzer_muted": bool(settings.get("buzzer_muted", False)),
        "distance_alarm_enabled": bool(settings.get("distance_alarm_enabled", True)),
        "alert_acknowledged": bool(settings.get("alert_acknowledged", False))
    }


def validate_thresholds(thresholds):
    try:
        optimal_temp = float(thresholds["optimal_temp"])
        warning_temp = float(thresholds["warning_temp"])
        high_temp = float(thresholds["high_temp"])

        if optimal_temp < warning_temp < high_temp:
            return {
                "optimal_temp": optimal_temp,
                "warning_temp": warning_temp,
                "high_temp": high_temp
            }

        return DEFAULT_THRESHOLDS.copy()

    except Exception:
        return DEFAULT_THRESHOLDS.copy()


def save_thresholds(thresholds):
    if not os.path.exists(CONFIG_FOLDER):
        os.makedirs(CONFIG_FOLDER)

    thresholds = validate_thresholds(thresholds)

    with open(THRESHOLDS_FILE, "w") as file:
        json.dump(thresholds, file, indent=4)


def read_thresholds():
    thresholds = safe_read_json(THRESHOLDS_FILE, DEFAULT_THRESHOLDS)
    return validate_thresholds(thresholds)


# =========================
# AI DECISION FUNCTIONS
# =========================

def temperature_ai_decision(temperature, thresholds):
    optimal_temp = thresholds["optimal_temp"]
    warning_temp = thresholds["warning_temp"]
    high_temp = thresholds["high_temp"]

    if temperature is None:
        return {
            "ai_decision": "DHT_ERROR",
            "event_type": "DHT_ERROR",
            "severity": "LOW",
            "reason": "Invalid DHT reading."
        }

    if temperature >= high_temp:
        return {
            "ai_decision": "HIGH_TEMPERATURE",
            "event_type": "HIGH_TEMPERATURE",
            "severity": "HIGH",
            "reason": "Temperature reached the high threshold."
        }

    elif temperature >= warning_temp:
        return {
            "ai_decision": "TEMPERATURE_WARNING",
            "event_type": "TEMPERATURE_WARNING",
            "severity": "MEDIUM",
            "reason": "Temperature reached the warning threshold."
        }

    elif temperature <= optimal_temp:
        return {
            "ai_decision": "OPTIMAL_TEMPERATURE",
            "event_type": "OPTIMAL_TEMPERATURE",
            "severity": "LOW",
            "reason": "Temperature is back to optimal level."
        }

    else:
        return {
            "ai_decision": "SAFE_BUT_ABOVE_OPTIMAL",
            "event_type": "SAFE_BUT_ABOVE_OPTIMAL",
            "severity": "LOW",
            "reason": "Temperature is safe but still above optimal level."
        }


def distance_ai_decision(owner_distance, movement_trend):
    if owner_distance == "FAR":
        return {
            "ai_decision": "OWNER_FAR",
            "event_type": "OWNER_FAR",
            "severity": "MEDIUM",
            "reason": "Owner device is far from the luggage."
        }

    elif owner_distance == "MEDIUM":
        return {
            "ai_decision": "OWNER_MEDIUM_DISTANCE",
            "event_type": "OWNER_MEDIUM_DISTANCE",
            "severity": "LOW",
            "reason": "Owner device is at medium distance."
        }

    else:
        return {
            "ai_decision": "OWNER_NEAR",
            "event_type": "OWNER_NEAR",
            "severity": "LOW",
            "reason": "Owner device is near the luggage."
        }


def opening_ai_decision(mc38_status, owner_distance):
    if mc38_status == "OPENED" and owner_distance in ["MEDIUM", "FAR"]:
        return {
            "ai_decision": "SUSPICIOUS_OPENING_OWNER_NOT_NEAR",
            "event_type": "SUSPICIOUS_OPENING",
            "severity": "CRITICAL",
            "reason": "Luggage opened while owner is not near."
        }

    elif mc38_status == "OPENED" and owner_distance == "NEAR":
        return {
            "ai_decision": "NORMAL_OPENING_OWNER_NEAR",
            "event_type": "NORMAL_OPENING",
            "severity": "LOW",
            "reason": "Luggage opened while owner is near."
        }

    else:
        return {
            "ai_decision": "LUGGAGE_CLOSED",
            "event_type": "LUGGAGE_CLOSED",
            "severity": "LOW",
            "reason": "The luggage is closed."
        }


# =========================
# ACTUATOR MODE SELECTION
# =========================

def update_led_mode(alert_led, temp_ai):
    if temp_ai["ai_decision"] == "HIGH_TEMPERATURE":
        alert_led.set_mode("HIGH_TEMP")

    elif temp_ai["ai_decision"] == "TEMPERATURE_WARNING":
        alert_led.set_mode("TEMP_WARNING")

    else:
        alert_led.set_mode("OFF")


def update_buzzer_mode(buzzer, distance_ai, opening_ai, control_settings):
    """
    Dashboard-controlled buzzer logic.

    Rules:
    - Buzzer muted = no buzzer sound at all.
    - Distance beep OFF only disables owner medium/far beeping.
    - Suspicious opening still creates dashboard alert, logs, and camera capture.
    - Camera is not affected by buzzer settings.
    """

    buzzer_muted = control_settings["buzzer_muted"]
    distance_alarm_enabled = control_settings["distance_alarm_enabled"]
    alert_acknowledged = control_settings["alert_acknowledged"]

    # User selected silent mode
    if buzzer_muted:
        buzzer.set_mode("OFF")
        return

    # Suspicious opening has priority over distance beep
    if opening_ai["ai_decision"] == "SUSPICIOUS_OPENING_OWNER_NOT_NEAR":
        if alert_acknowledged:
            buzzer.set_mode("OFF")
        else:
            buzzer.set_mode("SUSPICIOUS_OPENING")
        return

    # Distance beep only if enabled
    if distance_alarm_enabled:
        if distance_ai["ai_decision"] == "OWNER_FAR":
            buzzer.set_mode("FAR_DISTANCE")
            return

        elif distance_ai["ai_decision"] == "OWNER_MEDIUM_DISTANCE":
            buzzer.set_mode("MEDIUM_DISTANCE")
            return

    buzzer.set_mode("OFF")


# =========================
# USER COMMANDS
# =========================

def read_user_command():
    if select.select([sys.stdin], [], [], 0)[0]:
        return sys.stdin.readline().strip().lower()

    return None


def apply_terminal_command(command, control_settings):
    """
    Keeps old PuTTY commands working,
    but also writes the result to control_settings.json.
    """

    if command == "fan on":
        control_settings["fan_mode"] = "ON"
        save_control_settings(control_settings)
        print("User command received: FAN ON") #MG

        log_event(
            event_type="USER_FAN_ON",
            sensor="USER_INPUT",
            value="fan on",
            severity="LOW",
            ai_decision="MANUAL_FAN_ON"
        )

    elif command == "fan off":
        control_settings["fan_mode"] = "OFF"
        save_control_settings(control_settings)
        print("User command received: FAN OFF") #MG

        log_event(
            event_type="USER_FAN_OFF",
            sensor="USER_INPUT",
            value="fan off",
            severity="LOW",
            ai_decision="MANUAL_FAN_OFF"
        )

    elif command == "fan auto":
        control_settings["fan_mode"] = "AUTO"
        save_control_settings(control_settings)
        print("User command received: FAN AUTO") #MG

        log_event(
            event_type="USER_FAN_AUTO",
            sensor="USER_INPUT",
            value="fan auto",
            severity="LOW",
            ai_decision="MANUAL_FAN_AUTO"
        )

    elif command == "mute buzzer":
        control_settings["buzzer_muted"] = True
        save_control_settings(control_settings)
        print("User command received: BUZZER MUTED") #MG

        log_event(
            event_type="BUZZER_MUTED",
            sensor="USER_INPUT",
            value="mute buzzer",
            severity="LOW",
            ai_decision="BUZZER_MUTED_BY_USER"
        )

    elif command == "unmute buzzer":
        control_settings["buzzer_muted"] = False
        save_control_settings(control_settings)
        print("User command received: BUZZER UNMUTED") #MG

        log_event(
            event_type="BUZZER_UNMUTED",
            sensor="USER_INPUT",
            value="unmute buzzer",
            severity="LOW",
            ai_decision="BUZZER_UNMUTED_BY_USER"
        )

    elif command == "ack alert":
        control_settings["alert_acknowledged"] = True
        save_control_settings(control_settings)
        print("User command received: ALERT ACKNOWLEDGED") #MG

        log_event(
            event_type="ALERT_ACKNOWLEDGED",
            sensor="USER_INPUT",
            value="ack alert",
            severity="LOW",
            ai_decision="ALERT_ACKNOWLEDGED_BY_USER"
        )

    elif command == "reset alert":
        control_settings["alert_acknowledged"] = False
        save_control_settings(control_settings)
        print("User command received: ALERT RESET")

        log_event(
            event_type="ALERT_RESET",
            sensor="USER_INPUT",
            value="reset alert",
            severity="LOW",
            ai_decision="ALERT_RESET_BY_USER"
        )

    return control_settings


# =========================
# FAN AI DECISION ENGINE
# =========================

def update_fan_ai(
    fan,
    temperature,
    previous_temperature,
    temp_ai,
    thresholds,
    owner_distance,
    movement_trend,
    luggage_status,
    fan_manual_mode,
    warning_state
):
    current_time = time.time()

    optimal_temp = thresholds["optimal_temp"]
    warning_temp = thresholds["warning_temp"]

    ai_decision = temp_ai["ai_decision"]

    owner_is_handling_luggage = (
        owner_distance == "NEAR"
        and luggage_status == "OPENED"
    )

    owner_is_approaching = (
        movement_trend == "MOVING_CLOSER"
        or owner_distance == "NEAR"
    )

    temperature_is_decreasing = False

    if (
        temperature is not None
        and previous_temperature is not None
        and temperature < previous_temperature
    ):
        temperature_is_decreasing = True

    if ai_decision == "DHT_ERROR":
        return {
            "fan_ai_state": "FAN_UNCHANGED_DHT_ERROR",
            "fan_reason": "DHT reading invalid. Fan state unchanged for safety.",
            "fan_manual_mode": fan_manual_mode,
            "warning_count": warning_state["count"],
            "temperature_is_decreasing": temperature_is_decreasing
        }

    # =========================
    # MANUAL FAN OVERRIDE FROM DASHBOARD
    # =========================
    # This must happen before the optimal-temperature check.
    # Otherwise, if the temperature is already optimal,
    # the AI immediately turns the fan OFF even when the user presses Fan ON.

    if fan_manual_mode == "ON":
        fan.fan_on()

        return {
            "fan_ai_state": "FAN_ON_MANUAL_DASHBOARD",
            "fan_reason": "User manually turned fan ON from dashboard.",
            "fan_manual_mode": fan_manual_mode,
            "warning_count": warning_state["count"],
            "temperature_is_decreasing": temperature_is_decreasing
        }

    if fan_manual_mode == "OFF":
        fan.fan_off()

        return {
            "fan_ai_state": "FAN_OFF_MANUAL_DASHBOARD",
            "fan_reason": "User manually turned fan OFF from dashboard.",
            "fan_manual_mode": fan_manual_mode,
            "warning_count": warning_state["count"],
            "temperature_is_decreasing": temperature_is_decreasing
        }

    if temperature is not None and temperature <= optimal_temp:
        was_on = fan.is_on

        fan.fan_off()

        warning_state["active"] = False
        warning_state["count"] = 0
        warning_state["last_warning_time"] = 0
        warning_state["auto_fan_started"] = False
        fan_manual_mode = "AUTO"

        if was_on:
            print("------------------------------------------")
            print("TEMPERATURE BACK TO OPTIMAL")
            print("Current temperature:", temperature, "°C")
            print("Fan turned OFF automatically.")
            print("------------------------------------------")

            log_event(
                event_type="FAN_TURNED_OFF_OPTIMAL_TEMP",
                sensor="DHT_RELAY",
                value=str(temperature) + " C",
                severity="LOW",
                ai_decision="TEMPERATURE_BACK_TO_OPTIMAL"
            )

        return {
            "fan_ai_state": "FAN_OFF_OPTIMAL_TEMPERATURE",
            "fan_reason": "Temperature reached optimal level. Fan is OFF.",
            "fan_manual_mode": fan_manual_mode,
            "warning_count": warning_state["count"],
            "temperature_is_decreasing": temperature_is_decreasing
        }

    if ai_decision == "HIGH_TEMPERATURE":
        if not fan.is_on:
            print("------------------------------------------")
            print("HIGH TEMPERATURE DETECTED")
            print("Current temperature:", temperature, "°C")
            print("Fan turned ON immediately.")
            print("------------------------------------------")

            log_event(
                event_type="FAN_TURNED_ON_HIGH_TEMPERATURE",
                sensor="DHT_RELAY",
                value=str(temperature) + " C",
                severity="HIGH",
                ai_decision="FAN_ON_HIGH_TEMPERATURE"
            )

        fan.fan_on()

        warning_state["active"] = True
        warning_state["auto_fan_started"] = True

        return {
            "fan_ai_state": "FAN_ON_HIGH_TEMPERATURE",
            "fan_reason": "Temperature reached high threshold. Fan remains ON until optimal temperature.",
            "fan_manual_mode": fan_manual_mode,
            "warning_count": warning_state["count"],
            "temperature_is_decreasing": temperature_is_decreasing
        }

    if ai_decision == "TEMPERATURE_WARNING":
        warning_state["active"] = True

        should_warn = False

        if warning_state["count"] == 0:
            should_warn = True

        elif current_time - warning_state["last_warning_time"] >= WARNING_INTERVAL_SECONDS:
            if warning_state["count"] < MAX_WARNING_COUNT:
                should_warn = True

        if should_warn:
            warning_state["count"] += 1
            warning_state["last_warning_time"] = current_time

            print("------------------------------------------")
            print("TEMPERATURE WARNING", warning_state["count"], "/", MAX_WARNING_COUNT)
            print("Current temperature:", temperature, "°C")
            print("Warning threshold:", warning_temp, "°C")
            print("Optimal threshold:", optimal_temp, "°C")
            print("Owner distance:", owner_distance)
            print("Movement trend:", movement_trend)
            print("Luggage status:", luggage_status)

            if owner_is_handling_luggage:
                print("Owner is near and luggage is opened.")
                print("Fan will NOT turn on automatically while owner is handling the luggage.")
                print("Type 'fan on' to turn fan ON.")
                print("Type 'fan off' to keep fan OFF.")
                print("Type 'fan auto' to return to automatic mode.")
            elif owner_is_approaching:
                print("Owner is near or moving closer.")
                print("Waiting before automatic fan activation.")
            else:
                print("Owner is not near.")
                print("Fan will turn ON automatically if warnings continue.")

            print("------------------------------------------")

            log_event(
                event_type="TEMPERATURE_WARNING_NOTICE",
                sensor="DHT",
                value=str(temperature) + " C",
                severity="MEDIUM",
                ai_decision="WARNING_" + str(warning_state["count"]) + "_OF_" + str(MAX_WARNING_COUNT)
            )

        if fan.is_on and temperature_is_decreasing:
            print("------------------------------------------")
            print("TEMPERATURE IS GETTING LOWER")
            print("Previous temperature:", previous_temperature, "°C")
            print("Current temperature:", temperature, "°C")
            print("Fan remains ON until optimal temperature:", optimal_temp, "°C")
            print("------------------------------------------")

        if fan_manual_mode == "ON":
            if not fan.is_on:
                print("------------------------------------------")
                print("Fan turned ON by user.")
                print("Current temperature:", temperature, "°C")
                print("Fan will stay ON until optimal temperature:", optimal_temp, "°C")
                print("------------------------------------------")

                log_event(
                    event_type="FAN_TURNED_ON_BY_USER",
                    sensor="USER_INPUT",
                    value=str(temperature) + " C",
                    severity="LOW",
                    ai_decision="MANUAL_FAN_ON"
                )

            fan.fan_on()

            return {
                "fan_ai_state": "FAN_ON_MANUAL",
                "fan_reason": "User manually turned fan ON. Fan stays ON until optimal temperature.",
                "fan_manual_mode": fan_manual_mode,
                "warning_count": warning_state["count"],
                "temperature_is_decreasing": temperature_is_decreasing
            }

        if fan_manual_mode == "OFF" and owner_is_handling_luggage:
            fan.fan_off()

            return {
                "fan_ai_state": "FAN_OFF_USER_HANDLING_LUGGAGE",
                "fan_reason": "Owner is near and luggage is opened. Fan kept OFF by user choice.",
                "fan_manual_mode": fan_manual_mode,
                "warning_count": warning_state["count"],
                "temperature_is_decreasing": temperature_is_decreasing
            }

        if owner_is_handling_luggage and fan_manual_mode == "AUTO":
            fan.fan_off()

            return {
                "fan_ai_state": "WAITING_OWNER_CHOICE",
                "fan_reason": "Owner is near and opened luggage. Waiting for user command.",
                "fan_manual_mode": fan_manual_mode,
                "warning_count": warning_state["count"],
                "temperature_is_decreasing": temperature_is_decreasing
            }

        if warning_state["count"] >= MAX_WARNING_COUNT:
            if not fan.is_on:
                print("------------------------------------------")
                print("Fan turned ON automatically after repeated warnings.")
                print("Current temperature:", temperature, "°C")
                print("Fan will stay ON until optimal temperature:", optimal_temp, "°C")
                print("------------------------------------------")

                log_event(
                    event_type="FAN_TURNED_ON_AFTER_WARNINGS",
                    sensor="DHT_RELAY",
                    value=str(temperature) + " C",
                    severity="MEDIUM",
                    ai_decision="FAN_ON_AFTER_WARNINGS"
                )

            fan.fan_on()
            warning_state["auto_fan_started"] = True

            return {
                "fan_ai_state": "FAN_ON_AFTER_WARNINGS",
                "fan_reason": "User did not act after repeated warnings. Fan ON until optimal temperature.",
                "fan_manual_mode": fan_manual_mode,
                "warning_count": warning_state["count"],
                "temperature_is_decreasing": temperature_is_decreasing
            }

        fan.fan_off()

        return {
            "fan_ai_state": "WARNING_WAITING_BEFORE_AUTO_FAN",
            "fan_reason": "Temperature is at warning level. Waiting before automatic fan activation.",
            "fan_manual_mode": fan_manual_mode,
            "warning_count": warning_state["count"],
            "temperature_is_decreasing": temperature_is_decreasing
        }

    if ai_decision == "SAFE_BUT_ABOVE_OPTIMAL":
        if fan.is_on:
            fan.fan_on()

            return {
                "fan_ai_state": "FAN_STAYS_ON_UNTIL_OPTIMAL",
                "fan_reason": "Temperature is below warning but above optimal. Fan stays ON until optimal.",
                "fan_manual_mode": fan_manual_mode,
                "warning_count": warning_state["count"],
                "temperature_is_decreasing": temperature_is_decreasing
            }

        return {
            "fan_ai_state": "FAN_OFF_SAFE_ABOVE_OPTIMAL",
            "fan_reason": "Temperature is safe but above optimal. Fan remains OFF.",
            "fan_manual_mode": fan_manual_mode,
            "warning_count": warning_state["count"],
            "temperature_is_decreasing": temperature_is_decreasing
        }

    return {
        "fan_ai_state": "FAN_UNCHANGED",
        "fan_reason": "No fan condition matched.",
        "fan_manual_mode": fan_manual_mode,
        "warning_count": warning_state["count"],
        "temperature_is_decreasing": temperature_is_decreasing
    }


# =========================
# MAIN PROGRAM
# =========================

def main():
    setup_logs()
    setup_dashboard_files()

    thresholds = read_thresholds()
    control_settings = read_control_settings()

    log_event(
        event_type="TEMPERATURE_THRESHOLDS_LOADED",
        sensor="CONFIG_FILE",
        value=(
            "Optimal: " + str(thresholds["optimal_temp"]) + " C, "
            + "Warning: " + str(thresholds["warning_temp"]) + " C, "
            + "High: " + str(thresholds["high_temp"]) + " C"
        ),
        severity="LOW",
        ai_decision="THRESHOLDS_LOADED_FROM_JSON"
    )

    # Sensors
    dht = DHTSensor(pin=4)
    mc38 = MC38Sensor(pin=17)
    wifi = WiFiSensor(interface="wlan0")
    accelerometer = ADXL345Sensor()

    # Actuators
    alert_led = LEDAlert(pin=27)
    buzzer = BuzzerAlert(pin=23)
    fan = RelayFan(pin=22)

    # Camera AI
    camera_ai = CameraSecurityAI(camera_index=0)
    camera_status = camera_ai.get_status()

    print("Smart Luggage Security System")
    print("Dashboard control mode enabled")
    print("------------------------------------------")
    print("Reading user controls from:")
    print(CONTROL_SETTINGS_FILE)
    print("Reading temperature thresholds from:")
    print(THRESHOLDS_FILE)
    print("------------------------------------------")
    print("Terminal commands still available:")
    print("fan on / fan off / fan auto")
    print("mute buzzer / unmute buzzer")
    print("ack alert / reset alert")
    print("------------------------------------------")

    # Cached sensor values
    temperature = None
    previous_temperature = None
    humidity = None

    owner_distance = "NEAR"
    movement_trend = "STABLE"
    wifi_signal_strength = None

    luggage_status = "CLOSED"
    mc38_raw_value = 0

    accel_x = 0
    accel_y = 0
    accel_z = 0
    accel_magnitude = 0
    impact_ai = {
        "event_type": "NORMAL_MOVEMENT",
        "severity": "LOW",
        "ai_decision": "SAFE",
        "reason": "Normal acceleration."
    }

    temp_ai = temperature_ai_decision(temperature, thresholds)
    distance_ai = distance_ai_decision(owner_distance, movement_trend)
    opening_ai = opening_ai_decision(luggage_status, owner_distance)

    fan_manual_mode = control_settings["fan_mode"]

    warning_state = {
        "active": False,
        "count": 0,
        "last_warning_time": 0,
        "auto_fan_started": False
    }

    fan_result = {
        "fan_ai_state": "FAN_OFF_SAFE",
        "fan_reason": "Fan is off.",
        "fan_manual_mode": fan_manual_mode,
        "warning_count": 0,
        "temperature_is_decreasing": False
    }

    # Timers
    last_dht_read_time = 0
    last_wifi_read_time = 0
    last_accel_read_time = 0
    last_impact_log_time = 0
    last_json_save_time = 0
    last_print_time = 0
    last_settings_read_time = 0
    last_thresholds_read_time = 0

    # Logging state
    last_mc38_status = None
    last_temp_event = None
    last_distance = None
    last_opening_ai = None
    last_fan_ai_state = None
    last_thresholds_signature = None
    last_control_signature = None

    try:
        while True:
            current_time = time.time()
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # =========================
            # READ DASHBOARD SETTINGS
            # =========================

            if current_time - last_settings_read_time >= SETTINGS_READ_INTERVAL:
                control_settings = read_control_settings()
                fan_manual_mode = control_settings["fan_mode"]

                control_signature = json.dumps(control_settings, sort_keys=True)

                if control_signature != last_control_signature:
                    log_event(
                        event_type="CONTROL_SETTINGS_UPDATED",
                        sensor="DASHBOARD_CONFIG",
                        value=control_signature,
                        severity="LOW",
                        ai_decision="USER_SETTINGS_APPLIED"
                    )

                    last_control_signature = control_signature

                last_settings_read_time = current_time

            # =========================
            # READ THRESHOLDS
            # =========================

            if current_time - last_thresholds_read_time >= THRESHOLDS_READ_INTERVAL:
                thresholds = read_thresholds()

                thresholds_signature = json.dumps(thresholds, sort_keys=True)

                if thresholds_signature != last_thresholds_signature:
                    log_event(
                        event_type="TEMPERATURE_THRESHOLDS_UPDATED",
                        sensor="DASHBOARD_CONFIG",
                        value=thresholds_signature,
                        severity="LOW",
                        ai_decision="THRESHOLDS_APPLIED"
                    )

                    last_thresholds_signature = thresholds_signature

                last_thresholds_read_time = current_time

            # =========================
            # READ TERMINAL COMMAND
            # =========================

            command = read_user_command()

            if command is not None:
                control_settings = apply_terminal_command(command, control_settings)
                fan_manual_mode = control_settings["fan_mode"]

            # =========================
            # FAST MC38 READ
            # =========================

            mc38_data = mc38.read()
            luggage_status = mc38_data["status"]
            mc38_raw_value = mc38_data["raw_value"]

            # =========================
            # DHT READ
            # =========================

            if current_time - last_dht_read_time >= DHT_READ_INTERVAL:
                dht_data = dht.read()

                if dht_data["valid"]:
                    previous_temperature = temperature
                    temperature = dht_data["temperature"]
                    humidity = dht_data["humidity"]
                else:
                    previous_temperature = temperature
                    temperature = None
                    humidity = None

                temp_ai = temperature_ai_decision(temperature, thresholds)
                last_dht_read_time = current_time

            # =========================
            # WIFI READ
            # =========================

            if current_time - last_wifi_read_time >= WIFI_READ_INTERVAL:
                wifi_data = wifi.classify_distance()

                owner_distance = wifi_data["distance"]
                movement_trend = wifi_data["movement_trend"]
                wifi_signal_strength = wifi_data["signal_strength"]

                distance_ai = distance_ai_decision(owner_distance, movement_trend)
                last_wifi_read_time = current_time

            # =========================
            # ADXL345 READ
            # =========================

            if current_time - last_accel_read_time >= ACCEL_READ_INTERVAL:
                accel_data = accelerometer.read()

                accel_x = accel_data["x"]
                accel_y = accel_data["y"]
                accel_z = accel_data["z"]
                accel_magnitude = accel_data["magnitude"]

                impact_ai = accelerometer.classify_impact(accel_magnitude)

                if impact_ai["ai_decision"] in ["HARD_IMPACT", "SEVERE_IMPACT"]:
                    if current_time - last_impact_log_time >= IMPACT_COOLDOWN_SECONDS:
                        print("------------------------------------------")
                        print("IMPACT DETECTED")
                        print("Impact:", impact_ai["ai_decision"])
                        print("Magnitude:", accel_magnitude, "g")
                        print("Reason:", impact_ai["reason"])
                        print("------------------------------------------")

                        log_event(
                            event_type=impact_ai["event_type"],
                            sensor="ADXL345",
                            value=str(accel_magnitude) + " g",
                            severity=impact_ai["severity"],
                            ai_decision=impact_ai["ai_decision"]
                        )

                        last_impact_log_time = current_time

                last_accel_read_time = current_time

            # =========================
            # OPENING AI
            # =========================

            opening_ai = opening_ai_decision(luggage_status, owner_distance)

            suspicious_opening_active = (
                opening_ai["ai_decision"] == "SUSPICIOUS_OPENING_OWNER_NOT_NEAR"
            )

            # Camera remains active for suspicious opening in all cases
            camera_ai.update(suspicious_opening_active)
            camera_status = camera_ai.get_status()

            # =========================
            # ACTUATORS
            # =========================

            update_led_mode(alert_led, temp_ai)

            update_buzzer_mode(
                buzzer=buzzer,
                distance_ai=distance_ai,
                opening_ai=opening_ai,
                control_settings=control_settings
            )

            fan_result = update_fan_ai(
                fan=fan,
                temperature=temperature,
                previous_temperature=previous_temperature,
                temp_ai=temp_ai,
                thresholds=thresholds,
                owner_distance=owner_distance,
                movement_trend=movement_trend,
                luggage_status=luggage_status,
                fan_manual_mode=fan_manual_mode,
                warning_state=warning_state
            )

            fan_manual_mode = fan_result["fan_manual_mode"]

            if fan_manual_mode != control_settings["fan_mode"]:
                control_settings["fan_mode"] = fan_manual_mode
                save_control_settings(control_settings)

            alert_led.update()
            buzzer.update()

            # =========================
            # CAMERA EVENT LOGGING
            # =========================

            camera_events = camera_ai.pop_events()

            for camera_event in camera_events:
                log_event(
                    event_type=camera_event["event_type"],
                    sensor=camera_event["sensor"],
                    value=camera_event["value"],
                    severity=camera_event["severity"],
                    ai_decision=camera_event["ai_decision"]
                )

            # =========================
            # SAVE JSON STATUS
            # =========================

            if current_time - last_json_save_time >= JSON_SAVE_INTERVAL:
                status = {
                    "timestamp": timestamp,

                    "temperature": temperature,
                    "previous_temperature": previous_temperature,
                    "humidity": humidity,

                    "optimal_temperature_threshold": thresholds["optimal_temp"],
                    "warning_temperature_threshold": thresholds["warning_temp"],
                    "high_temperature_threshold": thresholds["high_temp"],

                    "control_fan_mode": control_settings["fan_mode"],
                    "buzzer_muted": control_settings["buzzer_muted"],
                    "distance_alarm_enabled": control_settings["distance_alarm_enabled"],
                    "alert_acknowledged": control_settings["alert_acknowledged"],

                    "luggage_status": luggage_status,
                    "mc38_raw_value": mc38_raw_value,

                    "owner_distance": owner_distance,
                    "wifi_signal_strength": wifi_signal_strength,
                    "movement_trend": movement_trend,

                    "acceleration_x": accel_x,
                    "acceleration_y": accel_y,
                    "acceleration_z": accel_z,
                    "acceleration_magnitude": accel_magnitude,
                    "impact_ai_decision": impact_ai["ai_decision"],
                    "impact_reason": impact_ai["reason"],

                    "temperature_ai_decision": temp_ai["ai_decision"],
                    "distance_ai_decision": distance_ai["ai_decision"],
                    "opening_ai_decision": opening_ai["ai_decision"],

                    "suspicious_opening_active": suspicious_opening_active,

                    "camera_active": camera_status["camera_active"],
                    "camera_state": camera_status["camera_state"],
                    "camera_detector_type": camera_status["detector_type"],
                    "face_detected": camera_status["face_detected"],
                    "total_faces_detected": camera_status["total_faces_detected"],
                    "total_camera_images_saved": camera_status["total_images_saved"],
                    "last_camera_image": camera_status["last_saved_image"],
                    "last_face_image": camera_status["last_face_image"],

                    "fan_ai_state": fan_result["fan_ai_state"],
                    "fan_reason": fan_result["fan_reason"],
                    "fan_manual_mode": fan_result["fan_manual_mode"],
                    "fan_is_on": fan.is_on,
                    "temperature_is_decreasing": fan_result["temperature_is_decreasing"],
                    "warning_count": fan_result["warning_count"],

                    "led_mode": alert_led.mode,
                    "buzzer_mode": buzzer.mode
                }

                save_json_status(status)
                last_json_save_time = current_time

            # =========================
            # PRINT STATUS
            # =========================

            if current_time - last_print_time >= PRINT_INTERVAL:
                print("Time:", timestamp)
                print("Temperature:", temperature, "°C")
                print("Previous Temperature:", previous_temperature, "°C")
                print("Humidity:", humidity, "%")
                print("Optimal Threshold:", thresholds["optimal_temp"], "°C")
                print("Warning Threshold:", thresholds["warning_temp"], "°C")
                print("High Threshold:", thresholds["high_temp"], "°C")
                print("Temperature AI:", temp_ai["ai_decision"])

                print("Fan Control Mode:", control_settings["fan_mode"])
                print("Buzzer Muted:", control_settings["buzzer_muted"])
                print("Distance Alarm Enabled:", control_settings["distance_alarm_enabled"])
                print("Alert Acknowledged:", control_settings["alert_acknowledged"])

                print("Luggage Status:", luggage_status)
                print("Opening AI:", opening_ai["ai_decision"])
                print("Suspicious Opening Active:", suspicious_opening_active)

                print("Owner Distance:", owner_distance)
                print("Wi-Fi Signal:", wifi_signal_strength, "dBm")
                print("Movement Trend:", movement_trend)
                print("Distance AI:", distance_ai["ai_decision"])

                print("Acceleration X:", accel_x, "g")
                print("Acceleration Y:", accel_y, "g")
                print("Acceleration Z:", accel_z, "g")
                print("Magnitude:", accel_magnitude, "g")
                print("Impact AI:", impact_ai["ai_decision"])

                print("Camera Active:", camera_status["camera_active"])
                print("Camera State:", camera_status["camera_state"])
                print("Camera Detector:", camera_status["detector_type"])
                print("Face Detected:", camera_status["face_detected"])
                print("Total Faces Detected:", camera_status["total_faces_detected"])
                print("Last Camera Image:", camera_status["last_saved_image"])
                print("Last Face Image:", camera_status["last_face_image"])

                print("LED Mode:", alert_led.mode)
                print("Buzzer Mode:", buzzer.mode)

                print("Fan State:", "ON" if fan.is_on else "OFF")
                print("Fan AI:", fan_result["fan_ai_state"])
                print("Fan Reason:", fan_result["fan_reason"])
                print("Fan Manual Mode:", fan_manual_mode)
                print("Temperature Decreasing:", fan_result["temperature_is_decreasing"])
                print("Warning Count:", warning_state["count"], "/", MAX_WARNING_COUNT)
                print("------------------------------------------")

                last_print_time = current_time

            # =========================
            # LOG TEMPERATURE EVENTS
            # =========================

            if temp_ai["ai_decision"] not in [
                "OPTIMAL_TEMPERATURE",
                "SAFE_BUT_ABOVE_OPTIMAL",
                "DHT_ERROR"
            ]:
                if temp_ai["ai_decision"] != last_temp_event:
                    log_event(
                        event_type=temp_ai["event_type"],
                        sensor="DHT",
                        value=str(temperature) + " C, " + str(humidity) + " %",
                        severity=temp_ai["severity"],
                        ai_decision=temp_ai["ai_decision"]
                    )

                    last_temp_event = temp_ai["ai_decision"]

            if temp_ai["ai_decision"] == "OPTIMAL_TEMPERATURE":
                if last_temp_event != "OPTIMAL_TEMPERATURE":
                    log_event(
                        event_type="TEMPERATURE_BACK_TO_OPTIMAL",
                        sensor="DHT",
                        value=str(temperature) + " C",
                        severity="LOW",
                        ai_decision="OPTIMAL_TEMPERATURE"
                    )

                    last_temp_event = "OPTIMAL_TEMPERATURE"

            # =========================
            # LOG LUGGAGE STATUS CHANGES
            # =========================

            if luggage_status != last_mc38_status:
                log_event(
                    event_type=opening_ai["event_type"],
                    sensor="MC38",
                    value=luggage_status,
                    severity=opening_ai["severity"],
                    ai_decision=opening_ai["ai_decision"]
                )

                last_mc38_status = luggage_status

            # =========================
            # LOG SUSPICIOUS OPENING
            # =========================

            if opening_ai["ai_decision"] != last_opening_ai:
                if opening_ai["ai_decision"] == "SUSPICIOUS_OPENING_OWNER_NOT_NEAR":
                    log_event(
                        event_type="SUSPICIOUS_OPENING_ALERT",
                        sensor="MC38_WIFI_CAMERA",
                        value="Luggage opened while owner is " + owner_distance,
                        severity="CRITICAL",
                        ai_decision=opening_ai["ai_decision"]
                    )

                last_opening_ai = opening_ai["ai_decision"]

            # =========================
            # LOG OWNER DISTANCE CHANGES
            # =========================

            if owner_distance != last_distance:
                log_event(
                    event_type=distance_ai["event_type"],
                    sensor="WiFi",
                    value=str(wifi_signal_strength) + " dBm, " + owner_distance,
                    severity=distance_ai["severity"],
                    ai_decision=distance_ai["ai_decision"]
                )

                last_distance = owner_distance

            # =========================
            # LOG FAN AI CHANGES
            # =========================

            if fan_result["fan_ai_state"] != last_fan_ai_state:
                log_event(
                    event_type="FAN_AI_STATE_CHANGED",
                    sensor="DHT_RELAY",
                    value=fan_result["fan_reason"],
                    severity="MEDIUM" if fan.is_on else "LOW",
                    ai_decision=fan_result["fan_ai_state"]
                )

                last_fan_ai_state = fan_result["fan_ai_state"]

            time.sleep(MAIN_LOOP_DELAY)

    except KeyboardInterrupt:
        print("\nStopping program...")

    finally:
        alert_led.cleanup()
        buzzer.cleanup()
        fan.cleanup()
        camera_ai.cleanup()
        GPIO.cleanup()


main()
