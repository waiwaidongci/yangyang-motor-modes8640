from uuid import uuid4

from psycopg.types.json import Jsonb


def next_order_no(conn):
    day = conn.execute("SELECT to_char(now(), 'YYYYMMDD') AS day").fetchone()["day"]
    seq = conn.execute("SELECT nextval('maintenance_order_seq') AS seq").fetchone()["seq"]
    return f"JX-{day}-{seq:04d}"


def existing_for_run(conn, run_id):
    return conn.execute(
        "SELECT * FROM maintenance_orders WHERE run_id=%s", (run_id,),
    ).fetchall()


def prior_orders(conn, point_ids):
    """Orders from earlier runs whose representative is still measured here."""
    if not point_ids:
        return []
    return conn.execute(
        """SELECT * FROM maintenance_orders WHERE representative_id = ANY(%s)
        ORDER BY created_at, id""", (point_ids,),
    ).fetchall()


def insert(conn, run_id, cluster_id, order_no, representative_id, transferred_from, evidence, actor_id):
    return conn.execute(
        """INSERT INTO maintenance_orders
        (id, run_id, cluster_id, order_no, representative_id, transferred_from, evidence, created_by)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (run_id, cluster_id) DO NOTHING RETURNING *""",
        (uuid4(), run_id, cluster_id, order_no, representative_id, transferred_from,
         Jsonb(evidence), actor_id),
    ).fetchone()


def retrieve(conn, order_id):
    return conn.execute("SELECT * FROM maintenance_orders WHERE id=%s", (order_id,)).fetchone()


def by_number(conn, order_no, run_id=None):
    if run_id is None:
        return conn.execute(
            "SELECT * FROM maintenance_orders WHERE order_no=%s ORDER BY created_at, id",
            (order_no,),
        ).fetchall()
    # An order "belongs" to a run when that run issued it, or when the chain of
    # transferred numbers starts there. This keeps the original evidence readable
    # by its original number even after later runs reuse it.
    return conn.execute(
        """WITH RECURSIVE lineage AS (
            SELECT * FROM maintenance_orders WHERE order_no=%s AND run_id=%s
            UNION
            SELECT o.* FROM maintenance_orders o
            JOIN lineage l ON o.id = l.transferred_from
        ) SELECT * FROM lineage WHERE run_id=%s ORDER BY created_at, id""",
        (order_no, run_id, run_id),
    ).fetchall()


def latest(conn, run_id, limit, offset):
    if run_id is None:
        query = "SELECT * FROM maintenance_orders"
        args = ()
    else:
        query = "SELECT * FROM maintenance_orders WHERE run_id=%s"
        args = (run_id,)
    return conn.execute(
        query + " ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s", (*args, limit, offset),
    ).fetchall()
