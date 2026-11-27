"""Per-game extractors. They share one database and do not post amounts."""

from examples.adapters.hit2 import extract as extract_hit2
from examples.adapters.lordsnine import extract as extract_lordsnine
from examples.adapters.zeus import extract as extract_zeus

EXTRACTORS = {
    "zeus": extract_zeus,
    "lordsnine": extract_lordsnine,
    "hit2": extract_hit2,
}
