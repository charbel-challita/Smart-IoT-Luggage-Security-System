import time
from ai.camera_security_ai import CameraSecurityAI


camera_ai = None

try:
    camera_ai = CameraSecurityAI(camera_index=0)

    print("Testing Camera Security AI")
    print("Stand in front of the camera.")
    print("Images will be saved in captures/evidence and captures/faces.")
    print("Press Ctrl+C to stop.")
    print("------------------------------------------")

    camera_ai.start_session()

    while True:
        status = camera_ai.get_status()

        print("Camera Active:", status["camera_active"])
        print("Camera State:", status["camera_state"])
        print("Detector Type:", status["detector_type"])
        print("Face Detected:", status["face_detected"])
        print("Total Faces Detected:", status["total_faces_detected"])
        print("Total Images Saved:", status["total_images_saved"])
        print("Last Evidence Image:", status["last_saved_image"])
        print("Last Face Image:", status["last_face_image"])
        print("------------------------------------------")

        events = camera_ai.pop_events()

        for event in events:
            print("EVENT:", event)

        time.sleep(2)

except KeyboardInterrupt:
    print("\nStopping camera AI test...")

finally:
    if camera_ai is not None:
        camera_ai.cleanup()