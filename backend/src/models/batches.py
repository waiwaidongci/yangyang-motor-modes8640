from psycopg.types.json import Jsonb


def save_composition(conn, merged_id, lineage, source_count, actor_id):
    conn.execute(
        """INSERT INTO batch_compositions
        (merged_dataset_id, sources, source_count, duplicate_points, created_by)
        VALUES (%s,%s,%s,%s,%s)""",
        (merged_id, Jsonb(lineage["sources"]), source_count, lineage["duplicate_points"], actor_id),
    )


def retrieve_composition(conn, dataset_id):
    return conn.execute(
        "SELECT * FROM batch_compositions WHERE merged_dataset_id=%s", (dataset_id,),
    ).fetchone()
