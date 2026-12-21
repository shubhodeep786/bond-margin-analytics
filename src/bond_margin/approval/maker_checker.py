"""Four-eye control: an admin proposes a correction, a different person who is an approver decides it."""

from psycopg import Connection


class NotAllowed(PermissionError):
    pass


def require_role(conn: Connection, user: str, role: str) -> None:
    row = conn.execute("SELECT role FROM users WHERE name = %s", (user,)).fetchone()
    if row is None or row[0] != role:
        raise NotAllowed(f"{user} is not an {role}")


def require_other_person(proposer: str, decider: str) -> None:
    if proposer == decider:
        raise NotAllowed("the person who proposed a change cannot decide it")
