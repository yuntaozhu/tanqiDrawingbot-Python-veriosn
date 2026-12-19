from fastapi import FastAPI, Response, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from src.config import CORS_ALLOW_ORIGINS
from src.routes import router
from src.logger import setup_logger

logger = setup_logger("main")

app = FastAPI(
    title="Toddler Drawing Dreamer API",
    description="API for managing toddler drawing and interaction experiences.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    servers=[
        {"url": "https://tanqibot.up.railway.app", "description": "Production Server"}
    ]
)

@app.middleware("http")
async def log_requests(request: Request, call_next):
    import uuid
    import time
    from src.logger import set_trace_id

    # Extract existing Trace-ID or generate a new one
    trace_id = request.headers.get("X-Request-ID") or request.headers.get("X-Trace-ID") or uuid.uuid4().hex[:8]
    set_trace_id(trace_id)

    path = request.url.path
    is_polling = path in ["/api/device/v1/print-jobs", "/health", "/favicon.ico"]

    if not is_polling:
        logger.info(f"Incoming Request: {request.method} {path}")
        logger.debug(f"Request Headers for {path}: {dict(request.headers)}")

    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time

    if not is_polling:
        logger.info(f"Request completed: {request.method} {path} - Status: {response.status_code} - Duration: {duration:.3f}s")

    response.headers["X-Trace-ID"] = trace_id
    return response

_allow_all_origins = "*" in CORS_ALLOW_ORIGINS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if _allow_all_origins else CORS_ALLOW_ORIGINS,
    allow_credentials=not _allow_all_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception(f"Unhandled error on {request.method} {request.url.path}: {exc}")
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})

@app.on_event("startup")
async def startup_event():
    import asyncio
    import logging
    from src.database import initialize_db_schema

    startup_logger = logging.getLogger("uvicorn")
    try:
        initialize_db_schema()
        startup_logger.info("[STARTUP] Database schema initialized successfully.")
    except Exception as db_err:
        startup_logger.error(f"[STARTUP] Database schema initialization failed: {db_err}")

    async def run_cleanup_background():
        try:
            loop = asyncio.get_running_loop()
            from src.crud import cleanup_zero_vectors_in_db
            await asyncio.wait_for(
                loop.run_in_executor(None, cleanup_zero_vectors_in_db),
                timeout=5.0
            )
            startup_logger.info("[STARTUP] Database cleanup completed.")
        except asyncio.TimeoutError:
            startup_logger.warning("[STARTUP] Background cleanup task timed out!")
        except Exception as task_err:
            startup_logger.error(f"[STARTUP] Error during background cleanup: {task_err}")

    asyncio.create_task(run_cleanup_background())

@app.get("/")
async def root():
    return {"status": "ok", "message": "Toddler Drawing Dreamer API is running"}

@app.get("/health")
async def health_check():
    return {"status": "healthy"}

@app.get("/favicon.ico")
async def favicon():
    return Response(status_code=204)

# Include the routers
app.include_router(router)
