from src.database import pool
from src.domain import merge as merge_domain
from src.errors import Problem
from src.models import audit, batches, datasets
from src.schemas.datasets import DatasetInput
from src.services.datasets import prepare


def combine_batches(data, actor_id):
    with pool.connection() as conn:
        sources = []
        for dataset_id in dict.fromkeys(data.dataset_ids):  # de-duplicate repeated references
            batch = datasets.retrieve(conn, dataset_id)
            if batch is None:
                raise Problem(404, "dataset_missing", "Observation batch was not found.")
            sources.append(batch)
        try:
            rows, lineage = merge_domain.combine(sources)
        except ValueError as error:
            raise Problem(422, "invalid_combination", str(error)) from None
        prepared, checksum = prepare(DatasetInput(name=data.name, rows=rows))
        item, created = datasets.insert(conn, data.name, checksum, prepared, actor_id)
        if item["checksum"] != checksum:
            raise Problem(409, "dataset_name_conflict", "That name already identifies different observations.")
        if created:
            batches.save_composition(conn, item["id"], lineage, len(sources), actor_id)
            audit.record(conn, actor_id, "batch.combined", item["id"], {
                "sources": lineage["sources"], "duplicate_points": lineage["duplicate_points"],
            })
    return {
        **item,
        "source_count": len(lineage["sources"]),
        "duplicate_points": lineage["duplicate_points"],
        "sources": lineage["sources"],
    }


def composition(dataset_id):
    with pool.connection() as conn:
        batch = datasets.retrieve(conn, dataset_id)
        if batch is None:
            raise Problem(404, "dataset_missing", "Observation batch was not found.")
        record = batches.retrieve_composition(conn, dataset_id)
    if record is None:
        raise Problem(404, "composition_missing", "This batch was not created by combining sweeps.")
    return {
        **batch,
        "source_count": record["source_count"],
        "duplicate_points": record["duplicate_points"],
        "sources": record["sources"],
    }
