"""Header detection for Excel sheets, including portal-style two-row headers."""

from dataclasses import dataclass, field

from gst_sahayak.core.parsing import is_blank, normalize_header
from gst_sahayak.domain.document_specs import ColumnSpec


@dataclass
class HeaderMatch:
    data_start: int  # index of first data row
    n_header_rows: int
    mapping: dict[str, int]  # canonical column name -> column index
    missing_required: list[str] = field(default_factory=list)
    required_ratio: float = 0.0
    matched_count: int = 0


def _variants(top, sub) -> set[str]:
    texts = []
    if not is_blank(sub):
        texts.append(str(sub))
    if not is_blank(top):
        texts.append(str(top))
    if not is_blank(top) and not is_blank(sub):
        texts.append(f"{top} {sub}")
    return {n for t in texts if (n := normalize_header(t))}


def _map_columns(labels: list[set[str]], columns: tuple[ColumnSpec, ...]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    used: set[int] = set()
    for spec in columns:
        wanted = {normalize_header(a) for a in spec.aliases}
        for j, variants in enumerate(labels):
            if j not in used and variants & wanted:
                mapping[spec.name] = j
                used.add(j)
                break
    return mapping


def _composite_labels(top_row: list, sub_row: list) -> list[set[str]]:
    width = max(len(top_row), len(sub_row))
    top = list(top_row) + [None] * (width - len(top_row))
    sub = list(sub_row) + [None] * (width - len(sub_row))
    filled, last = [], None
    for j in range(width):
        if not is_blank(top[j]):
            last = top[j]
        # a merged top cell only spreads into columns that have their own sub-header
        filled.append(top[j] if not is_blank(top[j]) else (last if not is_blank(sub[j]) else None))
    return [_variants(filled[j], sub[j]) for j in range(width)]


def detect_header(rows: list[list], columns: tuple[ColumnSpec, ...], max_scan: int = 15) -> HeaderMatch | None:
    required = [c.name for c in columns if c.required]
    best: tuple[tuple, HeaderMatch] | None = None
    for i in range(min(max_scan, len(rows))):
        candidates = [(1, [_variants(None, v) for v in rows[i]])]
        if i + 1 < len(rows):
            candidates.append((2, _composite_labels(rows[i], rows[i + 1])))
        for n_rows, labels in candidates:
            mapping = _map_columns(labels, columns)
            if not mapping:
                continue
            hits = sum(1 for r in required if r in mapping)
            ratio = hits / len(required) if required else 1.0
            match = HeaderMatch(
                data_start=i + n_rows, n_header_rows=n_rows, mapping=mapping,
                missing_required=[r for r in required if r not in mapping],
                required_ratio=ratio, matched_count=len(mapping),
            )
            key = (hits, len(mapping), -n_rows, -i)
            if best is None or key > best[0]:
                best = (key, match)
    return best[1] if best else None
