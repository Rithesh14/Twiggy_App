"""Poll durable PostgreSQL jobs without overlapping batches or holding a connection asleep."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from time import monotonic

from sqlalchemy import Engine, text
from starlette.concurrency import run_in_threadpool

from .logs import log


@dataclass
class WorkerHealth:
    last_success: float | None = None

    def healthy(self) -> bool:
        return self.last_success is not None and monotonic() - self.last_success < 10


@asynccontextmanager
async def order_worker(engine: Engine, *, silent: bool) -> AsyncGenerator[WorkerHealth]:
    stop = asyncio.Event()
    health = WorkerHealth()
    started = asyncio.Event()

    def advance() -> None:
        with engine.begin() as db:
            db.execute(text("select twiggy.advance_orders()"))

    async def poll() -> None:
        while not stop.is_set():
            try:
                await run_in_threadpool(advance)
                health.last_success = monotonic()
            except Exception:
                health.last_success = None
                if not silent:
                    log.error("order_poll_failed")
            finally:
                started.set()
            try:
                await asyncio.wait_for(stop.wait(), timeout=1)
            except TimeoutError:
                pass

    task = asyncio.create_task(poll())
    try:
        await started.wait()
        yield health
    finally:
        stop.set()
        await task
