# DeepAlert Backend Tech Test

## Overview

This project implements a camera health monitoring system using a producer/consumer pattern. It reads RTSP camera details from a PostgreSQL database, checks the health of each camera every minute, and publishes the results to a Redis queue for consumption.

---

## Project Structure

```
DeepAlertAssessment/
├── producer/
│   ├── main.py          # Health check scheduler and queue publisher
│   └── database.py      # PostgreSQL connection and camera queries
├── consumer/
│   └── main.py          # Queue listener and status output
├── docker-compose.yml   # PostgreSQL, RTSP simulator, and Redis
├── requirements.txt     # All Python dependencies
├── .env                 # Environment configuration
├── .gitignore
└── README.md
```

---

## Prerequisites

- Docker Desktop
- Python 3.10+
- TCP ports 5432, 8554, 8080, 6379 free

---

## Setup

**1. Install dependencies**

```bash
pip install -r requirements.txt
```

**2. Configure environment**

A `.env` file is included in the repository with all required configuration values. Update them if your environment differs from the defaults.

**3. Start Docker services**

```bash
docker compose up -d
```

This starts:
- PostgreSQL on port 5432 (cameras database)
- RTSP stream simulator on port 8554
- Redis on port 6379

---

## Running

Open two terminals from the project root.

**Terminal 1 — Producer:**
```bash
python -u producer/main.py
```

**Terminal 2 — Consumer:**
```bash
python -u consumer/main.py
```

Press `Ctrl+C` in each terminal to stop.

---

## Expected Camera Statuses

| Camera | Status |
|--------|--------|
| 1–4 | `online` (always) |
| 5   | `online` / `offline` (alternates every 5 minutes) |
| 6–8 | `unauthenticated` (wrong credentials in DB) |
| 9–10 | `offline` (malformed/missing details in DB) |

---

## How It Works

### Producer

The producer runs every minute and for each camera in the database:

1. **TCP reachability check** — connection to confirm the host is up
2. **Credential check** — if no credentials are present in the URL, the camera is marked offline immediately
3. **RTSP DESCRIBE** — sends a lightweight RTSP protocol request and reads the response code:
   - `200 OK` → proceed to try and pull a frame
   - `401 Unauthorized` → marked as `unauthenticated`
   - `404 / no response` → marked as `offline`
4. **Frame pull** — uses OpenCV to open the RTSP stream and read one frame in a background thread with a hard timeout. If a frame with pixel data is received the camera is `online`, otherwise `offline`.

Each result is pushed to the Redis queue as a JSON message containing:
`id`, `name`, `rtsp_url`, `host`, `port`, `status`, `checked_at`

### Consumer

The consumer actively listens on the Redis queue using `BRPOP` (blocking pop), which waits efficiently for messages without polling. Then each message is printed to the terminal as it arrives.

---

## Design Decisions

### Language — Python
Python was chosen because it is the language that I have experience in from the choices listed in the assessment brief and from investigation it has some good libraries that I have made us of like the following (`psycopg2`, `opencv-python`, `redis`).

### Queue — Redis (LPUSH / BRPOP)
Redis was chosen because:
- It is lightweight and trivial to add to the existing docker-compose
- The LPUSH / BRPOP list pattern is a well-understood producer/consumer model
- It is production-grade — in a real system the consumer could run on a separate machine
- It is a product that I have a bit of knowledge on as some of the products that I currently work on use Redis

### RTSP Health Check

**RTSP DESCRIBE + OpenCV frame pull**
A raw RTSP DESCRIBE request is sent over a TCP socket first. RTSP uses HTTP-like response codes, so the result is unambiguous:
- `401` → wrong credentials → `unauthenticated`
- `404` → stream does not exist → `offline`
- `200` → stream exists and credentials are valid → proceed to frame pull

OpenCV is used only for the frame pull on streams that passed the DESCRIBE check. The frame pull runs in a daemon thread with a configurable timeout (`FRAME_PULL_TIMEOUT`) to prevent blocking.

### URL Parsing — urlparse with regex fallback
Python's standard `urlparse` is used first. Cameras 7 and 8 have malformed URLs in the database where the `@` separator between credentials and hostname is missing (e.g. `rtsp://admin:incorrectlocalhost:8554/cam7`), which causes `urlparse` to raise a `ValueError`. A regex fallback parser was added that searches the netloc for a recognisable `hostname:port` pattern and reconstructs the credentials from the prefix. This correctly identifies these cameras as having wrong credentials (`unauthenticated`) rather than being unreachable (`offline`).

### Configuration — `.env` file
All configuration values (database credentials, Redis URL, queue name, timeouts) are stored in a `.env` file and loaded via `python-dotenv`. No default values are hardcoded in the application — if a value is missing the application fails explicitly, preventing silent misconfiguration.

---

## AI Usage

This project was built with the assistance of Claude (claude-sonnet-4-6) via Claude Code. The following prompts were used throughout development:

1. *"Install Python, pip, psycopg2-binary, opencv-python, redis, schedule, and python-dotenv onto this computer"*
2. *"Create an empty Python project in the following folder: C:\Dev and I would like to call this project: DeepAlertAssessment"*
3. *"Give me an example for connecting to a postgreSQL database using Python"*
4. *"Write me a Select query to get the ID, Name, and rtsp_url from the cameras table and return the selected camera data in a list"*
5. *"Assist me with writing a fallback regex to extract the host, port, camera path, username, and password from the rtsp_url, since camera 7 and 8 have malformed URLs"*
6. *"I would like to get the Status codes back from the RTSP server to determine if the stream exists or the credentials are correct, write me a lightweight request using the information we have available"*
7. *"Using OpenCV, assist me with pulling a frame from the stream using the rtsp_url, and return true if a frame was received and false in not"*
8. *"I am using redis to add the camera's information and status to a queue named (camera_status), provide me an example of a simple implementation"*
9. *"Assist me with adding redis to the docker-compose.yml file"*
10. *"Provide me an example of a simple implementation to read from a redis queue"*
11. *"I would like the messages that gets sent to the queue to be more verbose, so lets add the host, port, status, and time the camera was checked"*
12. *"Create a gitignore file to exclude the .pyc files"*
13. *"Assist me with a ReadMe file, stating all the libraries used, a setup procedure to install all the required libraries on a computer, and document how to run the program"*