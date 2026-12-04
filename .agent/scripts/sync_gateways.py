#!/usr/bin/env python3
"""Deterministic generator for `.agent/gateways/*.md` from live project code.

Usage:
    .venv/bin/python .agent/scripts/sync_gateways.py
    .venv/bin/python .agent/scripts/sync_gateways.py --only api_web
    .venv/bin/python .agent/scripts/sync_gateways.py --check
"""

from __future__ import annotations

import argparse
import ast
import inspect
import re
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
GATEWAYS_DIR = ROOT / ".agent" / "gateways"
API_DIR = ROOT / "all_in_one_api"
DBT_DIR = ROOT / "all_in_one_dbt" / "hf_models"
ORCH_PKG_DIR = ROOT / "all_in_one_orchestration" / "all_in_one_orchestration"


# Human-curated API access patterns per dbt model (cannot be inferred from dbt YAML alone).
# Keeps dbt_worker aware of which columns FastAPI filters/sorts on at 3.28M-row scale.
DBT_API_ACCESS_PATTERNS: dict[str, str] = {
    "fct_model_metrics": (
        "`WHERE is_current=TRUE` + `model_id ILIKE '%...%'` / `pipeline_tag` / `library_name` / "
        "`license` / `gated_status` + `ORDER BY downloads|likes|last_modified DESC`; "
        "history: `WHERE model_id=? ORDER BY dbt_valid_from DESC, last_modified DESC LIMIT N`; "
        "summary: `COUNT(DISTINCT model_id), SUM(downloads), COUNT(DISTINCT fk_author_id) WHERE is_current=TRUE`"
    ),
    "dim_author": "`JOIN ON pk_author_id WHERE author=?` (`GET /authors/{author}/models`)",
    "int_model_tags": "`WHERE model_id=? ORDER BY tag ASC LIMIT 500` (`GET /models/metadata/{id}`)",
    "int_model_language": "`WHERE model_id=? ORDER BY language ASC LIMIT 500` (`GET /models/metadata/{id}`)",
    "int_model_dataset": "`WHERE model_id=? ORDER BY dataset ASC LIMIT 500` (`GET /models/metadata/{id}`)",
    "mart_author_leaderboard": (
        "`WHERE author ILIKE '%...%'` + `ORDER BY rank_by_downloads ASC` / "
        "`rank_by_likes ASC` / `total_models DESC, rank_by_downloads ASC` (~661K rows)"
    ),
    "mart_license_distribution": "`ORDER BY rank_by_downloads ASC` (`GET /analytics/licenses`)",
    "mart_pipeline_overview": "`ORDER BY rank_by_downloads ASC` (`GET /analytics/pipelines`)",
    "mart_tag_popularity": "`WHERE tag IS NOT NULL ORDER BY rank_by_downloads ASC` (`GET /analytics/tags`)",
    "mart_global_summary": "`SELECT * LIMIT 1` (`GET /analytics/summary`, single-row pre-aggregated KPIs)",
}


def _load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


# ---------------------------------------------------------------------------
# 1. pipeline_dbt_gateway.md  (Extracting / Dagster -> dbt)
# ---------------------------------------------------------------------------
def _parse_dagster_assets(assets_py: Path) -> tuple[list[dict[str, str]], list[tuple[str, str]]]:
    source = assets_py.read_text(encoding="utf-8")
    tree = ast.parse(source)
    assets: list[dict[str, str]] = []

    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        for dec in node.decorator_list:
            if not (isinstance(dec, ast.Call) and isinstance(dec.func, ast.Name) and dec.func.id == "asset"):
                continue
            kw: dict[str, str] = {}
            for k in dec.keywords:
                if k.arg:
                    kw[k.arg] = ast.unparse(k.value)
            prefix = kw.get("key_prefix", "[]")
            name = kw.get("name", f'"{node.name}"').strip("\"'")
            key_list = ast.literal_eval(prefix) if prefix.startswith("[") else []
            full_key = key_list + [name]
            assets.append(
                {
                    "func": node.name,
                    "key": str(full_key).replace("'", '"'),
                    "group": kw.get("group_name", "—").strip("\"'"),
                    "deps": kw.get("deps", "—"),
                }
            )

    ddl_match = re.search(
        r"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+raw\.models_raw\s*\((.*?)\);",
        source,
        flags=re.IGNORECASE | re.DOTALL,
    )
    columns: list[tuple[str, str]] = []
    if ddl_match:
        for line in ddl_match.group(1).splitlines():
            clean = line.strip().rstrip(",")
            if not clean:
                continue
            parts = clean.split()
            if len(parts) >= 2:
                columns.append((parts[0], " ".join(parts[1:])))

    return assets, columns


def build_pipeline_dbt_gateway() -> str:
    assets_py = ORCH_PKG_DIR / "assets.py"
    assets, columns = _parse_dagster_assets(assets_py)

    asset_lines = "\n".join(
        f"{a['func']:<12} key={a['key']}  group={a['group']}  deps={a['deps']}"
        for a in assets
    )
    col_sig = ", ".join(f"{col}:{dtype}" for col, dtype in columns)

    return f"""# Pipeline -> dbt Gateway (`pipeline_dbt_gateway.md`)

> Auto-synced: `.venv/bin/python .agent/scripts/sync_gateways.py --only pipeline`
> Writer: `orchestration_worker` | Reader: `dbt_worker` | Flow: Data Extracting -> Dagster Ingestion -> dbt (live state)

## Rules
- CSV: UTF-8, `DELIMITER ','`, `HEADER true` ({len(columns)} cols, exact `COPY` order); `_format_field` normalizes list-typed HF fields (`license`, `base_model`, `language`, `datasets`, `tags`).
- Load mode: `TRUNCATE TABLE raw.models_raw` + `COPY ... FROM STDIN`.
- Container env: `DB_HOST=db`, `DB_PORT=5432`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DBT_PROFILES_DIR`, `CSV_PATH`, `LIMIT`, `TOKEN` (secret).

## Dagster Upstream Assets (`all_in_one_orchestration/all_in_one_orchestration/assets.py`)
```text
{asset_lines}
```

## Raw Table (`source('hf_models', 'hf_models_raw')`)
```text
raw.models_raw {{ {col_sig} }}
```
"""


# ---------------------------------------------------------------------------
# 2. dbt_orchestration_gateway.md  (dbt -> Dagster Orchestration)
# ---------------------------------------------------------------------------
def build_dbt_orchestration_gateway() -> str:
    dbt_proj = _load_yaml(DBT_DIR / "dbt_project.yml")
    sources = _load_yaml(DBT_DIR / "models" / "staging" / "_sources.yml")
    defs_src = (ORCH_PKG_DIR / "definitions.py").read_text(encoding="utf-8")

    cron_match = re.search(r'cron_schedule\s*=\s*["\']([^"\']+)["\']', defs_src)
    cron = cron_match.group(1) if cron_match else "0 0 * * 6"

    src_entry = (sources.get("sources") or [{}])[0]
    tbl_entry = (src_entry.get("tables") or [{}])[0]
    dagster_key = (
        tbl_entry.get("config", {}).get("meta", {}).get("dagster", {}).get("asset_key", [])
    )

    models_cfg = dbt_proj.get("models", {}).get(dbt_proj.get("name", "hf_models"), {})
    snaps_cfg = dbt_proj.get("snapshots", {}).get(dbt_proj.get("name", "hf_models"), {})
    marts_cfg = models_cfg.get("marts", {})
    fact_cfg = marts_cfg.get("fact", {})

    layer_lines = [
        f"snapshots        schema={snaps_cfg.get('+target_schema', 'snapshots')}  mat=snapshot(strategy={snaps_cfg.get('+strategy', '-')}, unique_key={snaps_cfg.get('+unique_key', '-')}, updated_at={snaps_cfg.get('+updated_at', '-')})  tags={snaps_cfg.get('+tags', [])}",
        f"staging          schema=dev        mat={models_cfg.get('+materialized', 'view')}  tags={models_cfg.get('staging', {}).get('+tags', [])}",
        f"intermediate     schema=dev        mat={models_cfg.get('intermediate', {}).get('+materialized', 'table')}  tags={models_cfg.get('intermediate', {}).get('+tags', [])}",
        f"marts/dimension  schema=dev        mat={marts_cfg.get('+materialized', 'table')}  tags={marts_cfg.get('dimension', {}).get('+tags', [])}",
        f"marts/fact       schema=dev        mat={fact_cfg.get('+materialized', 'incremental')}(unique_key={fact_cfg.get('+unique_key', '-')}, on_schema_change={fact_cfg.get('+on_schema_change', '-')})  tags={fact_cfg.get('+tags', [])}",
        f"marts/mart       schema=dev        mat={marts_cfg.get('+materialized', 'table')}  tags={marts_cfg.get('mart', {}).get('+tags', [])}",
    ]

    return f"""# dbt -> Orchestration Gateway (`dbt_orchestration_gateway.md`)

> Auto-synced: `.venv/bin/python .agent/scripts/sync_gateways.py --only dbt_orch`
> Writer: `dbt_worker` | Reader: `orchestration_worker` | Flow: Dagster <-> dbt return leg (asset graph/manifest, live state)

## Project & Dagster Contract
```text
project={dbt_proj.get('name')}  profile={dbt_proj.get('profile')}  dir=all_in_one_dbt/hf_models  packaged=all_in_one_orchestration/dbt-project
manifest=all_in_one_dbt/hf_models/target/manifest.json  cmds=[dbt deps, dbt build]  schedule="{cron}" (all_pipeline_job, AssetSelection.all())
sync_rule: dbt_worker runs `dbt parse` after model/source changes; orchestration_worker verifies `defs.resolve_asset_graph()`
```

## Lineage (`models/staging/_sources.yml`)
```text
source={src_entry.get('name')}.{tbl_entry.get('name')} ({src_entry.get('schema')}.{tbl_entry.get('identifier')}) -> dagster.asset_key={str(dagster_key).replace("'", '"')}
dag: hf_models_extracting -> hf_models_ingestion -> scd_hf_models_snapshot -> stg_models -> int_model_*|dim_author|fct_model_metrics -> mart_*
```

## Layers (`dbt_project.yml`)
```text
{chr(10).join(layer_lines)}
```
"""


# ---------------------------------------------------------------------------
# 3. dbt_api_gateway.md  (dbt -> FastAPI ORM + API Access Patterns)
# ---------------------------------------------------------------------------
_ORM_TYPE_SHORT = {
    "String": "str",
    "BigInteger": "bigint",
    "Integer": "int",
    "Numeric": "numeric",
    "Boolean": "bool",
    "DateTime": "datetime",
}


def _collect_dbt_versions() -> dict[str, tuple[str, str]]:
    yaml_files = [
        "models/marts/fact/_fct_models.yml",
        "models/marts/dimension/_dim_models.yml",
        "models/marts/mart/_mart_models.yml",
        "models/intermediate/_int_models.yml",
    ]
    versions: dict[str, tuple[str, str]] = {}
    for rel in yaml_files:
        data = _load_yaml(DBT_DIR / rel)
        for m in data.get("models") or []:
            name = m.get("name")
            if name:
                versions[name] = (str(m.get("latest_version", "1")), rel)
    return versions


def _collect_dbt_indexes() -> dict[str, list[str]]:
    dbt_proj = _load_yaml(DBT_DIR / "dbt_project.yml")
    models_cfg = dbt_proj.get("models", {}).get(dbt_proj.get("name", "hf_models"), {})
    fact_indexes = models_cfg.get("marts", {}).get("fact", {}).get("+indexes") or []
    formatted = [
        f"{idx.get('type', 'btree')}({', '.join(idx.get('columns', []))})"
        for idx in fact_indexes
    ]
    return {"fct_model_metrics": formatted}


def build_dbt_api_gateway() -> str:
    if str(API_DIR) not in sys.path:
        sys.path.insert(0, str(API_DIR))
    import data_models  # type: ignore  # noqa: PLC0415

    versions = _collect_dbt_versions()
    indexes_by_model = _collect_dbt_indexes()

    orm_classes = [
        data_models.ModelMetrics,
        data_models.Author,
        data_models.ModelTag,
        data_models.ModelLanguage,
        data_models.ModelDataset,
        data_models.AuthorLeaderboard,
        data_models.LicenseDistribution,
        data_models.PipelineOverview,
        data_models.TagPopularity,
        data_models.GlobalSummary,
    ]

    table_blocks: list[str] = []
    for cls in orm_classes:
        table = cls.__table__
        phys_name = f"{table.schema}.{table.name}" if table.schema else table.name
        base_model = re.sub(r"_v\d+$", "", table.name)
        ver, yaml_src = versions.get(base_model, ("1", "-"))
        idxs = indexes_by_model.get(base_model) or []
        idx_text = "[" + ", ".join(idxs) + "]" if idxs else "[]"
        access_note = DBT_API_ACCESS_PATTERNS.get(base_model, "-").replace("`", "")

        col_parts: list[str] = []
        for col in table.columns:
            tname = _ORM_TYPE_SHORT.get(col.type.__class__.__name__, col.type.__class__.__name__.lower())
            null_mark = "?" if col.nullable else "!"
            flags: list[str] = []
            if col.primary_key:
                flags.append("PK")
            if col.unique:
                flags.append("UQ")
            flag_str = f"[{','.join(flags)}]" if flags else ""
            col_parts.append(f"{col.name}:{tname}{null_mark}{flag_str}")

        table_blocks.append(
            f"{base_model} -> {phys_name}  (ORM:{cls.__name__}, v{ver}, yaml:{yaml_src}, idx:{idx_text})\n"
            f"  api_access: {access_note}\n"
            f"  cols: {{ {', '.join(col_parts)} }}"
        )

    return f"""# dbt -> API Gateway (`dbt_api_gateway.md`)

> Auto-synced: `.venv/bin/python .agent/scripts/sync_gateways.py --only dbt_api`
> Writer: `dbt_worker` | Reader: `api_worker` | Flow: dbt Warehouse -> FastAPI ORM (unidirectional, live state)

## Rules
- Dynamic table binding: `all_in_one_api/data_models.py` reads `latest_version` from dbt YAMLs -> `dev.<model>_v<N>`.
- SCD2 (`fct_model_metrics`): current queries require `is_current=TRUE`; timestamps are naive UTC (`TIMESTAMP`).
- Notation: `!`=NOT NULL, `?`=NULLABLE, `[PK]`=Primary Key, `[UQ]`=Unique. `api_access` guides `dbt_worker` indexing at 3.28M-row scale.

## Tables & Schemas
```text
{(chr(10) + chr(10)).join(table_blocks)}
```
"""


# ---------------------------------------------------------------------------
# 4. api_web_gateway.md  (FastAPI OpenAPI -> Compact Signature Format for Web)
# ---------------------------------------------------------------------------
def _compact_type(schema: dict[str, Any]) -> str:
    if "$ref" in schema:
        return schema["$ref"].split("/")[-1]
    if "anyOf" in schema:
        subs = schema["anyOf"]
        has_null = any(sub.get("type") == "null" for sub in subs)
        non_null = [_compact_type(sub) for sub in subs if sub.get("type") != "null"]
        base = "|".join(non_null) if non_null else "any"
        return f"{base}?" if has_null else base
    t = schema.get("type", "any")
    if t == "array":
        return f"{_compact_type(schema.get('items', {}))}[]"
    if t == "integer":
        return "int"
    if t == "number":
        return "float"
    if t == "boolean":
        return "bool"
    if t == "string":
        if "enum" in schema:
            return "|".join(f'"{v}"' for v in schema["enum"])
        if schema.get("format") == "date-time":
            return "datetime"
        return "str"
    return str(t)


def _compact_param(p: dict[str, Any]) -> str:
    name = p["name"]
    req = p.get("required", False)
    s = p.get("schema", {})
    typ = _compact_type(s).rstrip("?")
    inner = s
    if "anyOf" in s:
        non_null = [sub for sub in s["anyOf"] if sub.get("type") != "null"]
        if len(non_null) == 1:
            inner = non_null[0]

    bounds = ""
    if "minimum" in inner or "maximum" in inner:
        bounds = f"[{inner.get('minimum', '')}..{inner.get('maximum', '')}]"
    elif "minLength" in inner or "maxLength" in inner:
        bounds = f"[{inner.get('minLength', '')}..{inner.get('maxLength', '')}]"

    default = ""
    if "default" in s and s["default"] is not None:
        val = s["default"]
        default = f"={val!r}" if isinstance(val, str) else f"={val}"

    opt = "" if req else "?"
    return f"{name}{opt}:{typ}{bounds}{default}"


def _detect_extra_status_codes(endpoint_fn: Any) -> set[str]:
    codes: set[str] = set()
    try:
        src = inspect.getsource(inspect.unwrap(endpoint_fn))
    except (OSError, TypeError):
        return codes
    if "404" in src or "HTTP_404_NOT_FOUND" in src:
        codes.add("404")
    if "422" in src or "HTTP_422_UNPROCESSABLE" in src:
        codes.add("422")
    return codes


def _iter_api_routes(routes: list[Any], prefix: str = "") -> list[tuple[str, Any]]:
    found: list[tuple[str, Any]] = []
    for route in routes:
        orig_router = getattr(route, "original_router", None)
        if orig_router is not None:
            found.extend(_iter_api_routes(list(getattr(orig_router, "routes", [])), prefix))
            continue
        sub_routes = getattr(route, "routes", None)
        if sub_routes is not None:
            sub_prefix = prefix + getattr(route, "prefix", "")
            found.extend(_iter_api_routes(sub_routes, sub_prefix))
        elif hasattr(route, "path") and hasattr(route, "endpoint"):
            found.append((prefix + route.path, route))
    return found


def build_api_web_gateway() -> str:
    if str(API_DIR) not in sys.path:
        sys.path.insert(0, str(API_DIR))
    from main import app  # type: ignore  # noqa: PLC0415

    openapi = app.openapi()
    route_meta: dict[str, tuple[str, Any]] = {}
    for full_path, route in _iter_api_routes(list(app.routes)):
        openapi_path = re.sub(r":[^}]+}", "}", full_path)
        display = openapi_path
        for pname, conv in getattr(route, "param_convertors", {}).items():
            if conv.__class__.__name__ == "PathConvertor":
                display = display.replace(f"{{{pname}}}", f"{{{pname}:path}}")
        route_meta[openapi_path] = (display, route.endpoint)

    endpoint_lines: list[str] = []
    for path, methods in openapi.get("paths", {}).items():
        display_path, endpoint_fn = route_meta.get(path, (path, None))
        for method, spec in methods.items():
            if method.lower() not in {"get", "post", "put", "patch", "delete"}:
                continue
            query_params = [p for p in (spec.get("parameters") or []) if p.get("in") != "path"]
            param_sig = f"({', '.join(_compact_param(p) for p in query_params)})" if query_params else ""
            resp_200 = spec.get("responses", {}).get("200", {})
            resp_schema = (
                resp_200.get("content", {}).get("application/json", {}).get("schema", {})
            )
            resp_type = _compact_type(resp_schema) if resp_schema else "JSON"
            codes = {c for c in spec.get("responses", {}).keys() if c != "200"}
            if endpoint_fn is not None:
                codes |= _detect_extra_status_codes(endpoint_fn)
            codes.add("429")
            code_str = ",".join(sorted(codes))
            endpoint_lines.append(
                f"{method.upper()} {display_path}{param_sig} -> {resp_type}  [{code_str}]"
            )

    schemas = openapi.get("components", {}).get("schemas", {})
    skip_schemas = {"HTTPValidationError", "ValidationError"}
    seen_fields: dict[tuple[tuple[str, str], ...], str] = {}
    schema_lines: list[str] = []

    # Process ModelMetricsResponse first so identical subclasses (AuthorModelResponse) alias to it
    ordered_names = sorted(
        (n for n in schemas if n not in skip_schemas),
        key=lambda n: (0 if n == "ModelMetricsResponse" else 1, n),
    )
    for name in ordered_names:
        props = schemas[name].get("properties", {})
        fields = tuple((field, _compact_type(fspec)) for field, fspec in props.items())
        if fields in seen_fields:
            schema_lines.append(f"{name} = {seen_fields[fields]}")
        else:
            seen_fields[fields] = name
            field_sig = ", ".join(f"{k}:{t}" for k, t in fields)
            schema_lines.append(f"{name} {{ {field_sig} }}")

    return f"""# API -> Web Gateway (`api_web_gateway.md`)

> Auto-synced: `.venv/bin/python .agent/scripts/sync_gateways.py --only api_web`
> Writer: `api_worker` | Reader: `web_worker` | Flow: FastAPI -> Web (unidirectional, live state)

## Rules
- Base: `/api/v1` (Nginx proxy -> `http://api:8000`; `VITE_API_BASE_URL=/api/v1`)
- Rate limit: `30/min` / IP (`rate_limit.limiter`, `--proxy-headers`) -> `429`
- `{{model_id:path}}`: preserve `/` via `encodeModelIdPath()` (never `%2F`); `/top/*`, `/history/*`, `/metadata/*` precede `/{{model_id:path}}`
- `search`: `utils.escape_like` (`\\`, `%`, `_`); `datetime`: naive UTC ISO-8601 (append `Z` if TZ missing)
- Errors: `{{"detail": str}}` (`?` in schema = nullable)

## Endpoints
```text
{chr(10).join(endpoint_lines)}
```

## Schemas
```text
{chr(10).join(schema_lines)}
```
"""


BUILDERS = {
    "pipeline": ("pipeline_dbt_gateway.md", build_pipeline_dbt_gateway),
    "dbt_orch": ("dbt_orchestration_gateway.md", build_dbt_orchestration_gateway),
    "dbt_api": ("dbt_api_gateway.md", build_dbt_api_gateway),
    "api_web": ("api_web_gateway.md", build_api_web_gateway),
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync .agent/gateways/*.md from live code.")
    parser.add_argument(
        "--only",
        choices=list(BUILDERS.keys()),
        help="Sync only a single gateway file.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit with code 1 if any gateway file is out of sync (do not write).",
    )
    args = parser.parse_args()

    GATEWAYS_DIR.mkdir(parents=True, exist_ok=True)
    targets = [args.only] if args.only else list(BUILDERS.keys())
    out_of_sync: list[str] = []

    for key in targets:
        filename, builder = BUILDERS[key]
        target_path = GATEWAYS_DIR / filename
        new_content = builder()
        old_content = target_path.read_text(encoding="utf-8") if target_path.exists() else ""

        if new_content != old_content:
            if args.check:
                out_of_sync.append(filename)
            else:
                target_path.write_text(new_content, encoding="utf-8")
                print(f"UPDATED: .agent/gateways/{filename}")
        else:
            print(f"OK:      .agent/gateways/{filename}")

    if args.check and out_of_sync:
        print(f"OUT OF SYNC: {', '.join(out_of_sync)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
