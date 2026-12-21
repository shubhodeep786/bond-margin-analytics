"""Corrections are new versions beside the computed result, never over it."""

from psycopg import Connection

from ..approval.maker_checker import require_other_person, require_role


def _lock_result(conn: Connection, result_id: int) -> None:
    """Serialise proposals and decisions for one result, so two cannot take the same version."""
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (result_id,))


def propose(conn: Connection, result_id: int, spread: float, reason: str, user: str) -> int:
    with conn.transaction():
        require_role(conn, user, "admin")
        _lock_result(conn, result_id)
        return conn.execute(
            """INSERT INTO corrections (result_id, version, spread, reason, proposed_by)
               SELECT %(id)s, coalesce(max(version), 0) + 1, %(spread)s, %(reason)s, %(user)s
               FROM corrections WHERE result_id = %(id)s
               RETURNING version""",
            {"id": result_id, "spread": spread, "reason": reason, "user": user},
        ).fetchone()[0]


def decide(conn: Connection, result_id: int, version: int, approve: bool, user: str) -> None:
    with conn.transaction():
        require_role(conn, user, "approver")
        _lock_result(conn, result_id)
        row = conn.execute(
            "SELECT proposed_by, status FROM corrections WHERE result_id = %s AND version = %s",
            (result_id, version),
        ).fetchone()
        if row is None or row[1] != "pending":
            raise ValueError("there is no pending correction with that version")
        require_other_person(row[0], user)
        conn.execute(
            """UPDATE corrections SET status = %s, decided_by = %s, decided_at = now()
               WHERE result_id = %s AND version = %s""",
            ("approved" if approve else "rejected", user, result_id, version),
        )


def current_spread(conn: Connection, result_id: int) -> float:
    """The latest approved correction, or the computed value when there is none."""
    return conn.execute(
        """SELECT coalesce(
               (SELECT spread FROM corrections
                WHERE result_id = r.id AND status = 'approved' ORDER BY version DESC LIMIT 1),
               r.spread)
           FROM results r WHERE r.id = %s""",
        (result_id,),
    ).fetchone()[0]
