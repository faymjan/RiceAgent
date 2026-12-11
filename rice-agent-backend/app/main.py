import logging
import threading

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from app.services.public_response_safety import PublicJSONResponse as JSONResponse

from app.core.config import settings
from app.services import search_service
from app.routers import (
    agronomic_rules,
    agent_algorithm_tools,
    agent_workspace,
    algorithm_registry,
    algorithm_results,
    algorithms,
    auth,
    chat_file_import_drafts,
    chat_files,
    eval,
    farm_operations,
    fertilizer_records,
    fields,
    health,
    imagery,
    knowledge,
    rag,
    rice_varieties,
    rules,
    search,
    speech,
    soil,
    web_evidence,
)

logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s %(levelname)s %(name)s — %(message)s",
)

app = FastAPI(
    default_response_class=JSONResponse,
    title="rice-agent-backend",
    version=settings.app_version,
    docs_url="/docs",
    redoc_url="/redoc",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        # `vite preview` is the local production-bundle entry point.  Keeping
        # it alongside the fixed development port prevents a production bundle
        # auth bootstrap from being rejected by CORS before it can restore the
        # existing HttpOnly backend session.
        "http://localhost:4173",
        "http://127.0.0.1:4173",
        "http://localhost:58194",
        "http://127.0.0.1:58194",
        "http://localhost:58195",
        "http://127.0.0.1:58195",
    ],
    allow_origin_regex=r"^http://(localhost|127\.0\.0\.1):581\d{2}$",
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)

app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(auth.router, prefix="/api", tags=["auth"])
app.include_router(agronomic_rules.router, prefix="/api", tags=["agronomic-rules"])
app.include_router(search.router, prefix="/api", tags=["search"])
app.include_router(rag.router, prefix="/api", tags=["rag"])
app.include_router(rice_varieties.router, prefix="/api", tags=["rice-varieties"])
app.include_router(chat_files.router, prefix="/api", tags=["chat-files"])
app.include_router(chat_file_import_drafts.router, prefix="/api", tags=["chat-file-import-drafts"])
app.include_router(speech.router, prefix="/api", tags=["speech"])
app.include_router(web_evidence.router, prefix="/api", tags=["web-evidence"])
app.include_router(agent_algorithm_tools.router, prefix="/api", tags=["agent-algorithm-tools"])
app.include_router(agent_workspace.router, prefix="/api", tags=["agent-workspace"])
app.include_router(rules.router, prefix="/api", tags=["rules"])
app.include_router(eval.router, prefix="/api", tags=["eval"])
app.include_router(algorithm_registry.router, prefix="/api", tags=["algorithm-registry"])
app.include_router(algorithm_results.router, prefix="/api", tags=["algorithm-results"])
app.include_router(algorithms.router, prefix="/api", tags=["algorithms"])
app.include_router(imagery.router, prefix="/api", tags=["imagery"])
app.include_router(knowledge.router, prefix="/api", tags=["knowledge"])
app.include_router(soil.router, prefix="/api", tags=["soil"])
app.include_router(fields.router, prefix="/api", tags=["fields"])
app.include_router(farm_operations.router, prefix="/api", tags=["farm-operations"])
app.include_router(fertilizer_records.router, prefix="/api", tags=["fertilizer-records"])


@app.on_event("startup")
async def warmup_rag_embedding_model() -> None:
    if not settings.rag_preload_embedding_model:
        return

    def _warmup() -> None:
        search_service.warmup_embedding_model()

    threading.Thread(target=_warmup, name="rag-embedding-warmup", daemon=True).start()


from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler


@app.exception_handler(RequestValidationError)
async def safe_weather_validation_error(request: Request, exc: RequestValidationError):
    if request.url.path.startswith('/api/agent/algorithm-tools/weather-authority/'):
        # Pydantic errors can echo rejected raw input, including an accidental key.
        return JSONResponse(status_code=422, content={'detail':'WEATHER_REFERENCE_ONLY_INVALID_REQUEST'})
    response = await request_validation_exception_handler(request, exc)
    import json
    return JSONResponse(status_code=response.status_code, content=json.loads(response.body))


from starlette.exceptions import HTTPException as StarletteHTTPException


@app.exception_handler(StarletteHTTPException)
async def safe_http_error(request: Request, exc: StarletteHTTPException):
    return JSONResponse(status_code=exc.status_code, content={'detail': exc.detail}, headers=exc.headers)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logging.getLogger(__name__).exception("Unhandled error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={
            "error": "internal_server_error",
            "detail": "The request could not be completed. Technical details were recorded internally.",
        },
    )
