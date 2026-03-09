import cv2
import threading
from flask import Flask, Response, request, jsonify
from flask_cors import CORS
from pydantic import BaseModel
from PCA9685 import PCA9685

pwm = PCA9685(0x40, debug=False)
pwm.setPWMFreq(50)

#AADITYA MOTOR CODE
class MotorDriver:
    def set(self, left: float, right: float):
        # left motor
        pwm.setDutycycle(0, int(abs(left) * 100))
        pwm.setLevel(1, 0 if left >= 0 else 1)
        pwm.setLevel(2, 1 if left >= 0 else 0)
        # right motor
        pwm.setDutycycle(5, int(abs(right) * 100))
        pwm.setLevel(3, 0 if right >= 0 else 1)
        pwm.setLevel(4, 1 if right >= 0 else 0)

    def stop(self):
        pwm.setDutycycle(0, 0)
        pwm.setDutycycle(5, 0)


class Robot:
    def __init__(self, speed: float = 0.6, duration: float = 0.6):
        self.motor = MotorDriver()
        self.speed = speed
        self.duration = duration

    def _drive(self, left, right):
        self.motor.set(left, right)
        time.sleep(self.duration)
        self.motor.stop()

    def forward(self):
        self._drive(self.speed, self.speed)

    def left(self):
        self._drive(-self.speed, self.speed)

    def right(self):
        self._drive(self.speed, -self.speed)

    def stop(self):
        self.motor.stop()

robot = Robot()



#ARSENY VIDEO CODE
app = Flask(__name__)
CORS(app)

# CONFIG
HOST_IP = '0.0.0.0'
PORT = 8080
STREAM_URL = "http://192.168.240.150:8080/video_feed"

# --- Global Variables ---  # Note: Use lowercase for instance
last_frame = None
lock = threading.Lock()  # Prevents threads from reading while the buffer is updating


def update_camera():
    """Background thread to constantly fetch the latest frame."""
    global last_frame
    cap = cv2.VideoCapture(STREAM_URL)

    while True:
        success, frame = cap.read()
        if not success:
            print("Lost connection to camera. Reconnecting...")
            cap.release()
            cv2.waitKey(2000)  # Wait 2 seconds before retry
            cap = cv2.VideoCapture(STREAM_URL)
            continue

        with lock:
            last_frame = frame.copy()


# Start the background camera thread immediately
cam_thread = threading.Thread(target=update_camera, daemon=True)
cam_thread.start()


def generate_frames(processed=False):
    while True:
        with lock:
            if last_frame is None:
                continue
            frame = last_frame.copy()

        if processed:
            frame = line_detector.process_frame(frame)
            print("Frame processed")
            # except Exception as e:
            #     pass  # Fallback to raw frame if processing fails

        ret, buffer = cv2.imencode('.jpg', frame)
        if not ret:
            continue

        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')


@app.route('/video_feed')
def video_feed():
    return Response(generate_frames(processed=False),
                    mimetype='multipart/x-mixed-replace; boundary=frame')


@app.route('/video_feed/processed')
def video_feed_processed():
    return Response(generate_frames(processed=True),
                    mimetype='multipart/x-mixed-replace; boundary=frame')

@app.route('/control/set', methods=['POST'])
def control_set():
    global current_state

    try:
        data = request.get_json()
        current_state.update(data)

        print(f"Received Command: {current_state['command']}, State: {data}")
        return jsonify({'status': 'success', 'state': current_state})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 400

class MoveRequest(BaseModel):
    speed: float = 0.6
    duration: float = 0.6


def apply(req: MoveRequest):
    robot.speed = req.speed
    robot.duration = req.duration

@app.get("/")
def root():
    return {"ok": True}

@app.post("/move/forward")
def move_forward(req: MoveRequest):
    apply(req); robot.forward()
    return {"command": "forward"}

@app.post("/move/left")
def move_left(req: MoveRequest):
    apply(req); robot.left()
    return {"command": "left"}

@app.post("/move/right")
def move_right(req: MoveRequest):
    apply(req); robot.right()
    return {"command": "right"}

@app.post("/move/stop")
def move_stop():
    robot.stop()
    return {"command": "stop"}

if __name__ == '__main__':
    # Using threaded=True is okay now because they don't fight over the camera object
    app.run(host=HOST_IP, port=PORT, threaded=True)
