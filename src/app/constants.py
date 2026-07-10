"""App-wide constants."""

APP_NAME = "AIS OIP: Помощник ТП"
APP_VERSION = "1.0.0"
ORG_NAME = "AISOIP"

# History is in-memory only (privacy). This is the cap the design shows (~10).
SESSION_HISTORY_LIMIT = 10

# Result branches after an ИИН search.
BRANCH_NO_ARREST = "no_arrest"   # -> Шаблон №4
BRANCH_HAS_ARREST = "has_arrest" # -> Шаблон №1 (needs Excel parse)

# Document check branches.
BRANCH_DOC_VALID = "doc_valid"     # -> Шаблон №2
BRANCH_DOC_INVALID = "doc_invalid" # -> Шаблон №3
