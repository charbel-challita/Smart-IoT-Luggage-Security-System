import cv2
import os
import time
import threading
from datetime import datetime


class CameraSecurityAI:
    """
    Camera Security AI.

    Trigger:
    Luggage opened + owner MEDIUM/FAR.

    Saves:
    captures/evidence/
        Evidence images during suspicious opening.

    captures/faces/
        Images where AI detected a face.

    Face detection:
    Uses OpenCV DNN face detector if model files exist.
    Falls back to Haar Cascade if DNN model is missing.
    """

    def __init__(
        self,
        camera_index=0,
        base_folder="captures",
        frame_width=640,
        frame_height=480,
        confidence_threshold=0.45
    ):
        self.camera_index = camera_index
        self.base_folder = base_folder
        self.frame_width = frame_width
        self.frame_height = frame_height
        self.confidence_threshold = confidence_threshold

        self.evidence_folder = os.path.join(self.base_folder, "evidence")
        self.faces_folder = os.path.join(self.base_folder, "faces")

        os.makedirs(self.evidence_folder, exist_ok=True)
        os.makedirs(self.faces_folder, exist_ok=True)

        self.active = False
        self.thread = None
        self.lock = threading.Lock()

        self.session_start_time = None
        self.last_snapshot_time = 0
        self.last_face_save_time = 0
        self.last_detection_time = 0

        self.camera_state = "IDLE"
        self.face_detected = False
        self.total_faces_detected = 0
        self.total_images_saved = 0

        self.last_saved_image = None
        self.last_face_image = None

        self.events = []

        self.detector_type = "NONE"
        self.dnn_net = None
        self.haar_detector = None

        self._load_detectors()

    def _load_detectors(self):
        proto_path = "ai/models/deploy.prototxt"
        model_path = "ai/models/res10_300x300_ssd_iter_140000.caffemodel"

        if os.path.exists(proto_path) and os.path.exists(model_path):
            self.dnn_net = cv2.dnn.readNetFromCaffe(proto_path, model_path)
            self.detector_type = "DNN"
            print("Camera AI using DNN face detector.") #MG
            return

        cascade_path = self._find_haar_cascade()

        if cascade_path is not None:
            self.haar_detector = cv2.CascadeClassifier(cascade_path)

            if not self.haar_detector.empty():
                self.detector_type = "HAAR"
                print("Camera AI using Haar Cascade fallback.") #MG
                print("Haar file:", cascade_path) #MG
                return

        raise RuntimeError(
            "No face detector available. Install opencv-data or download DNN model files."
        )

    def _find_haar_cascade(self):
        possible_paths = [
            "/usr/share/opencv4/haarcascades/haarcascade_frontalface_default.xml",
            "/usr/share/opencv/haarcascades/haarcascade_frontalface_default.xml",
            "/usr/local/share/opencv4/haarcascades/haarcascade_frontalface_default.xml",
            "/usr/local/share/opencv/haarcascades/haarcascade_frontalface_default.xml"
        ]

        for path in possible_paths:
            if os.path.exists(path):
                return path

        return None

    def _timestamp(self):
        return datetime.now().strftime("%Y%m%d_%H%M%S_%f")

    def _add_event(self, event_type, value, severity, ai_decision):
        event = {
            "event_type": event_type,
            "sensor": "USB_CAMERA",
            "value": value,
            "severity": severity,
            "ai_decision": ai_decision
        }

        with self.lock:
            self.events.append(event)

    def pop_events(self):
        with self.lock:
            events_copy = self.events[:]
            self.events.clear()

        return events_copy

    def start_session(self):
        """
        Starts camera monitoring only once.
        """

        if self.active:
            return

        self.active = True
        self.session_start_time = time.time()

        self.last_snapshot_time = 0
        self.last_face_save_time = 0
        self.last_detection_time = 0

        self.camera_state = "CAPTURING_FAST"
        self.face_detected = False

        self._add_event(
            event_type="CAMERA_SESSION_STARTED",
            value="Suspicious opening detected. Camera monitoring started.",
            severity="HIGH",
            ai_decision="CAMERA_MONITORING_STARTED"
        )

        self.thread = threading.Thread(target=self._camera_loop, daemon=True)
        self.thread.start()

    def stop_session(self):
        """
        Stops camera monitoring.
        """

        if not self.active:
            return

        self.active = False

        if self.thread is not None:
            self.thread.join(timeout=2)

        self.camera_state = "IDLE"

        self._add_event(
            event_type="CAMERA_SESSION_STOPPED",
            value="Suspicious opening ended. Camera monitoring stopped.",
            severity="LOW",
            ai_decision="CAMERA_MONITORING_STOPPED"
        )

    def update(self, suspicious_opening_active):
        """
        Main program calls this every loop.

        suspicious_opening_active = True:
            start camera session

        suspicious_opening_active = False:
            stop camera session
        """

        if suspicious_opening_active:
            self.start_session()
        else:
            self.stop_session()

    def _save_image(self, folder, frame, prefix):
        filename = prefix + "_" + self._timestamp() + ".jpg"
        path = os.path.join(folder, filename)

        cv2.imwrite(path, frame)

        self.total_images_saved += 1
        self.last_saved_image = path

        return path

    def _detect_faces_dnn(self, frame):
        h, w = frame.shape[:2]

        blob = cv2.dnn.blobFromImage(
            cv2.resize(frame, (300, 300)),
            1.0,
            (300, 300),
            (104.0, 177.0, 123.0)
        )

        self.dnn_net.setInput(blob)
        detections = self.dnn_net.forward()

        faces = []

        for i in range(detections.shape[2]):
            confidence = detections[0, 0, i, 2]

            if confidence >= self.confidence_threshold:
                box = detections[0, 0, i, 3:7]
                box = box * [w, h, w, h]

                x1, y1, x2, y2 = box.astype("int")

                x1 = max(0, x1)
                y1 = max(0, y1)
                x2 = min(w - 1, x2)
                y2 = min(h - 1, y2)

                face_width = x2 - x1
                face_height = y2 - y1

                if face_width > 25 and face_height > 25:
                    faces.append((x1, y1, x2, y2, confidence))

        return faces

    def _detect_faces_haar(self, frame):
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(gray)

        detected = self.haar_detector.detectMultiScale(
            gray,
            scaleFactor=1.05,
            minNeighbors=4,
            minSize=(30, 30)
        )

        faces = []

        for (x, y, w, h) in detected:
            faces.append((x, y, x + w, y + h, 1.0))

        return faces

    def _detect_faces(self, frame):
        if self.detector_type == "DNN":
            return self._detect_faces_dnn(frame)

        if self.detector_type == "HAAR":
            return self._detect_faces_haar(frame)

        return []

    def _draw_faces(self, frame, faces):
        output = frame.copy()

        for (x1, y1, x2, y2, confidence) in faces:
            cv2.rectangle(
                output,
                (x1, y1),
                (x2, y2),
                (255, 255, 255),
                2
            )

            label = "FACE " + str(round(confidence, 2))

            cv2.putText(
                output,
                label,
                (x1, max(y1 - 10, 20)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (255, 255, 255),
                2
            )

        return output

    def _camera_loop(self):
        cap = cv2.VideoCapture(self.camera_index)

        if not cap.isOpened():
            self.camera_state = "CAMERA_ERROR"

            self._add_event(
                event_type="CAMERA_ERROR",
                value="Could not open USB camera.",
                severity="HIGH",
                ai_decision="CAMERA_OPEN_FAILED"
            )

            self.active = False
            return

        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.frame_width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.frame_height)

        # Warm up camera to avoid old/cached frames
        for _ in range(15):
            cap.read()
            time.sleep(0.05)

        first_window_reported = False

        try:
            while self.active:
                current_time = time.time()
                elapsed = current_time - self.session_start_time

                ret, frame = cap.read()

                if not ret:
                    self._add_event(
                        event_type="CAMERA_FRAME_ERROR",
                        value="Camera failed to read frame.",
                        severity="MEDIUM",
                        ai_decision="CAMERA_FRAME_READ_FAILED"
                    )
                    time.sleep(0.2)
                    continue

                # Phase 1: first 10 seconds, fast capture
                if elapsed <= 10:
                    self.camera_state = "CAPTURING_FAST"
                    snapshot_interval = 1.0
                    detection_interval = 0.15

                # Phase 2: 10 to 40 seconds, extended monitoring
                elif elapsed <= 40:
                    self.camera_state = "CAPTURING_EXTENDED"
                    snapshot_interval = 3.0
                    detection_interval = 0.25

                    if not first_window_reported and not self.face_detected:
                        first_window_reported = True

                        self._add_event(
                            event_type="NO_FACE_FIRST_WINDOW",
                            value="No face detected in first 10 seconds. Continuing monitoring.",
                            severity="MEDIUM",
                            ai_decision="NO_FACE_CONTINUE_MONITORING"
                        )

                # Phase 3: after 40 seconds, low-rate monitoring
                else:
                    self.camera_state = "LOW_RATE_MONITORING"
                    snapshot_interval = 5.0
                    detection_interval = 0.35

                # Save evidence images during suspicious opening
                if current_time - self.last_snapshot_time >= snapshot_interval:
                    path = self._save_image(
                        folder=self.evidence_folder,
                        frame=frame,
                        prefix="evidence"
                    )

                    self.last_snapshot_time = current_time

                    self._add_event(
                        event_type="EVIDENCE_PHOTO_SAVED",
                        value=path,
                        severity="LOW",
                        ai_decision="EVIDENCE_IMAGE_CAPTURED"
                    )

                # Face detection
                if current_time - self.last_detection_time >= detection_interval:
                    faces = self._detect_faces(frame)
                    self.last_detection_time = current_time

                    if len(faces) > 0:
                        self.face_detected = True
                        self.total_faces_detected += len(faces)

                        face_frame = self._draw_faces(frame, faces)

                        # Save maximum 1 face image per second
                        if current_time - self.last_face_save_time >= 1.0:
                            path = self._save_image(
                                folder=self.faces_folder,
                                frame=face_frame,
                                prefix="face_detected"
                            )

                            self.last_face_image = path
                            self.last_face_save_time = current_time

                            self._add_event(
                                event_type="FACE_DETECTED",
                                value=path,
                                severity="HIGH",
                                ai_decision="FACE_DETECTED_DURING_SUSPICIOUS_OPENING"
                            )

                time.sleep(0.02)

        finally:
            cap.release()

    def get_status(self):
        with self.lock:
            return {
                "camera_active": self.active,
                "camera_state": self.camera_state,
                "detector_type": self.detector_type,
                "face_detected": self.face_detected,
                "total_faces_detected": self.total_faces_detected,
                "total_images_saved": self.total_images_saved,
                "last_saved_image": self.last_saved_image,
                "last_face_image": self.last_face_image
            }

    def cleanup(self):
        self.stop_session()