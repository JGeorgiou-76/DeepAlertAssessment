import os
import re
import json
import time
import socket
import base64
import threading
import cv2
import redis
import schedule
from datetime import datetime, timezone
from urllib.parse import urlparse
from dotenv import load_dotenv
from database import get_cameras

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL")
QUEUE_NAME = os.getenv("QUEUE_NAME")
FRAME_PULL_TIMEOUT = int(os.getenv("FRAME_PULL_TIMEOUT"))

redis_client = redis.from_url(REDIS_URL)


def main():
    # Run immediately on startup, then every minute
    check_all_cameras()
    schedule.every(1).minutes.do(check_all_cameras)

    while True:
        schedule.run_pending()
        time.sleep(1)


def check_all_cameras():
    print("Checking camera health...")
    cameras = get_cameras()

    for camera in cameras:
        status, host, port = check_camera_health(camera["rtsp_url"])
        message = {
            "id": camera["id"],
            "name": camera["name"],
            "rtsp_url": camera["rtsp_url"],
            "host": host,
            "port": port,
            "status": status,
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }
        redis_client.lpush(QUEUE_NAME, json.dumps(message))
        print(f"  [{camera['name']}] status={status} - pushed to queue")

    print("Done.\n")


def check_camera_health(rtsp_url):
    host, port, path, username, password = parse_rtsp_url(rtsp_url)

    if not host:
        return "offline", None, None

    # Step 1: Check TCP reachability before attempting RTSP
    if not is_host_reachable(host, port):
        return "offline", host, port

    # Step 2: If there are no credentials we cannot authenticate,
    # and cannot verify whether the stream exists.
    if not username or not password:
        return "offline", host, port

    # Step 3: Send RTSP DESCRIBE with Basic Auth credentials
    status_code = rtsp_describe(host, port, rtsp_url, username, password)

    if status_code == 401:
        return "unauthenticated", host, port

    if status_code != 200:
        # 404 (stream not found), None (no response), or any other code
        return "offline", host, port

    # Step 4: DESCRIBE returned 200 — now try to pull an actual frame.
    # If no frame is received the camera is considered offline.
    if pull_frame(rtsp_url):
        return "online", host, port
    else:
        return "offline", host, port


def parse_rtsp_url(url):
    """
    Parse an RTSP URL into (host, port, path, username, password).

    First attempts standard urlparse. If that raises a ValueError (e.g. a
    malformed URL where the '@' separator between credentials and host is
    missing), falls back to a regex parser that searches the netloc for a
    recognisable host:port pattern and treats everything before it as the
    credential prefix.

    Example of malformed input handled by the fallback:
      rtsp://admin:incorrectlocalhost:8554/cam7
      -> host=localhost, port=8554, user=admin, pass=incorrect, path=/cam7
    """
    try:
        parsed = urlparse(url)
        return (
            parsed.hostname,
            parsed.port or 554,
            parsed.path or "/",
            parsed.username,
            parsed.password,
        )
    except ValueError:
        pass

    # Fallback regex parser for malformed URLs
    match = re.match(r'^rtsp://([^/]+)(/.+)?$', url)
    if not match:
        return None, None, None, None, None

    netloc = match.group(1)
    path = match.group(2) or "/"

    # Find a hostname:port pattern at the end of the netloc
    host_port = re.search(r'(localhost|\d{1,3}(?:\.\d{1,3}){3}):(\d+)$', netloc)
    if not host_port:
        return None, None, None, None, None

    host = host_port.group(1)
    port = int(host_port.group(2))

    # The credential prefix sits before the hostname (e.g. "admin:incorrect")
    prefix = netloc[:host_port.start()]
    colon = prefix.find(':')
    if colon >= 0:
        username = prefix[:colon] or None
        password = prefix[colon + 1:] or None
    else:
        username = prefix or None
        password = None

    return host, port, path, username, password


def is_host_reachable(host, port, timeout=5):
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        sock.close()
        return True
    except (socket.timeout, ConnectionRefusedError, OSError):
        return False


def rtsp_describe(host, port, rtsp_url, username=None, password=None, timeout=5):
    """
    Send a raw RTSP DESCRIBE request and return the integer status code.
    Includes Basic Auth credentials in the Authorization header if provided.
    Returns the status code (e.g. 200, 401, 404) or None on failure.
    """
    headers = "CSeq: 1\r\nUser-Agent: DeepAlert-HealthChecker/1.0\r\n"

    if username and password:
        encoded = base64.b64encode(f"{username}:{password}".encode()).decode()
        headers += f"Authorization: Basic {encoded}\r\n"

    request = f"DESCRIBE {rtsp_url} RTSP/1.0\r\n{headers}\r\n"

    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        sock.sendall(request.encode())
        sock.settimeout(timeout)
        response = sock.recv(1024).decode("utf-8", errors="ignore")
        sock.close()
    except Exception:
        return None

    # Response first line looks like: "RTSP/1.0 200 OK"
    first_line = response.split("\r\n")[0] if response else ""
    parts = first_line.split(" ", 2)
    if len(parts) < 2:
        return None

    try:
        return int(parts[1])
    except ValueError:
        return None
        

def pull_frame(rtsp_url):
    """
    Attempts to pull a frame from the RTSP stream within FRAME_PULL_TIMEOUT
    seconds. Returns True if a frame was received, False if the thread timed
    out or OpenCV could not read a frame.
    """
    result = [False]
    thread = threading.Thread(target=try_pull_frame, args=(rtsp_url, result), daemon=True)
    thread.start()
    thread.join(timeout=FRAME_PULL_TIMEOUT)
    return result[0]

def try_pull_frame(rtsp_url, result):
    """
    Runs in a thread. Attempts to open the RTSP stream with OpenCV and read
    one frame. Writes True into result[0] if a frame with pixel data is
    received, False otherwise.
    """
    cap = cv2.VideoCapture(rtsp_url, cv2.CAP_FFMPEG)
    if not cap.isOpened():
        cap.release()
        result[0] = False
        return
    ret, frame = cap.read()
    cap.release()
    result[0] = ret and frame is not None


if __name__ == "__main__":
    main()
