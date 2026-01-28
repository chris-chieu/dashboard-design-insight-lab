import traceback
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from .config import conf
from .logger import logger


def add_exception_handlers(app: FastAPI):
    """Add exception handlers for HTTP exceptions and unhandled errors."""
    
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        """Handle HTTP exceptions with full logging."""
        # Log full details for errors (especially 500s)
        if exc.status_code >= 500:
            logger.error(
                f"HTTP {exc.status_code} error on {request.method} {request.url.path}: {exc.detail}"
            )
        elif exc.status_code >= 400:
            logger.warning(
                f"HTTP {exc.status_code} on {request.method} {request.url.path}: {exc.detail}"
            )
        else:
            logger.info(
                f"HTTP {exc.status_code} on {request.method} {request.url.path}"
            )
        
        if exc.status_code == 404:
            path = request.url.path
            accept = request.headers.get("accept", "")

            is_api = path.startswith(conf.api_prefix)
            is_get_page_nav = request.method == "GET" and "text/html" in accept

            # Heuristic: if the last path segment looks like a file (has a dot), don't SPA-fallback
            looks_like_asset = "." in path.split("/")[-1]

            if (not is_api) and is_get_page_nav and (not looks_like_asset):
                # Let the SPA router handle it
                return FileResponse(conf.static_assets_path / "index.html")
        
        # Return the original HTTP error with full detail
        return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)

    async def unhandled_exception_handler(request: Request, exc: Exception):
        """Handle unhandled exceptions with full traceback logging."""
        # Log the full traceback for debugging
        tb_str = traceback.format_exception(type(exc), exc, exc.__traceback__)
        logger.error(
            f"Unhandled exception on {request.method} {request.url.path}:\n"
            f"{''.join(tb_str)}"
        )
        
        # Return a 500 error with the exception message
        return JSONResponse(
            {"detail": f"Internal server error: {str(exc)}"},
            status_code=500
        )

    app.exception_handler(StarletteHTTPException)(http_exception_handler)
    app.exception_handler(Exception)(unhandled_exception_handler)


# Backward compatibility alias
def add_not_found_handler(app: FastAPI):
    """Deprecated: Use add_exception_handlers instead."""
    add_exception_handlers(app)
