from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response


def register_cache_control(application: FastAPI) -> None:
    def _is_frontend_static_path(path: str) -> bool:
        if path in {"/", "/index.html"}:
            return True
        if path.startswith("/js/") or path.startswith("/css/"):
            return True
        return path.endswith(".html")

    @application.middleware("http")
    async def frontend_cache_control_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)
        if request.method in {"GET", "HEAD"} and _is_frontend_static_path(
            request.url.path
        ):
            response.headers["Cache-Control"] = (
                "no-store, no-cache, must-revalidate, max-age=0"
            )
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response
