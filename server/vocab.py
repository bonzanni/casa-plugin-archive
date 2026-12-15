"""Baseline v1 constants: controlled vocabularies, required fields, limits."""

BASELINE = "casa-archive v1"

TYPES = frozenset({
    "deed", "articles", "register", "registry-extract", "resolution", "minutes",
    "annual-accounts", "filing-receipt", "tax-return", "tax-assessment",
    "contract", "amendment", "power-of-attorney", "will", "marital-agreement",
    "civil-record", "policy", "statement", "invoice", "correspondence",
    "advice", "report", "decision", "other",
})
STATUSES = frozenset({"draft", "final", "superseded", "withdrawn", "missing"})
ROLES = frozenset({"original", "signed-copy", "source", "translation", "text", "attachment"})
RETENTION = frozenset({
    "permanent", "entity-life", "admin-7y", "realestate-10y", "private-5y", "review",
})
ACCESS = frozenset({"normal", "restricted"})
TEXT_STATUSES = frozenset({"text-layer", "scan", "partial", "none"})

REQUIRED = (
    "id", "title", "type", "date", "status", "status_as_of", "language",
    "original_held_by", "retention", "filed", "filed_by", "files",
)

CARD_WARN_BYTES = 4096
INDEX_MAX_ROWS = 150
INDEX_MAX_BYTES = 20_000

ID_RE = r"^[a-z][a-z0-9]{0,7}-(?:[0-9a-f]{6,64}|x\d{6}[a-z])$"
SLUG_RE = r"^[a-z0-9-]{1,40}$"
