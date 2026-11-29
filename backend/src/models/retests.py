from uuid import uuid4


def create(conn, run_id, cluster_id, point_id, verdict, actor_id, request_key, note):
    row = conn.execute(
        """INSERT INTO retests
        (id, run_id, cluster_id, point_id, verdict, request_key, note, created_by)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (created_by, request_key) WHERE request_key IS NOT NULL DO NOTHING RETURNING *""",
        (uuid4(), run_id, cluster_id, point_id, verdict, request_key, note, actor_id),
    ).fetchone()
    if row is not None:
        return row, True
    return conn.execute(
        "SELECT * FROM retests WHERE created_by=%s AND request_key=%s", (actor_id, request_key),
    ).fetchone(), False


def active_for_run(conn, run_id):
    return conn.execute(
        "SELECT * FROM retests WHERE run_id=%s AND status='active' ORDER BY created_at, id",
        (run_id,),
    ).fetchall()


def retrieve(conn, retest_id, lock=False):
    statement = "SELECT * FROM retests WHERE id=%s FOR UPDATE" if lock else "SELECT * FROM retests WHERE id=%s"
    return conn.execute(statement, (retest_id,)).fetchone()


def latest(conn, run_id, limit, offset):
    if run_id is None:
        query = "SELECT * FROM retests"
        args = ()
    else:
        query = "SELECT * FROM retests WHERE run_id=%s"
        args = (run_id,)
    return conn.execute(
        query + " ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s", (*args, limit, offset),
    ).fetchall()


def withdraw(conn, retest_id):
    return conn.execute(
        """UPDATE retests SET status='withdrawn', withdrawn_at=now()
        WHERE id=%s AND status='active' RETURNING id""",
        (retest_id,),
    ).fetchone()
