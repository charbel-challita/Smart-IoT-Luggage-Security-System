# Smart Luggage Security and Temperature Protection System

## 1. Project Description

This project is a Smart Luggage Security and Temperature Protection System built using a Raspberry Pi.

The system monitors temperature, humidity, luggage opening, owner distance, impacts, and suspicious activity using a USB camera. It reacts physically using a fan, buzzer, LED, relay, and camera.

The project uses MQTT communication through the broker:

broker.hivemq.com

The dashboard is an HTML file opened on the laptop. It connects to the MQTT broker and allows the user to monitor the luggage and send commands.

The user can:

* View live luggage status.
* View temperature and humidity.
* Set temperature thresholds.
* Enable or disable the alarm.
* View fan, buzzer, camera, and impact status.
* View live logs and events.
* View latest face and evidence images.

---

## 2. Project Folder Structure

smart_luggage_security/

smart_luggage_pi_mqtt.py
mqtt_dashboard.html
README.md

sensors/
dht_sensor.py
mc38_sensor.py
wifi_sensor.py
adxl345_sensor.py

actuators/
led_alert.py
buzzer_alert.py
relay_fan.py

ai/
camera_security_ai.py
models/

captures/
evidence/
faces/

logs/

Main files:

* smart_luggage_pi_mqtt.py: main Raspberry Pi MQTT program.
* mqtt_dashboard.html: MQTT dashboard opened on the laptop browser.
* sensors/: contains sensor reading code.
* actuators/: contains actuator control code.
* ai/: contains camera AI and face detection code.
* captures/evidence/: stores evidence images.
* captures/faces/: stores detected face images.
* logs/: stores event logs.

---

## 3. Hardware Used

Sensors and modules:

* DHT sensor: measures temperature and humidity.
* MC-38 magnetic sensor: detects if luggage is opened or closed.
* Wi-Fi signal detection: estimates if the owner is near, medium, or far.
* ADXL345 accelerometer: detects movement and impact.
* USB camera: captures evidence and detects faces.

Actuators:

* Buzzer: gives sound alarm.
* LED: shows temperature alerts.
* Relay + fan: regulates temperature automatically.

---

## 4. Raspberry Pi Pin Connections

DHT Sensor:

DHT Signal → GPIO4
DHT VCC → 3.3V or 5V depending on the sensor module
DHT GND → GND

Purpose:

* Reads temperature and humidity.
* Used to decide if temperature is optimal, warning, or high.
* Controls fan automation.

MC-38 Magnetic Sensor:

MC-38 Signal → GPIO17
MC-38 GND → GND

Purpose:

* Detects luggage open/closed status.
* Used with owner distance to decide if opening is normal or suspicious.

LED:

LED Signal → GPIO27
LED GND → GND

Purpose:

* Used only for temperature warning/high temperature alerts.
* Not used for luggage opening alerts.

Buzzer:

Buzzer Signal → GPIO23
Buzzer GND → GND

Purpose:

* Gives sound alerts when the alarm is enabled.
* Turns off completely when alarm is disabled from the dashboard.

Relay for Fan:

Relay Signal → GPIO22
Relay VCC → Raspberry Pi 5V
Relay GND → Raspberry Pi GND

Fan power side:

Battery + → Relay COM
Relay NO → Fan red wire
Fan black wire → Battery -

Important:

* Do not power the fan directly from the Raspberry Pi.
* The Raspberry Pi controls only the relay signal.
* The fan should use external batteries or external power.

ADXL345 Accelerometer:

ADXL345 VCC → 3.3V
ADXL345 GND → GND
ADXL345 SDA → Raspberry Pi SDA
ADXL345 SCL → Raspberry Pi SCL

Purpose:

* Reads X, Y, and Z acceleration.
* Calculates acceleration magnitude.
* Detects normal movement, hard impact, or severe impact.

USB Camera:

USB Camera → Raspberry Pi USB port

Purpose:

* Captures evidence during suspicious opening.
* Detects faces.
* Sends latest face/evidence image to the MQTT dashboard.

---

## 5. Enable I2C for ADXL345

Run:

sudo raspi-config

Then go to:

Interface Options → I2C → Enable

Then reboot the Raspberry Pi:

sudo reboot

---

## 6. MQTT Communication

Broker:

broker.hivemq.com

Project ID:

smart_luggage

MQTT topics used:

smart_luggage/status
smart_luggage/event
smart_luggage/thresholds
smart_luggage/command
smart_luggage/camera/face_image
smart_luggage/camera/evidence_image

Raspberry Pi publishes:

* Live sensor values.
* Fan status.
* Buzzer status.
* Camera status.
* Luggage status.
* Owner distance.
* Impact status.
* Events and logs.
* Face images.
* Evidence images.

Dashboard publishes:

* Temperature thresholds.
* Enable alarm command.
* Disable alarm command.

All MQTT messages are serialized using JSON.

Example threshold message:

{
"optimal_temp": 25,
"warning_temp": 28,
"high_temp": 32
}

Example command message:

{
"command": "ENABLE_ALARM"
}

---

## 7. System Logic

Temperature logic:

Default values:

* Optimal temperature = 25°C
* Warning temperature = 28°C
* High temperature = 32°C

The user can change these values anytime from the dashboard.

Rules:

* If temperature is less than or equal to optimal, fan stays off.
* If temperature reaches warning level, the user receives warning alerts.
* After repeated warnings, the fan turns on automatically.
* If temperature reaches high level, the fan turns on immediately.
* Fan stays on until temperature returns to optimal.

Security logic:

Scenario 1:
Owner near + luggage closed
Result: no buzzer, no camera, no alert.

Scenario 2:
Owner near + luggage opened
Result: normal opening, no buzzer, no camera, no alert.

Scenario 3:
Owner medium/far + luggage closed
Result: buzzer beeps if alarm is enabled, camera stays off.

Scenario 4:
Owner medium/far + luggage opened
Result: suspicious opening, camera starts capturing, dashboard alert appears, buzzer sounds if alarm is enabled.

If alarm is disabled:

* Buzzer stays off in all scenarios.
* Camera and logs still continue.

Camera AI logic:

During suspicious opening:

* Camera turns on.
* Evidence images are saved.
* Face detection runs.

If a face is detected:

* Latest face image is shown on the dashboard.

If no face is detected:

* Latest evidence image is shown.
* User is told to check the evidence folder.

Impact logic:

The accelerometer calculates acceleration magnitude.

The system classifies movement as:

* SAFE
* HARD_IMPACT
* SEVERE_IMPACT

The dashboard shows:

* Magnitude
* Impact AI decision
* Impact reason

---

## 8. Dashboard

The dashboard file is:

mqtt_dashboard.html

Open it on the laptop using Chrome.

The dashboard displays:

* MQTT connection status.
* Temperature and humidity.
* Fan state and fan AI decision.
* Warning count.
* Luggage opened/closed status.
* Owner distance.
* Movement trend.
* Wi-Fi signal strength.
* Alarm enabled/disabled.
* Buzzer mode.
* Buzzer sound status.
* Camera off/capturing.
* Face detected or not.
* Latest face image.
* Latest evidence image.
* Impact magnitude.
* Impact status.
* Live logs and events.

The dashboard controls:

* Optimal temperature.
* Warning temperature.
* High temperature.
* Enable Alarm.
* Disable Alarm.

Temperature rule:
optimal < warning < high

The dashboard rejects invalid values.

---

## 9. Install Required Packages

On the Raspberry Pi, run:

sudo apt update

sudo apt install -y python3-paho-mqtt

sudo apt install -y python3-opencv

sudo apt install -y python3-smbus i2c-tools

If paho-mqtt does not install using apt, run:

pip3 install paho-mqtt --break-system-packages

To test if the USB camera is detected:

lsusb

To check video devices:

ls /dev/video*

To install camera test tool:

sudo apt install -y fswebcam

To test the camera:

fswebcam -d /dev/video0 -r 640x480 --no-banner test_camera.jpg

---

## 10. How to Run the Project

Step 1: Open PuTTY and connect to the Raspberry Pi.

Step 2: Go to the project folder:

cd /home/rp/smart_luggage_security

Step 3: Run the MQTT system:

python3 smart_luggage_pi_mqtt.py

Expected output:

Connecting to MQTT broker...
Connected to MQTT broker.
Smart Luggage MQTT System Running
Broker: broker.hivemq.com
Project ID: smart_luggage_gaelle_2026

For the final MQTT version, run:

python3 smart_luggage_pi_mqtt.py

Step 4: Open the dashboard on the laptop.

Open:

mqtt_dashboard.html

Use Chrome.

The dashboard connects to MQTT and starts receiving live data.

---

## 11. How to Send Files from Laptop to Raspberry Pi

From Windows CMD or PowerShell, run:

scp -r "C:\Users\User\Desktop\Uni\Semester8\Internet Of Things & Big Data\Project\smart_luggage_security*" rp@172.20.10.3:/home/rp/smart_luggage_security/

Replace 172.20.10.3 if the Raspberry Pi IP changes.

---

## 12. How to Copy Files from Raspberry Pi to Laptop

From Windows CMD or PowerShell, run:

scp -r rp@172.20.10.3:/home/rp/smart_luggage_security/* "D:\My Documents\University\Internet of Things\smart_luggage_security"

Replace 172.20.10.3 if the Raspberry Pi IP changes.

---

## 13. Clearing Old Camera Images

To delete old pictures from the Raspberry Pi:

cd /home/rp/smart_luggage_security

rm -f captures/evidence/*

rm -f captures/faces/*

To check if the folders are empty:

ls captures/evidence

ls captures/faces

If old images still appear on the dashboard, it is because MQTT retained messages may still contain the last image.

Install mosquitto clients:

sudo apt install -y mosquitto-clients

Clear retained face image:

mosquitto_pub -h broker.hivemq.com -t smart_luggage_gaelle_2026/camera/face_image -r -n

Clear retained evidence image:

mosquitto_pub -h broker.hivemq.com -t smart_luggage_gaelle_2026/camera/evidence_image -r -n

Then refresh the dashboard using Ctrl + F5.

---

## 14. Notes and Safety

* Do not connect the fan directly to Raspberry Pi GPIO.
* Use the relay to switch the fan.
* Use external batteries or external power for the fan.
* Use a stable Raspberry Pi power supply.
* The USB camera and relay/fan can increase power load.
* If the Raspberry Pi disconnects from Wi-Fi or crashes, disconnect heavy modules like the camera and fan, reboot, then reconnect them gradually.
* Run only one controller file at a time.
* For the MQTT version, only run smart_luggage_pi_mqtt.py.

---

## 15. Final Run Summary

On Raspberry Pi:

cd /home/rp/smart_luggage_security

python3 smart_luggage_pi_mqtt.py

On laptop:

Open mqtt_dashboard.html in Chrome.

The system will then:

* Read all sensors.
* Apply AI/rule-based decisions.
* Control fan, buzzer, LED, and camera.
* Publish live status through MQTT.
* Receive user commands through MQTT.
* Display everything on the dashboard.
