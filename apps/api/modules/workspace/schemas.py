from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120, pattern=r"^[^\x00]+$")]
ShortText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=240, pattern=r"^[^\x00]+$")]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000, pattern=r"^[^\x00]+$")]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
# pydantic's EmailStr needs the email-validator package, which the API does not install.
Email = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=254,
                                         pattern=r"^[^@\s\x00]+@[^@\s\x00]+\.[^@\s\x00]+$")]
Platform = Literal["instagram", "youtube", "tiktok", "x", "linkedin", "facebook",
                   "twitch", "snapchat", "pinterest", "podcast", "blog", "other"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Patch(Input):
    def changes(self):
        return self.model_dump(exclude_unset=True)


def patch_row(conn, table, row_id, changes, columns):
    # Callers supply internal table names and explicit response projections.
    from psycopg import sql

    if changes:
        assignments = [sql.SQL("{}=%s").format(sql.Identifier(key)) for key in changes]
        query = sql.SQL("UPDATE {} SET {}, updated_at=now() WHERE id=%s RETURNING {}").format(
            sql.Identifier(table), sql.SQL(", ").join(assignments), sql.SQL(columns))
        return conn.execute(query, (*changes.values(), row_id)).fetchone()
    return conn.execute(
        sql.SQL("SELECT {} FROM {} WHERE id=%s").format(sql.SQL(columns), sql.Identifier(table)),
        (row_id,)).fetchone()
