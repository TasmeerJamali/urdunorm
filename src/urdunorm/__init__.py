"""urdunorm: Urdu text normalization with explicit, reproducible protocols.

Urdu word error rate is not currently a well-defined quantity. Published numbers
for the same model differ by tens of points across studies, largely because every
study normalizes text differently and few state how. This package fixes the
protocol so the number means something.

Typical use::

    from urdunorm import normalize
    normalize("کیلئے", mode="eval")   # -> 'کے لیے'

Protocols are data. To report an ablation, copy one and override a field::

    from urdunorm import EVAL, apply_protocol
    no_repair = EVAL.with_(repair_spaces=False)
    apply_protocol(text, no_repair)
"""

from __future__ import annotations

from . import lums
from .chars import PRESERVED, normalize_chars
from .digits import integer_to_words, numbers_to_words, unify_digits
from .metrics import ErrorRate, cer, score, wer
from .modes import (
    DISPLAY,
    EVAL,
    LUMS_COMPAT,
    MODES,
    Mode,
    Protocol,
    apply_protocol,
    get_protocol,
    normalize,
)
from .segment import SpaceRepairer, repair_spaces, tokenize

__version__ = "0.1.1"

__all__ = [
    "DISPLAY",
    "EVAL",
    "LUMS_COMPAT",
    "MODES",
    "PRESERVED",
    "ErrorRate",
    "Mode",
    "Protocol",
    "SpaceRepairer",
    "__version__",
    "apply_protocol",
    "cer",
    "get_protocol",
    "integer_to_words",
    "lums",
    "normalize",
    "normalize_chars",
    "numbers_to_words",
    "repair_spaces",
    "score",
    "tokenize",
    "unify_digits",
    "wer",
]
