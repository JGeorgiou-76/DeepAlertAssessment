import os
import json
import redis
from dotenv import load_dotenv

load_dotenv()

REDIS_URL = os.getenv("REDIS_URL")
QUEUE_NAME = os.getenv("QUEUE_NAME")

redis_client = redis.from_url(REDIS_URL)


def main():
    print(f"Consumer listening on queue: {QUEUE_NAME}\n")

    while True:
        # BRPOP blocks until a message is available, then returns (queue_name, message)
        _, raw = redis_client.brpop(QUEUE_NAME)
        message = json.loads(raw)
        print_message(message)


def print_message(message):
    print(
        f" [Camera {message['id']}]"
        f" name={message['name']}"
        f" host={message['host']}:{message['port']}"
        f" rtsp_url={message['rtsp_url']}"
        f" status={message['status']}"
        f" checked_at={message['checked_at']}"
    )


if __name__ == "__main__":
    main()
