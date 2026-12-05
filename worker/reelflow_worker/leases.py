"""Cross-worker mutual exclusion for cycles, via short leases in the database.

Postgres advisory locks are bound to a database session and the worker talks to
Supabase over stateless REST, so a lease is a row in `worker_leases` with an
expiry: the first worker to refresh an expired lease owns it. The scrape cycle
takes the "scrape_cycle" lease so several worker containers never scrape the
same profile at the same time (uploads were already safe via atomic claims).

Both helpers fail OPEN on database errors: a temporary Supabase outage must not
stop scraping entirely, it only loses the mutual exclusion while it lasts.
"""

from __future__ import annotations

import logging

from .errors import ReelflowError
from .supabase_rest import SupabaseRest

log = logging.getLogger(__name__)


def acquire_lease(db: SupabaseRest, name: str, owner: str, *, seconds: int) -> bool:
    """Try to own `name` for `seconds`; False means another worker still holds it."""
    try:
        result = db.rpc(
            "acquire_lease", {"p_name": name, "p_owner": owner, "p_seconds": seconds}
        )
    except ReelflowError as exc:
        log.warning("lease %s could not be acquired (%s) - proceeding unguarded", name, exc)
        return True
    return bool(result)


def release_lease(db: SupabaseRest, name: str, owner: str) -> None:
    """Give the lease back early; the expiry covers crash paths on its own."""
    try:
        db.rpc("release_lease", {"p_name": name, "p_owner": owner})
    except ReelflowError as exc:
        log.warning("lease %s could not be released: %s", name, exc)
