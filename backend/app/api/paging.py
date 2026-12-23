from typing import Annotated

from fastapi import Query

# Bounded: SQLite takes no offset beyond 64 bits.
Page = Annotated[int, Query(ge=1, le=1_000_000)]
PerPage = Annotated[int, Query(ge=1, le=100)]
