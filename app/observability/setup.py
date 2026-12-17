import logging

from fastapi import FastAPI

logger = logging.getLogger(__name__)


class ObservabilityManager:
    def __init__(self, service_name: str) -> None:
        self._service_name = service_name
        self._obs = None

    def start(self) -> None:
        # Fail-open: a missing SDK or unreachable platform must never stop the service.
        try:
            from svn_obskit import Observability

            self._obs = Observability(self._service_name).initialize()
        except Exception:
            logger.warning("observability disabled", exc_info=True)

    def stop(self) -> None:
        if self._obs is None:
            return
        try:
            self._obs.shutdown()
        except Exception:
            logger.warning("observability shutdown failed", exc_info=True)

    def add_middleware(self, app: FastAPI) -> None:
        try:
            from svn_obskit.middleware.fastapi import ObservabilityMiddleware

            app.add_middleware(ObservabilityMiddleware, service_name=self._service_name)
        except Exception:
            logger.warning("observability middleware disabled", exc_info=True)
