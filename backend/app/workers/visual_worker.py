"""Dedicated, resource-limited worker for opt-in visual reviews."""
from rq import Worker
from redis import Redis

from app.core.config import settings
from app.services.visual_review_jobs import QUEUE


def main():
    # RQ uses a blocking dequeue. Its socket must outlive the dequeue timeout.
    with Redis.from_url(settings.REDIS_QUEUE_URL, socket_connect_timeout=3,
                        health_check_interval=30) as redis:
        Worker([QUEUE], connection=redis).work()


if __name__ == "__main__":
    main()
