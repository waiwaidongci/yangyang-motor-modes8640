"""Combine sweep batches and deduplicate them by the measured point id."""
from src.domain.contract import MIN_ROWS


def combine(batches):
    """Merge batches in order. For a point id appearing more than once the
    later batch wins, matching a re-measurement overwriting the older reading.
    Returns the deduplicated rows plus lineage metadata.
    """
    if len(batches) < 2:
        raise ValueError("A combined sweep needs at least two source batches.")
    merged = {}
    source_counts = []
    for batch in batches:
        rows = batch["rows"]
        source_counts.append({"dataset_id": str(batch["id"]), "name": batch["name"], "rows": len(rows)})
        for row in rows:
            merged[row["id"]] = row
    duplicate_points = sum(len(batch["rows"]) for batch in batches) - len(merged)
    points = list(merged.values())
    if len(points) < MIN_ROWS:
        raise ValueError(f"The combined sweep must keep at least {MIN_ROWS} distinct measured points.")
    return points, {"sources": source_counts, "duplicate_points": duplicate_points}
