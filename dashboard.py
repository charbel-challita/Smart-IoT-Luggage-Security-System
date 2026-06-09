from flask import Flask, render_template, jsonify, request, send_from_directory
import os
import json
import csv
import shutil

app = Flask(__name__)

LOGS_FOLDER = "logs"
STATUS_FILE = os.path.join(LOGS_FOLDER, "latest_status.json")
EVENTS_FILE = os.path.join(LOGS_FOLDER, "events.csv")

COMMANDS_FOLDER = "commands"
CONTROL_SETTINGS_FILE = os.path.join(COMMANDS_FOLDER, "control_settings.json")

CONFIG_FOLDER = "config"
THRESHOLDS_FILE = os.path.join(CONFIG_FOLDER, "thresholds.json")

CAPTURES_FOLDER = "captures"
EVIDENCE_FOLDER = os.path.join(CAPTURES_FOLDER, "evidence")
FACES_FOLDER = os.path.join(CAPTURES_FOLDER, "faces")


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


def ensure_files_and_folders():
    os.makedirs(LOGS_FOLDER, exist_ok=True)
    os.makedirs(COMMANDS_FOLDER, exist_ok=True)
    os.makedirs(CONFIG_FOLDER, exist_ok=True)
    os.makedirs(EVIDENCE_FOLDER, exist_ok=True)
    os.makedirs(FACES_FOLDER, exist_ok=True)

    if not os.path.exists(CONTROL_SETTINGS_FILE):
        write_json(CONTROL_SETTINGS_FILE, DEFAULT_CONTROL_SETTINGS)

    if not os.path.exists(THRESHOLDS_FILE):
        write_json(THRESHOLDS_FILE, DEFAULT_THRESHOLDS)

    if not os.path.exists(EVENTS_FILE):
        create_events_file()


def create_events_file():
    os.makedirs(LOGS_FOLDER, exist_ok=True)

    with open(EVENTS_FILE, mode="w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([
            "timestamp",
            "event_type",
            "sensor",
            "value",
            "severity",
            "ai_decision"
        ])


def write_json(path, data):
    folder = os.path.dirname(path)

    if folder:
        os.makedirs(folder, exist_ok=True)

    with open(path, "w") as file:
        json.dump(data, file, indent=4)


def read_json(path, default_data):
    try:
        if not os.path.exists(path):
            return default_data.copy()

        with open(path, "r") as file:
            data = json.load(file)

        if not isinstance(data, dict):
            return default_data.copy()

        result = default_data.copy()
        result.update(data)

        return result

    except Exception:
        return default_data.copy()


def read_status():
    default_status = {
        "system_status": "No data yet. Run main.py first.",

        "temperature": None,
        "humidity": None,
        "temperature_ai_decision": "N/A",

        "luggage_status": "UNKNOWN",
        "owner_distance": "UNKNOWN",
        "wifi_signal_strength": "N/A",
        "movement_trend": "N/A",
        "opening_ai_decision": "N/A",
        "distance_ai_decision": "N/A",
        "suspicious_opening_active": False,

        "acceleration_x": "N/A",
        "acceleration_y": "N/A",
        "acceleration_z": "N/A",
        "acceleration_magnitude": "N/A",
        "impact_ai_decision": "N/A",

        "fan_is_on": False,
        "fan_ai_state": "N/A",
        "fan_reason": "N/A",
        "led_mode": "OFF",
        "buzzer_mode": "OFF",

        "camera_active": False,
        "camera_state": "IDLE",
        "camera_detector_type": "N/A",
        "face_detected": False,
        "total_faces_detected": 0,
        "total_camera_images_saved": 0,
        "last_camera_image": None,
        "last_face_image": None
    }

    return read_json(STATUS_FILE, default_status)


def read_settings():
    settings = read_json(CONTROL_SETTINGS_FILE, DEFAULT_CONTROL_SETTINGS)

    fan_mode = str(settings.get("fan_mode", "AUTO")).upper()

    if fan_mode not in ["ON", "OFF", "AUTO"]:
        fan_mode = "AUTO"

    return {
        "fan_mode": fan_mode,
        "buzzer_muted": bool(settings.get("buzzer_muted", False)),
        "distance_alarm_enabled": bool(settings.get("distance_alarm_enabled", True)),
        "alert_acknowledged": bool(settings.get("alert_acknowledged", False))
    }


def save_settings(settings):
    current_settings = read_settings()
    current_settings.update(settings)

    fan_mode = str(current_settings.get("fan_mode", "AUTO")).upper()

    if fan_mode not in ["ON", "OFF", "AUTO"]:
        fan_mode = "AUTO"

    current_settings["fan_mode"] = fan_mode
    current_settings["buzzer_muted"] = bool(current_settings["buzzer_muted"])
    current_settings["distance_alarm_enabled"] = bool(current_settings["distance_alarm_enabled"])
    current_settings["alert_acknowledged"] = bool(current_settings["alert_acknowledged"])

    write_json(CONTROL_SETTINGS_FILE, current_settings)

    return current_settings


def read_thresholds():
    thresholds = read_json(THRESHOLDS_FILE, DEFAULT_THRESHOLDS)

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
    optimal_temp = float(thresholds["optimal_temp"])
    warning_temp = float(thresholds["warning_temp"])
    high_temp = float(thresholds["high_temp"])

    if not (optimal_temp < warning_temp < high_temp):
        return False, "Invalid thresholds. Must be: optimal < warning < high."

    data = {
        "optimal_temp": optimal_temp,
        "warning_temp": warning_temp,
        "high_temp": high_temp
    }

    write_json(THRESHOLDS_FILE, data)

    return True, "Thresholds updated successfully."


def read_events(limit=25):
    if not os.path.exists(EVENTS_FILE):
        return []

    try:
        with open(EVENTS_FILE, "r") as file:
            reader = csv.DictReader(file)
            events = list(reader)

        events = events[-limit:]
        events.reverse()

        return events

    except Exception:
        return []


def convert_image_path(path):
    if path is None:
        return None

    path = str(path).replace("\\", "/")

    if "captures/" in path:
        path = path[path.index("captures/"):]

    return "/" + path


def list_image_files(folder_name):
    if folder_name not in ["evidence", "faces"]:
        return []

    folder_path = os.path.join(CAPTURES_FOLDER, folder_name)

    if not os.path.exists(folder_path):
        os.makedirs(folder_path, exist_ok=True)

    files = []

    for file in os.listdir(folder_path):
        if file.lower().endswith(".jpg"):
            files.append(file)

    files.sort(reverse=True)

    return files


def build_user_message(status, settings):
    suspicious = status.get("suspicious_opening_active", False)
    face_detected = status.get("face_detected", False)
    buzzer_muted = settings.get("buzzer_muted", False)
    alert_acknowledged = settings.get("alert_acknowledged", False)

    if suspicious:
        if face_detected:
            return {
                "type": "danger",
                "title": "Suspicious opening detected",
                "message": "A face was detected. Check the latest face image and evidence images."
            }

        if buzzer_muted:
            return {
                "type": "warning",
                "title": "Suspicious opening detected",
                "message": "Buzzer is muted. Camera evidence is being captured. No face detected yet, check evidence images."
            }

        if alert_acknowledged:
            return {
                "type": "warning",
                "title": "Suspicious opening acknowledged",
                "message": "The buzzer alert was acknowledged. Camera evidence is still being captured. No face detected yet, check evidence images."
            }

        return {
            "type": "danger",
            "title": "Suspicious opening detected",
            "message": "Buzzer is active and camera evidence is being captured. No face detected yet, check evidence images."
        }

    return {
        "type": "normal",
        "title": "System monitoring",
        "message": "No suspicious opening is currently active."
    }


@app.route("/")
def dashboard():
    ensure_files_and_folders()

    status = read_status()
    settings = read_settings()
    thresholds = read_thresholds()
    events = read_events()
    user_message = build_user_message(status, settings)

    return render_template(
        "dashboard.html",
        status=status,
        settings=settings,
        thresholds=thresholds,
        events=events,
        user_message=user_message,
        latest_camera_image=convert_image_path(status.get("last_camera_image")),
        latest_face_image=convert_image_path(status.get("last_face_image"))
    )


@app.route("/api/status")
def api_status():
    ensure_files_and_folders()

    status = read_status()
    settings = read_settings()
    thresholds = read_thresholds()
    events = read_events()
    user_message = build_user_message(status, settings)

    status["latest_camera_image_url"] = convert_image_path(status.get("last_camera_image"))
    status["latest_face_image_url"] = convert_image_path(status.get("last_face_image"))

    return jsonify({
        "status": status,
        "settings": settings,
        "thresholds": thresholds,
        "events": events,
        "user_message": user_message
    })


@app.route("/api/fan/<mode>", methods=["POST"])
def set_fan_mode(mode):
    mode = mode.upper()

    if mode not in ["ON", "OFF", "AUTO"]:
        return jsonify({
            "success": False,
            "message": "Invalid fan mode."
        }), 400

    settings = save_settings({
        "fan_mode": mode
    })

    return jsonify({
        "success": True,
        "message": "Fan mode set to " + mode,
        "settings": settings
    })


@app.route("/api/buzzer/mute", methods=["POST"])
def mute_buzzer():
    settings = save_settings({
        "buzzer_muted": True
    })

    return jsonify({
        "success": True,
        "message": "Buzzer muted.",
        "settings": settings
    })


@app.route("/api/buzzer/unmute", methods=["POST"])
def unmute_buzzer():
    settings = save_settings({
        "buzzer_muted": False
    })

    return jsonify({
        "success": True,
        "message": "Buzzer unmuted.",
        "settings": settings
    })


@app.route("/api/distance-alarm/on", methods=["POST"])
def distance_alarm_on():
    settings = save_settings({
        "distance_alarm_enabled": True
    })

    return jsonify({
        "success": True,
        "message": "Distance beep enabled.",
        "settings": settings
    })


@app.route("/api/distance-alarm/off", methods=["POST"])
def distance_alarm_off():
    settings = save_settings({
        "distance_alarm_enabled": False
    })

    return jsonify({
        "success": True,
        "message": "Distance beep disabled.",
        "settings": settings
    })


@app.route("/api/alert/acknowledge", methods=["POST"])
def acknowledge_alert():
    settings = save_settings({
        "alert_acknowledged": True
    })

    return jsonify({
        "success": True,
        "message": "Alert acknowledged. Buzzer will stop, but camera evidence continues.",
        "settings": settings
    })


@app.route("/api/alert/reset", methods=["POST"])
def reset_alert():
    settings = save_settings({
        "alert_acknowledged": False
    })

    return jsonify({
        "success": True,
        "message": "Alert reset.",
        "settings": settings
    })


@app.route("/api/thresholds", methods=["POST"])
def update_thresholds():
    data = request.get_json()

    if data is None:
        return jsonify({
            "success": False,
            "message": "No data received."
        }), 400

    try:
        success, message = save_thresholds({
            "optimal_temp": data.get("optimal_temp"),
            "warning_temp": data.get("warning_temp"),
            "high_temp": data.get("high_temp")
        })

        if not success:
            return jsonify({
                "success": False,
                "message": message
            }), 400

        return jsonify({
            "success": True,
            "message": message,
            "thresholds": read_thresholds()
        })

    except Exception:
        return jsonify({
            "success": False,
            "message": "Invalid threshold values."
        }), 400


@app.route("/api/captures/clear", methods=["POST"])
def clear_captures():
    if os.path.exists(CAPTURES_FOLDER):
        shutil.rmtree(CAPTURES_FOLDER)

    os.makedirs(EVIDENCE_FOLDER, exist_ok=True)
    os.makedirs(FACES_FOLDER, exist_ok=True)

    return jsonify({
        "success": True,
        "message": "Camera captures cleared."
    })


@app.route("/api/logs/clear", methods=["POST"])
def clear_logs():
    os.makedirs(LOGS_FOLDER, exist_ok=True)

    if os.path.exists(STATUS_FILE):
        os.remove(STATUS_FILE)

    create_events_file()

    return jsonify({
        "success": True,
        "message": "Logs cleared."
    })


@app.route("/files/<folder_name>")
def list_capture_files(folder_name):
    if folder_name not in ["evidence", "faces"]:
        return "Invalid folder", 400

    files = list_image_files(folder_name)

    html = """
    <html>
    <head>
        <title>""" + folder_name.capitalize() + """ Images</title>
        <style>
            body {
                font-family: Arial, sans-serif;
                background: #f4f6fb;
                padding: 25px;
            }

            a {
                color: #2563eb;
                font-weight: bold;
            }

            .image-box {
                background: white;
                padding: 18px;
                border-radius: 14px;
                margin-bottom: 22px;
                box-shadow: 0 4px 12px rgba(0,0,0,0.08);
            }

            img {
                max-width: 650px;
                width: 100%;
                border-radius: 12px;
                border: 1px solid #ddd;
            }
        </style>
    </head>
    <body>
        <h1>""" + folder_name.capitalize() + """ Images</h1>
        <p><a href="/">Back to dashboard</a></p>
    """

    if len(files) == 0:
        html += "<p>No images found.</p>"
    else:
        for file in files:
            image_url = "/captures/" + folder_name + "/" + file

            html += """
            <div class="image-box">
                <p><a href='""" + image_url + """' target='_blank'>""" + file + """</a></p>
                <img src='""" + image_url + """'>
            </div>
            """

    html += """
    </body>
    </html>
    """

    return html


@app.route("/captures/<path:filename>")
def captures(filename):
    return send_from_directory(CAPTURES_FOLDER, filename)


if __name__ == "__main__":
    ensure_files_and_folders()
    app.run(host="0.0.0.0", port=5000, debug=False)