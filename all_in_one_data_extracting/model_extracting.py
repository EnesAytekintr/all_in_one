from huggingface_hub import HfApi
import csv
import itertools
import logging
import os
from dotenv import load_dotenv
from tqdm import tqdm

load_dotenv(override=True)

logging.getLogger("huggingface_hub").setLevel(logging.ERROR)

FIELDS = [
    "id",
    "author",
    "created_at",
    "last_modified",
    "downloads",
    "likes",
    "pipeline_tag",
    "library_name",
    "gated",
    "private",
    "license",
    "base_model",
    "language",
    "datasets",
    "tags",
]

EXPAND = [
    "author",
    "createdAt",
    "lastModified",
    "downloads",
    "likes",
    "pipeline_tag",
    "library_name",
    "gated",
    "private",
    "tags",
    "cardData",
]

TOKEN = os.getenv("TOKEN")

api = HfApi(token=TOKEN)


def _format_field(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        cleaned = [
            str(item).strip()
            for item in value
            if item is not None and str(item).strip()
        ]
        return ",".join(cleaned) if cleaned else None
    text = str(value).strip()
    return text if text else None


def _normalize_gated(value) -> str:
    text = _format_field(value)
    if not text or text.lower() == "none":
        return "false"
    return text.lower()


def _parse_limit(raw_value: str | None, default: int | None = 100000) -> int | None:
    if raw_value is None:
        return default
    cleaned = raw_value.strip().lower()
    if not cleaned or cleaned == "none":
        return None
    parsed = int(cleaned)
    return parsed if parsed > 0 else None


def model_to_record(limit: int | None):
    models_gen = api.list_models(expand=EXPAND, sort="downloads")
    stream = itertools.islice(models_gen, limit) if limit is not None else models_gen

    for model in stream:
        card = getattr(model, "card_data", None)

        tags_str = _format_field(model.tags) or ""
        lang_str = _format_field(getattr(card, "language", None)) if card else None
        data_str = _format_field(getattr(card, "datasets", None)) if card else None
        license_str = _format_field(getattr(card, "license", None)) if card else None
        base_model_str = (
            _format_field(getattr(card, "base_model", None)) if card else None
        )

        yield {
            "id": model.id,
            "author": _format_field(getattr(model, "author", None)),
            "created_at": _format_field(getattr(model, "created_at", None)),
            "last_modified": _format_field(getattr(model, "last_modified", None)),
            "downloads": getattr(model, "downloads", 0) or 0,
            "likes": getattr(model, "likes", 0) or 0,
            "pipeline_tag": _format_field(getattr(model, "pipeline_tag", None)),
            "library_name": _format_field(getattr(model, "library_name", None)),
            "gated": _normalize_gated(getattr(model, "gated", "false")),
            "private": bool(getattr(model, "private", False)),
            "license": license_str,
            "base_model": base_model_str,
            "language": lang_str,
            "datasets": data_str,
            "tags": tags_str,
        }


def models_to_csv(csv_path: str, limit: int | None) -> int:
    dir_name = os.path.dirname(csv_path)
    if dir_name:
        os.makedirs(dir_name, exist_ok=True)

    row_count = 0
    seen: set[str] = set()

    with open(csv_path, "w", encoding="utf-8", newline="") as c, tqdm(
        total=limit,
        unit=" model",
        desc="Fetching & Streaming to CSV",
        dynamic_ncols=True,
    ) as bar:
        writer = csv.DictWriter(c, extrasaction="ignore", fieldnames=FIELDS)
        writer.writeheader()

        try:
            for record in model_to_record(limit):
                model_id = record.get("id")

                if not model_id or model_id in seen:
                    continue

                seen.add(model_id)
                writer.writerow(record)
                row_count += 1
                bar.update(1)

                if row_count % 10_000 == 0:
                    c.flush()

        except Exception:
            print(
                f"\nProgram stopped. {row_count} model successfully transformed to CSV."
            )
            raise

    return row_count


def main():
    limit = _parse_limit(os.getenv("LIMIT"), default=100000)
    csv_path = os.getenv("CSV_PATH", "all_in_one_data_extracting/model_data/model.csv")

    models_to_csv(csv_path=csv_path, limit=limit)


if __name__ == "__main__":
    main()
