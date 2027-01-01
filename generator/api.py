from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from .planner import plan
from .render import archive, render
from .spec import MAX_BYTES, Invalid, Spec, load
from .topology import KINDS

app = FastAPI(title="Microservice Generator", version="0.1.0")


@app.exception_handler(Invalid)
async def invalid(request, exc):
    return JSONResponse(exc.detail, status_code=422)


async def read(request):
    raw = bytearray()
    async for chunk in request.stream():
        raw.extend(chunk)
        if len(raw) > MAX_BYTES:
            raise Invalid("$", "Specification exceeds 1 MiB")
    return await run_in_threadpool(lambda: plan(load(bytes(raw), json_only=True)))


body = {
    "requestBody": {
        "required": True,
        "content": {
            "application/json": {
                "schema": {"type": "object"},
                "example": {
                    "apiVersion": "bench/v1alpha1",
                    "name": "review-demo",
                    "topology": {"kind": "tree", "serviceCount": 5},
                },
            }
        },
    }
}


@app.get("/v1/schema")
def schema():
    return Spec.model_json_schema()


@app.get("/v1/topologies")
def kinds():
    return KINDS


@app.get("/v1/domains")
def domains():
    return ["ecommerce"]


@app.get("/v1/service-types")
def roles():
    return [
        "checkout",
        "catalog",
        "warehouse",
        "region",
        "zone",
        "review",
        "validator",
        "partition-validator",
    ]


@app.get("/v1/operations")
def operations():
    return ["call", "parallel", "require", "selectOne", "cachedSelect", "insert"]


@app.post("/v1/validate", openapi_extra=body)
async def validate(request: Request):
    return (await read(request)).report["stats"]


@app.post("/v1/plan", openapi_extra=body)
async def preview(request: Request):
    return (await read(request)).report


@app.post("/v1/generate", openapi_extra=body, response_class=Response)
async def generate(request: Request):
    model = await read(request)
    data = await run_in_threadpool(lambda: archive(render(model)))
    return Response(
        data,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{model.s.name}.zip"'},
    )
