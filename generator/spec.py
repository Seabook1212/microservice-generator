"""Shared input boundary for CLI and HTTP."""

import json
import math
import re
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

MAX_BYTES = 1024 * 1024
Name = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{0,38}[a-z0-9]$|^[a-z]$")]
Identifier = Annotated[str, Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_]{0,45}$")]
TypeName = Literal["string", "int", "bool"]
RESERVED = {"gateway", "postgres", "redis", "jaeger", "kubernetes", "database-init"}


class Invalid(ValueError):
    def __init__(self, path, message, code="INVALID_SPEC"):
        self.detail = {"code": code, "path": path, "message": message}
        super().__init__(f"{path}: {message}")


def require(condition, path, message, code="INVALID_SPEC"):
    if not condition:
        raise Invalid(path, message, code)


class Loader(yaml.SafeLoader):
    def compose_node(self, parent, index):
        if self.check_event(yaml.AliasEvent):
            raise Invalid("$", "YAML aliases are disabled")
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        data = super().construct_mapping(node, deep=deep)
        require(len(data) == len(node.value), "$", "Duplicate YAML key")
        return data


def pairs(items):
    result = dict(items)
    require(len(result) == len(items), "$", "Duplicate JSON key")
    return result


def load(raw, *, json_only=False):
    require(len(raw) <= MAX_BYTES, "$", "Specification exceeds 1 MiB")
    try:
        value = (
            json.loads(raw, object_pairs_hook=pairs)
            if json_only
            else yaml.load(raw, Loader=Loader)
        )
        check_document(value)
        return value
    except Invalid:
        raise
    except (yaml.YAMLError, ValueError, RecursionError, OverflowError) as exc:
        raise Invalid("$", "Invalid or deeply nested input") from exc


def check_document(value, depth=0):
    require(depth <= 32, "$", "Input nesting exceeds 32 levels")
    if isinstance(value, dict):
        for k, v in value.items():
            require(isinstance(k, str), "$", "Use string keys")
            check_document(k, depth + 1)
            check_document(v, depth + 1)
    elif isinstance(value, list):
        for v in value:
            check_document(v, depth + 1)
    elif type(value) is int:
        require(-(2**63) <= value < 2**63, "$", "Integer exceeds 64-bit range")
    elif isinstance(value, str):
        require(
            len(value) <= 4096
            and "\x00" not in value
            and not re.search(r"[\ud800-\udfff]", value),
            "$",
            "Invalid string",
        )
    else:
        require(
            value is None
            or type(value) in (int, bool)
            or isinstance(value, float)
            and math.isfinite(value),
            "$",
            "Expected JSON values",
        )


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Defaults(Strict):
    language: Literal["python-fastapi"] = "python-fastapi"
    replicas: int = Field(1, ge=1, le=100)
    timeoutMs: int = Field(2000, ge=1, le=600000)


class Route(Strict):
    method: Literal["POST", "GET"]
    path: str = Field(
        pattern=r"^/api/([A-Za-z0-9_-]+|\{[A-Za-z][A-Za-z0-9_]*\})(/([A-Za-z0-9_-]+|\{[A-Za-z][A-Za-z0-9_]*\}))*$",
        max_length=256,
    )
    target: str
    successStatus: int = Field(200, ge=200, le=203)


class Gateway(Strict):
    type: Literal["envoy"] = "envoy"
    routes: list[Route] = Field(default_factory=list, max_length=512)


class Component(Strict):
    kind: Literal["postgres", "redis"]
    mode: Literal["shared"] = "shared"


class Table(Strict):
    component: Name
    owner: Name
    primaryKey: Identifier
    fields: dict[Identifier, TypeName] = Field(min_length=1, max_length=48)
    seedRows: list[dict] = Field(default_factory=list)


class Operation(Strict):
    input: dict[Identifier, TypeName] = Field(max_length=48)
    constraints: dict[Identifier, dict[Literal["min", "max", "minLength"], int]] = (
        Field(default_factory=dict)
    )
    steps: list[dict] = Field(max_length=64)
    result: dict[Identifier, object] = Field(min_length=1, max_length=48)


class Service(Strict):
    operations: dict[Identifier, Operation] = Field(min_length=1, max_length=32)


class Check(Strict):
    id: Identifier
    field: Identifier
    rule: Literal["between", "oneOf"]
    min: int | None = None
    max: int | None = None
    values: list[str] | None = None


class Topology(Strict):
    kind: Literal["chain", "star", "tree", "layered-dag", "random-dag", "custom"]
    preset: Literal["order-review", "regional-checkout", "partition-review"] = (
        "order-review"
    )
    serviceCount: int = Field(ge=1, le=500)
    entryServiceCount: int = Field(1, ge=1, le=500)
    edgeCount: int | None = Field(None, ge=0, le=3000)
    maxDepth: int | None = Field(None, ge=0)
    maxFanIn: int | None = Field(None, ge=0)
    maxFanOut: int | None = Field(None, ge=0)
    branchingFactor: int | None = Field(None, ge=1)
    layerCount: int | None = Field(None, ge=1, le=500)
    layerWidths: list[int] | None = None
    execution: Literal["sequential", "parallel", "mixed"] = "sequential"
    maxServicesPerRequest: int | None = Field(None, ge=1)
    maxCallsPerRequest: int | None = Field(None, ge=0)
    checks: list[Check] | None = Field(None, max_length=1000)
    nodes: list[Name] | None = None
    edges: list[list[Name]] | None = Field(None, max_length=3000)


class Partitions(Strict):
    region: int
    zone: int
    warehouse: int


class Business(Strict):
    domain: Literal["ecommerce"]
    regions: int = Field(ge=1, le=99)
    zonesPerRegion: int = Field(ge=1, le=99)
    warehousesPerZone: int = Field(ge=1, le=99)
    partitions: Partitions


class Counts(Strict):
    Customer: int = Field(ge=1, le=100000)
    Product: int = Field(ge=1, le=100000)
    Order: int = Field(ge=0, le=100000)


class Dataset(Strict):
    seed: int = 42
    entities: Counts


class Spec(Strict):
    apiVersion: Literal["bench/v1alpha1"]
    name: Name
    seed: int = 42
    defaults: Defaults = Field(default_factory=Defaults)
    gateway: Gateway = Field(default_factory=Gateway)
    topology: Topology | None = None
    services: dict[Name, Service] | None = Field(None, min_length=1, max_length=500)
    business: Business | None = None
    components: dict[Name, Component] = Field(default_factory=dict)
    tables: dict[Identifier, Table] = Field(default_factory=dict)
    dataset: Dataset | None = None


def parse(raw):
    try:
        s = Spec.model_validate(raw)
    except ValidationError as e:
        err = e.errors()[0]
        raise Invalid(".".join(map(str, err["loc"])) or "$", err["msg"]) from e
    require(
        bool(s.services) != bool(s.topology),
        "$",
        "Specify exactly one of services and topology",
    )
    require(
        s.name not in {"default", "kube-system", "kube-public", "kube-node-lease"}
        and not s.name.startswith("kube-"),
        "name",
        "Choose an isolated application namespace",
    )
    regional = s.topology and s.topology.preset == "regional-checkout"
    if regional:
        require(
            s.business and s.dataset,
            "business",
            "Regional checkout requires business and dataset",
        )
    else:
        require(
            not s.business and not s.dataset,
            "business",
            "Only regional checkout accepts business and dataset",
        )
    if s.topology:
        require(not s.tables, "tables", "Presets determine their own tables")
    kinds = [c.kind for c in s.components.values()]
    require(
        len(kinds) == len(set(kinds)),
        "components",
        "Only one shared component per kind is supported",
    )
    return s
