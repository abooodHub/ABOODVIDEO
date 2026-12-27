"""Priority ordering for the shared RQ transcode and package queue."""
import logging

from redis.exceptions import WatchError
from rq import Queue
from rq.job import Job

logger = logging.getLogger(__name__)
TRANSCODE_FUNCTION = "app.workers.transcode_worker.process_transcode_job"


def order_transcode_queue(queue: Queue) -> None:
    """Sort transcodes by priority while retaining package positions and FIFO ties.

    WATCH prevents replacing a queue that a worker has changed meanwhile.
    """
    connection = queue.connection
    for _ in range(8):
        try:
            with connection.pipeline() as pipe:
                pipe.watch(queue.key)
                ids = pipe.lrange(queue.key, 0, -1)
                if len(ids) < 2:
                    return
                job_ids = [value.decode() if isinstance(value, bytes) else value for value in ids]
                jobs = Job.fetch_many(job_ids, connection=connection)
                positions = []
                for index, job in enumerate(jobs):
                    if job and job.func_name == TRANSCODE_FUNCTION:
                        positions.append(index)
                ordered = sorted(positions, key=lambda i: int(jobs[i].meta.get("abv_priority", 0)), reverse=True)
                replacement = list(ids)
                for destination, source in zip(positions, ordered):
                    replacement[destination] = ids[source]
                if replacement == ids:
                    return
                pipe.multi()
                pipe.delete(queue.key)
                pipe.rpush(queue.key, *replacement)
                pipe.execute()
                return
        except WatchError:
            continue
    logger.warning("Transcode queue changed repeatedly during priority ordering")


def enqueue_transcode(queue: Queue, job_id: str, priority: int, timeout: int):
    job = queue.enqueue(
        TRANSCODE_FUNCTION, job_id, job_timeout=timeout,
        meta={"abv_priority": priority},
    )
    if priority == 0:
        return job
    try:
        order_transcode_queue(queue)
    except Exception:
        # The job is already enqueued. Never mark it failed because ordering failed.
        logger.exception("Unable to reorder the transcode queue")
    return job


def update_queued_priority(queue: Queue, job_id: str, priority: int) -> bool:
    ids = queue.get_job_ids()
    for job in Job.fetch_many(ids, connection=queue.connection):
        if job and job.func_name == TRANSCODE_FUNCTION and job.args and job.args[0] == job_id:
            job.meta["abv_priority"] = priority
            job.save_meta()
            order_transcode_queue(queue)
            return job.id in queue.get_job_ids()
    return False
