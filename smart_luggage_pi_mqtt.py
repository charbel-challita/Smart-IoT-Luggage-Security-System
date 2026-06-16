import time
import json
import os
import csv
import base64
from datetime import datetime

import RPi.GPIO as GPIO
import paho.mqtt.client as mqtt

from sensors.dht_sensor import DHTSensor
from sensors.mc38_sensor import MC38Sensor
from sensors.wifi_sensor import WiFiSensor
from sensors.adxl345_sensor import ADXL345Sensor

from actuators.led_alert import LEDAlert
from actuators.buzzer_alert import BuzzerAlert
from actuators.relay_fan import RelayFan

from ai.camera_security_ai import CameraSecurityAI


# =========================
# MQTT CONFIG
# =========================

BROKER = "broker.hivemq.com"
PORT = 1883

PROJECT_ID = "smart_luggage_gaelle_2026"

TOPIC_STATUS = PROJECT_ID + "/status"
TOPIC_EVENT = PROJECT_ID + "/event"
TOPIC_COMMAND = PROJECT_ID + "/command"
TOPIC_THRESHOLDS = PROJECT_ID + "/thresholds"
TOPIC_FACE_IMAGE = PROJECT_ID + "/camera/face_image"
TOPIC_EVIDENCE_IMAGE = PROJECT_ID + "/camera/evidence_image"

CLIENT_ID = "raspberry_pi_smart_luggage"


# =========================
# FILE CONFIG
# =========================

LOGS_FOLDER = "logs"
CSV_LOG_FILE = os.path.join(LOGS_FOLDER, "events.csv")

CAPTURES_FOLDER = "captures"
EVIDENCE_FOLDER = os.path.join(CAPTURES_FOLDER, "evidence")
FACES_FOLDER = os.path.join(CAPTURES_FOLDER, "faces")


# =========================
# TIMING CONFIG
# =========================

DHT_READ_INTERVAL = 2.0
WIFI_READ_INTERVAL = 0.5
ACCEL_READ_INTERVAL = 0.1
STATUS_PUBLISH_INTERVAL = 1.0
MAIN_LOOP_DELAY = 0.05

WARNING_INTERVAL_SECONDS = 20
MAX_WARNING_COUNT = 3
IMPACT_COOLDOWN_SECONDS = 5


# =========================
# DEFAULT USER SETTINGS
# =========================

thresholds = {
    "optimal_temp": 25.0,
    "warning_temp": 28.0,
    "high_temp": 32.0
}

alarm_enabled = True

warning_state = {
    "active": False,
    "count": 0,
    "last_warning_time": 0,
    "auto_fan_started": False
}


# =========================
# RUNTIME STATE
# =========================

latest_status = {}
last_face_image_sent = None
last_evidence_image_sent = None


# =========================
# LOGGING
# =========================

def setup_folders():
    os.makedirs(LOGS_FOLDER, exist_ok=True)
    os.makedirs(EVIDENCE_FOLDER, exist_ok=True)
    os.makedirs(FACES_FOLDER, exist_ok=True)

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


def log_event(client, event_type, sensor, value, severity, ai_decision):
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    row = [
        timestamp,
        event_type,
        sensor,
        value,
        severity,
        ai_decision
    ]

    with open(CSV_LOG_FILE, mode="a", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(row)

    event_payload = {
        "timestamp": timestamp,
        "event_type": event_type,
        "sensor": sensor,
        "value": value,
        "severity": severity,
        "ai_decision": ai_decision
    }

    client.publish(TOPIC_EVENT, json.dumps(event_payload), qos=0, retain=False)

    print("EVENT:", event_type, "|", ai_decision)


# =========================
# MQTT CALLBACKS
# =========================

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("Connected to MQTT broker.")
        client.subscribe(TOPIC_COMMAND)
        client.subscribe(TOPIC_THRESHOLDS)

        client.publish(
            TOPIC_EVENT,
            json.dumps({
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "event_type": "MQTT_CONNECTED",
                "sensor": "MQTT",
                "value": "Raspberry Pi connected to broker",
                "severity": "LOW",
                "ai_decision": "MQTT_CONNECTION_OK"
            }),
            retain=False
        )
    else:
        print("MQTT connection failed. Code:", rc)


def on_message(client, userdata, msg):
    global thresholds
    global alarm_enabled
    global warning_state

    try:
        payload = json.loads(msg.payload.decode())

        if msg.topic == TOPIC_THRESHOLDS:
            optimal = float(payload.get("optimal_temp"))
            warning = float(payload.get("warning_temp"))
            high = float(payload.get("high_temp"))

            if optimal < warning < high:
                thresholds = {
                    "optimal_temp": optimal,
                    "warning_temp": warning,
                    "high_temp": high
                }

                warning_state["active"] = False
                warning_state["count"] = 0
                warning_state["last_warning_time"] = 0
                warning_state["auto_fan_started"] = False

                print("Thresholds updated:", thresholds)

                client.publish(
                    TOPIC_EVENT,
                    json.dumps({
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "event_type": "THRESHOLDS_UPDATED",
                        "sensor": "MQTT_DASHBOARD",
                        "value": str(thresholds),
                        "severity": "LOW",
                        "ai_decision": "USER_THRESHOLDS_APPLIED"
                    }),
                    retain=False
                )

            else:
                client.publish(
                    TOPIC_EVENT,
                    json.dumps({
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "event_type": "INVALID_THRESHOLDS",
                        "sensor": "MQTT_DASHBOARD",
                        "value": str(payload),
                        "severity": "MEDIUM",
                        "ai_decision": "THRESHOLDS_REJECTED"
                    }),
                    retain=False
                )

        elif msg.topic == TOPIC_COMMAND:
            command = payload.get("command")

            if command == "ENABLE_ALARM":
                alarm_enabled = True

                client.publish(
                    TOPIC_EVENT,
                    json.dumps({
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "event_type": "ALARM_ENABLED",
                        "sensor": "MQTT_DASHBOARD",
                        "value": "Alarm enabled by user",
                        "severity": "LOW",
                        "ai_decision": "BUZZER_ALLOWED"
                    }),
                    retain=False
                )

            elif command == "DISABLE_ALARM":
                alarm_enabled = False

                client.publish(
                    TOPIC_EVENT,
                    json.dumps({
                        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "event_type": "ALARM_DISABLED",
                        "sensor": "MQTT_DASHBOARD",
                        "value": "Alarm disabled by user",
                        "severity": "LOW",
                        "ai_decision": "BUZZER_MUTED"
                    }),
                    retain=False
                )

    except Exception as error:
        print("MQTT message error:", error)


# =========================
# AI FUNCTIONS
# =========================

def temperature_ai_decision(temperature):
    if temperature is None:
        return {
            "ai_decision": "DHT_ERROR",
            "event_type": "DHT_ERROR",
            "severity": "LOW",
            "message": "Temperature sensor reading is invalid."
        }

    if temperature >= thresholds["high_temp"]:
        return {
            "ai_decision": "HIGH_TEMPERATURE",
            "event_type": "HIGH_TEMPERATURE",
            "severity": "HIGH",
            "message": "Temperature reached high level."
        }

    if temperature >= thresholds["warning_temp"]:
        return {
            "ai_decision": "TEMPERATURE_WARNING",
            "event_type": "TEMPERATURE_WARNING",
            "severity": "MEDIUM",
            "message": "Temperature reached warning level."
        }

    if temperature <= thresholds["optimal_temp"]:
        return {
            "ai_decision": "OPTIMAL_TEMPERATURE",
            "event_type": "OPTIMAL_TEMPERATURE",
            "severity": "LOW",
            "message": "Temperature is optimal."
        }

    return {
        "ai_decision": "SAFE_BUT_ABOVE_OPTIMAL",
        "event_type": "SAFE_BUT_ABOVE_OPTIMAL",
        "severity": "LOW",
        "message": "Temperature is safe but above optimal."
    }


def distance_ai_decision(owner_distance):
    if owner_distance == "FAR":
        return {
            "ai_decision": "OWNER_FAR",
            "event_type": "OWNER_FAR",
            "severity": "MEDIUM",
            "message": "Owner is far from luggage."
        }

    if owner_distance == "MEDIUM":
        return {
            "ai_decision": "OWNER_MEDIUM_DISTANCE",
            "event_type": "OWNER_MEDIUM_DISTANCE",
            "severity": "LOW",
            "message": "Owner is at medium distance."
        }

    return {
        "ai_decision": "OWNER_NEAR",
        "event_type": "OWNER_NEAR",
        "severity": "LOW",
        "message": "Owner is near luggage."
    }


def opening_ai_decision(luggage_status, owner_distance):
    if luggage_status == "OPENED" and owner_distance in ["MEDIUM", "FAR"]:
        return {
            "ai_decision": "SUSPICIOUS_OPENING_OWNER_NOT_NEAR",
            "event_type": "SUSPICIOUS_OPENING",
            "severity": "CRITICAL",
            "message": "Luggage opened while owner is not near."
        }

    if luggage_status == "OPENED" and owner_distance == "NEAR":
        return {
            "ai_decision": "NORMAL_OPENING_OWNER_NEAR",
            "event_type": "NORMAL_OPENING",
            "severity": "LOW",
            "message": "Luggage opened while owner is near."
        }

    return {
        "ai_decision": "LUGGAGE_CLOSED",
        "event_type": "LUGGAGE_CLOSED",
        "severity": "LOW",
        "message": "Luggage is closed."
    }


# =========================
# ACTUATOR LOGIC
# =========================

def update_led_mode(alert_led, temp_ai):
    if temp_ai["ai_decision"] == "HIGH_TEMPERATURE":
        alert_led.set_mode("HIGH_TEMP")
    elif temp_ai["ai_decision"] == "TEMPERATURE_WARNING":
        alert_led.set_mode("TEMP_WARNING")
    else:
        alert_led.set_mode("OFF")


def update_buzzer_mode(buzzer, owner_distance, luggage_status):
    """
    Alarm disabled:
        buzzer always OFF.

    Alarm enabled:
        near + closed = OFF
        near + open = OFF
        medium/far + closed = distance beep
        medium/far + open = suspicious opening beep
    """

    if not alarm_enabled:
        buzzer.set_mode("OFF")
        return "OFF"

    if owner_distance == "NEAR":
        buzzer.set_mode("OFF")
        return "OFF"

    if owner_distance == "MEDIUM" and luggage_status == "CLOSED":
        buzzer.set_mode("MEDIUM_DISTANCE")
        return "BUZZING_MEDIUM_DISTANCE"

    if owner_distance == "FAR" and luggage_status == "CLOSED":
        buzzer.set_mode("FAR_DISTANCE")
        return "BUZZING_FAR_DISTANCE"

    if owner_distance in ["MEDIUM", "FAR"] and luggage_status == "OPENED":
        buzzer.set_mode("SUSPICIOUS_OPENING")
        return "BUZZING_SUSPICIOUS_OPENING"

    buzzer.set_mode("OFF")
    return "OFF"


def update_fan_ai(client, fan, temperature, previous_temperature, temp_ai):
    current_time = time.time()

    temperature_is_decreasing = False

    if (
        temperature is not None
        and previous_temperature is not None
        and temperature < previous_temperature
    ):
        temperature_is_decreasing = True

    if temp_ai["ai_decision"] == "DHT_ERROR":
        return {
            "fan_ai_state": "FAN_UNCHANGED_DHT_ERROR",
            "fan_reason": "DHT reading invalid.",
            "warning_count": warning_state["count"],
            "temperature_is_decreasing": temperature_is_decreasing
        }

    if temperature is not None and temperature <= thresholds["optimal_temp"]:
        was_on = fan.is_on
        fan.fan_off()

        warning_state["active"] = False
        warning_state["count"] = 0
        warning_state["last_warning_time"] = 0
        warning_state["auto_fan_started"] = False

        if was_on:
            log_event(
                client,
                "FAN_TURNED_OFF_OPTIMAL_TEMP",
                "DHT_RELAY",
                str(temperature) + " C",
                "LOW",
                "TEMPERATURE_BACK_TO_OPTIMAL"
            )

        return {
            "fan_ai_state": "FAN_OFF_OPTIMAL_TEMPERATURE",
            "fan_reason": "Temperature is optimal. Fan is OFF.",
            "warning_count": warning_state["count"],
            "temperature_is_decreasing": temperature_is_decreasing
        }

    if temp_ai["ai_decision"] == "HIGH_TEMPERATURE":
        if not fan.is_on:
            log_event(
                client,
                "FAN_TURNED_ON_HIGH_TEMPERATURE",
                "DHT_RELAY",
                str(temperature) + " C",
                "HIGH",
                "FAN_ON_HIGH_TEMPERATURE"
            )

        fan.fan_on()

        warning_state["active"] = True
        warning_state["auto_fan_started"] = True

        return {
            "fan_ai_state": "FAN_ON_HIGH_TEMPERATURE",
            "fan_reason": "High temperature detected. Fan turned ON automatically.",
            "warning_count": warning_state["count"],
            "temperature_is_decreasing": temperature_is_decreasing
        }

    if temp_ai["ai_decision"] == "TEMPERATURE_WARNING":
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

            log_event(
                client,
                "TEMPERATURE_WARNING_NOTICE",
                "DHT",
                str(temperature) + " C",
                "MEDIUM",
                "WARNING_" + str(warning_state["count"]) + "_OF_" + str(MAX_WARNING_COUNT)
            )

        if warning_state["count"] >= MAX_WARNING_COUNT:
            if not fan.is_on:
                log_event(
                    client,
                    "FAN_TURNED_ON_AFTER_WARNINGS",
                    "DHT_RELAY",
                    str(temperature) + " C",
                    "MEDIUM",
                    "FAN_ON_AFTER_WARNINGS"
                )

            fan.fan_on()

            return {
                "fan_ai_state": "FAN_ON_AFTER_WARNINGS",
                "fan_reason": "Repeated warnings reached. Fan turned ON automatically.",
                "warning_count": warning_state["count"],
                "temperature_is_decreasing": temperature_is_decreasing
            }

        fan.fan_off()

        return {
            "fan_ai_state": "WARNING_WAITING_BEFORE_AUTO_FAN",
            "fan_reason": "Temperature warning active. Waiting before fan activation.",
            "warning_count": warning_state["count"],
            "temperature_is_decreasing": temperature_is_decreasing
        }

    if temp_ai["ai_decision"] == "SAFE_BUT_ABOVE_OPTIMAL":
        if fan.is_on:
            return {
                "fan_ai_state": "FAN_STAYS_ON_UNTIL_OPTIMAL",
                "fan_reason": "Fan remains ON until optimal temperature.",
                "warning_count": warning_state["count"],
                "temperature_is_decreasing": temperature_is_decreasing
            }

        return {
            "fan_ai_state": "FAN_OFF_SAFE_ABOVE_OPTIMAL",
            "fan_reason": "Temperature is safe but above optimal. Fan is OFF.",
            "warning_count": warning_state["count"],
            "temperature_is_decreasing": temperature_is_decreasing
        }

    return {
        "fan_ai_state": "FAN_UNCHANGED",
        "fan_reason": "No fan condition matched.",
        "warning_count": warning_state["count"],
        "temperature_is_decreasing": temperature_is_decreasing
    }


# =========================
# IMAGE MQTT
# =========================

def publish_image_if_new(client, image_path, image_type):
    """
    Publishes latest face/evidence image to MQTT as base64.

    image_type:
        "face"
        "evidence"
    """

    global last_face_image_sent
    global last_evidence_image_sent

    if image_path is None:
        return

    if not os.path.exists(image_path):
        return

    if image_type == "face":
        if image_path == last_face_image_sent:
            return
        topic = TOPIC_FACE_IMAGE

    elif image_type == "evidence":
        if image_path == last_evidence_image_sent:
            return
        topic = TOPIC_EVIDENCE_IMAGE

    else:
        return

    try:
        with open(image_path, "rb") as image_file:
            encoded = base64.b64encode(image_file.read()).decode("utf-8")

        payload = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "filename": os.path.basename(image_path),
            "image_type": image_type,
            "image_base64": encoded
        }

        client.publish(topic, json.dumps(payload), qos=0, retain=True)

        if image_type == "face":
            last_face_image_sent = image_path
            print("Published face image:", image_path)

        elif image_type == "evidence":
            last_evidence_image_sent = image_path
            print("Published evidence image:", image_path)

    except Exception as error:
        print("Could not publish", image_type, "image:", error)


# =========================
# MAIN
# =========================

def main():
    setup_folders()

    # MQTT
    client = mqtt.Client(client_id=CLIENT_ID)
    client.on_connect = on_connect
    client.on_message = on_message

    print("Connecting to MQTT broker...")
    client.connect(BROKER, PORT, 60)
    client.loop_start()

    # Sensors
    dht = DHTSensor(pin=4)
    mc38 = MC38Sensor(pin=17)
    wifi = WiFiSensor(interface="wlan0")
    accelerometer = ADXL345Sensor()

    # Actuators
    alert_led = LEDAlert(pin=27)
    buzzer = BuzzerAlert(pin=23)
    fan = RelayFan(pin=22)

    # Camera
    camera_ai = CameraSecurityAI(camera_index=0)
    camera_status = camera_ai.get_status()

    print("Smart Luggage MQTT System Running")
    print("Broker:", BROKER)
    print("Project ID:", PROJECT_ID)
    print("------------------------------------------")

    # Cached values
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

    temp_ai = temperature_ai_decision(temperature)
    distance_ai = distance_ai_decision(owner_distance)
    opening_ai = opening_ai_decision(luggage_status, owner_distance)

    fan_result = {
        "fan_ai_state": "FAN_OFF_SAFE",
        "fan_reason": "Fan is off.",
        "warning_count": 0,
        "temperature_is_decreasing": False
    }

    buzzer_sound_status = "OFF"

    # Timers
    last_dht_read_time = 0
    last_wifi_read_time = 0
    last_accel_read_time = 0
    last_status_publish_time = 0
    last_impact_log_time = 0

    # Last logs
    last_temp_event = None
    last_distance_event = None
    last_opening_event = None
    last_luggage_status = None
    last_fan_ai_state = None

    try:
        while True:
            current_time = time.time()
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            # MC38 fast read
            mc38_data = mc38.read()
            luggage_status = mc38_data["status"]
            mc38_raw_value = mc38_data["raw_value"]

            # DHT read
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

                temp_ai = temperature_ai_decision(temperature)
                last_dht_read_time = current_time

            # Wi-Fi read
            if current_time - last_wifi_read_time >= WIFI_READ_INTERVAL:
                wifi_data = wifi.classify_distance()

                owner_distance = wifi_data["distance"]
                movement_trend = wifi_data["movement_trend"]
                wifi_signal_strength = wifi_data["signal_strength"]

                distance_ai = distance_ai_decision(owner_distance)
                last_wifi_read_time = current_time

            # Accelerometer read
            if current_time - last_accel_read_time >= ACCEL_READ_INTERVAL:
                accel_data = accelerometer.read()

                accel_x = accel_data["x"]
                accel_y = accel_data["y"]
                accel_z = accel_data["z"]
                accel_magnitude = accel_data["magnitude"]

                impact_ai = accelerometer.classify_impact(accel_magnitude)

                if impact_ai["ai_decision"] in ["HARD_IMPACT", "SEVERE_IMPACT"]:
                    if current_time - last_impact_log_time >= IMPACT_COOLDOWN_SECONDS:
                        log_event(
                            client,
                            impact_ai["event_type"],
                            "ADXL345",
                            str(accel_magnitude) + " g",
                            impact_ai["severity"],
                            impact_ai["ai_decision"]
                        )

                        last_impact_log_time = current_time

                last_accel_read_time = current_time

            # Opening AI
            opening_ai = opening_ai_decision(luggage_status, owner_distance)

            suspicious_opening_active = (
                opening_ai["ai_decision"] == "SUSPICIOUS_OPENING_OWNER_NOT_NEAR"
            )

            # Camera logic
            camera_ai.update(suspicious_opening_active)
            camera_status = camera_ai.get_status()

            publish_image_if_new(client, camera_status["last_face_image"], "face")
            publish_image_if_new(client, camera_status["last_saved_image"], "evidence")

            # Actuators
            update_led_mode(alert_led, temp_ai)

            buzzer_sound_status = update_buzzer_mode(
                buzzer,
                owner_distance,
                luggage_status
            )

            fan_result = update_fan_ai(
                client,
                fan,
                temperature,
                previous_temperature,
                temp_ai
            )

            alert_led.update()
            buzzer.update()

            # Camera events
            camera_events = camera_ai.pop_events()

            for camera_event in camera_events:
                log_event(
                    client,
                    camera_event["event_type"],
                    camera_event["sensor"],
                    camera_event["value"],
                    camera_event["severity"],
                    camera_event["ai_decision"]
                )

            # Event logs
            if temp_ai["ai_decision"] not in [
                "OPTIMAL_TEMPERATURE",
                "SAFE_BUT_ABOVE_OPTIMAL",
                "DHT_ERROR"
            ]:
                if temp_ai["ai_decision"] != last_temp_event:
                    log_event(
                        client,
                        temp_ai["event_type"],
                        "DHT",
                        str(temperature) + " C",
                        temp_ai["severity"],
                        temp_ai["ai_decision"]
                    )
                    last_temp_event = temp_ai["ai_decision"]

            if luggage_status != last_luggage_status:
                log_event(
                    client,
                    opening_ai["event_type"],
                    "MC38",
                    luggage_status,
                    opening_ai["severity"],
                    opening_ai["ai_decision"]
                )
                last_luggage_status = luggage_status

            if opening_ai["ai_decision"] != last_opening_event:
                if opening_ai["ai_decision"] == "SUSPICIOUS_OPENING_OWNER_NOT_NEAR":
                    log_event(
                        client,
                        "SUSPICIOUS_OPENING_ALERT",
                        "MC38_WIFI_CAMERA",
                        "Luggage opened while owner is " + owner_distance,
                        "CRITICAL",
                        "CAMERA_ACTIVE_DURING_SUSPICIOUS_OPENING"
                    )

                last_opening_event = opening_ai["ai_decision"]

            if owner_distance != last_distance_event:
                log_event(
                    client,
                    distance_ai["event_type"],
                    "WiFi",
                    str(wifi_signal_strength) + " dBm, " + owner_distance,
                    distance_ai["severity"],
                    distance_ai["ai_decision"]
                )
                last_distance_event = owner_distance

            if fan_result["fan_ai_state"] != last_fan_ai_state:
                log_event(
                    client,
                    "FAN_AI_STATE_CHANGED",
                    "DHT_RELAY",
                    fan_result["fan_reason"],
                    "MEDIUM" if fan.is_on else "LOW",
                    fan_result["fan_ai_state"]
                )
                last_fan_ai_state = fan_result["fan_ai_state"]

            # Publish status
            if current_time - last_status_publish_time >= STATUS_PUBLISH_INTERVAL:
                face_message = "No face detected. Check evidence images."

                if camera_status["face_detected"]:
                    face_message = "Face detected. Latest face image is shown."

                status = {
                    "timestamp": timestamp,

                    "temperature": temperature,
                    "previous_temperature": previous_temperature,
                    "humidity": humidity,

                    "optimal_temp": thresholds["optimal_temp"],
                    "warning_temp": thresholds["warning_temp"],
                    "high_temp": thresholds["high_temp"],

                    "temperature_ai_decision": temp_ai["ai_decision"],
                    "temperature_message": temp_ai["message"],

                    "fan_is_on": fan.is_on,
                    "fan_ai_state": fan_result["fan_ai_state"],
                    "fan_reason": fan_result["fan_reason"],
                    "temperature_is_decreasing": fan_result["temperature_is_decreasing"],
                    "warning_count": fan_result["warning_count"],
                    "max_warning_count": MAX_WARNING_COUNT,

                    "alarm_enabled": alarm_enabled,
                    "buzzer_mode": buzzer.mode,
                    "buzzer_sound_status": buzzer_sound_status,

                    "luggage_status": luggage_status,
                    "mc38_raw_value": mc38_raw_value,

                    "owner_distance": owner_distance,
                    "wifi_signal_strength": wifi_signal_strength,
                    "movement_trend": movement_trend,
                    "distance_ai_decision": distance_ai["ai_decision"],

                    "opening_ai_decision": opening_ai["ai_decision"],
                    "suspicious_opening_active": suspicious_opening_active,

                    "camera_active": camera_status["camera_active"],
                    "camera_state": camera_status["camera_state"],
                    "camera_detector_type": camera_status["detector_type"],
                    "face_detected": camera_status["face_detected"],
                    "face_message": face_message,
                    "total_faces_detected": camera_status["total_faces_detected"],
                    "total_camera_images_saved": camera_status["total_images_saved"],
                    "last_camera_image": camera_status["last_saved_image"],
                    "last_face_image": camera_status["last_face_image"],
                    "evidence_folder": "/home/rp/smart_luggage_security/captures/evidence",

                    "acceleration_x": accel_x,
                    "acceleration_y": accel_y,
                    "acceleration_z": accel_z,
                    "acceleration_magnitude": accel_magnitude,
                    "impact_ai_decision": impact_ai["ai_decision"],
                    "impact_reason": impact_ai["reason"],

                    "led_mode": alert_led.mode
                }

                client.publish(TOPIC_STATUS, json.dumps(status), qos=0, retain=True)
                last_status_publish_time = current_time

            time.sleep(MAIN_LOOP_DELAY)

    except KeyboardInterrupt:
        print("Stopping MQTT system...")

    finally:
        alert_led.cleanup()
        buzzer.cleanup()
        fan.cleanup()
        camera_ai.cleanup()
        GPIO.cleanup()
        client.loop_stop()
        client.disconnect()


main()