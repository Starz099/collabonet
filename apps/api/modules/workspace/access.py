from collections.abc import Iterator
from typing import Annotated
from uuid import UUID

from fastapi import Depends, HTTPException
from psycopg import Connection, IntegrityError, OperationalError

from core.security import subject
from modules.accounts.router import identity
from modules.messaging.repository import connection
from modules.rbac.engine import creator_grant, missing, org_grant, require_creator, require_org


def request_context(sub: Annotated[str, Depends(subject)]) -> Iterator[tuple[Connection, UUID]]:
    try:
        with connection() as conn:
            user = identity(conn, sub)
            if user is None:
                raise HTTPException(403, "Account setup is required")
            conn.execute("SET LOCAL TIME ZONE 'UTC'")
            yield conn, user["id"]
    except IntegrityError:
        raise HTTPException(409, "The operation conflicts with the current record or workflow state") from None
    except OperationalError:
        raise HTTPException(503, "Database is temporarily unavailable") from None


Context = Annotated[tuple[Connection, UUID], Depends(request_context, scope="function")]


__all__ = ["Context", "conflict", "creator_grant", "missing", "org_grant", "request_context", "require_creator",
           "require_org"]


def conflict(message):
    return HTTPException(409, message)
