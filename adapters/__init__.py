"""Per-game extractors. They share one database and do not post amounts."""

from adapters.hit2 import extract as extract_hit2
from adapters.lordsnine import extract as extract_lordsnine
from adapters.zeus import extract as extract_zeus

EXTRACTORS = {
    "zeus": extract_zeus,
    "lordsnine": extract_lordsnine,
    "hit2": extract_hit2,
}
