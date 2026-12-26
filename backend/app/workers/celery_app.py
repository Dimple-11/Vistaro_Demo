from celery import Celery

from app.core.config import settings

celery_app = Celery(
    "vistaro",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone=settings.MUSE_DEFAULT_TIMEZONE,
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_default_queue="default",
    task_default_retry_delay=15,
    task_routes={
        "app.workers.tasks.process_muse_job": {"queue": "default"},
        "app.workers.tasks.scheduler_tick": {"queue": "default"},
        "app.workers.tasks.dispatch_domain_events_tick": {"queue": "default"},
    },
    beat_schedule={
        "muse-scheduler-tick": {
            "task": "app.workers.tasks.scheduler_tick",
            "schedule": float(settings.MUSE_SCHEDULER_TICK_SECONDS),
        },
        "muse-outbox-dispatch-tick": {
            "task": "app.workers.tasks.dispatch_domain_events_tick",
            "schedule": 30.0,
        },
    },
)
