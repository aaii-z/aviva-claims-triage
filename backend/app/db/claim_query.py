"""Turn a QuerySpec into SQL.

Safety: every column, group-by and sort expression comes from the fixed maps below, keyed
by values the QuerySpec model already restricted to a fixed list. User and LLM values only
ever travel as bound parameters, never as SQL text.
"""

from datetime import UTC, datetime

from app.questions.spec import MAX_LIMIT, QueryFilters, QuerySpec

LIST_COLUMNS = {
    "band": "a.priority_band",
    "status": "c.status",
    "cause_code": "a.cause_code",
    "liability": "a.liability",
}
BOOL_COLUMNS = {
    "uncertain": "a.uncertain",
    "vulnerable": "c.vulnerable",
    "injury": "c.injury",
    "represented": "c.represented",
    "drivable": "c.drivable",
    "commercial": "c.commercial",
}
GROUP_COLUMNS = {
    "band": "a.priority_band",
    "status": "c.status",
    "cause_code": "a.cause_code",
    "liability": "a.liability",
    "tp_insurer": "c.tp_insurer",
    "hour": "substr(c.received_at, 12, 2)",
}
METRICS = {
    "count": "COUNT(*)",
    "total_cost": "SUM(c.estimated_cost_gbp)",
    "avg_cost": "AVG(c.estimated_cost_gbp)",
}
SORTS = {
    "priority": "a.priority_band IS NULL, a.priority_band, a.priority_score DESC, c.received_at",
    "cost_desc": "c.estimated_cost_gbp IS NULL, c.estimated_cost_gbp DESC",
    "newest": "c.received_at DESC",
    "oldest": "c.received_at",
}


def where_clause(f: QueryFilters) -> tuple[str, list]:
    conditions: list[str] = []
    params: list = []
    for field, column in LIST_COLUMNS.items():
        values = getattr(f, field)
        if values:
            conditions.append(f"{column} IN ({', '.join('?' * len(values))})")
            params += [str(v) for v in values]
    for field, column in BOOL_COLUMNS.items():
        value = getattr(f, field)
        if value is not None:
            conditions.append(f"{column} = ?")
            params.append(int(value))
    if f.tp_insurer:
        # Case-insensitive prefix match, so "LV" finds "LV=" and "axa" finds "AXA".
        conditions.append(
            "(" + " OR ".join("LOWER(c.tp_insurer) LIKE ? ESCAPE '\\'" for _ in f.tp_insurer) + ")"
        )
        params += [_like_prefix(name) for name in f.tp_insurer]
    if f.min_cost_gbp is not None:
        conditions.append("c.estimated_cost_gbp >= ?")
        params.append(f.min_cost_gbp)
    if f.max_cost_gbp is not None:
        conditions.append("c.estimated_cost_gbp <= ?")
        params.append(f.max_cost_gbp)
    if f.received_from is not None:
        conditions.append("c.received_at >= ?")
        params.append(_utc_iso(f.received_from))
    if f.received_to is not None:
        conditions.append("c.received_at < ?")
        params.append(_utc_iso(f.received_to))
    return (" WHERE " + " AND ".join(conditions)) if conditions else "", params


def group_sql(spec: QuerySpec, base_from: str, where: str) -> str:
    column = GROUP_COLUMNS[spec.group_by]
    return (
        f"SELECT {column} AS key, {METRICS[spec.metric]} AS value {base_from}{where} "
        f"GROUP BY key ORDER BY value IS NULL, value DESC"
    )


def aggregate_sql(spec: QuerySpec, base_from: str, where: str) -> str:
    return f"SELECT COUNT(*) AS n, {METRICS[spec.metric]} AS value {base_from}{where}"


def order_and_limit(spec: QuerySpec) -> tuple[str, int]:
    return f" ORDER BY {SORTS[spec.sort]} LIMIT ?", max(1, min(spec.limit, MAX_LIMIT))


def _like_prefix(name: str) -> str:
    escaped = name.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return escaped + "%"


def _utc_iso(value: datetime) -> str:
    # UK time on the feed day (March, before BST) equals UTC; naive times are read as UTC.
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(UTC).isoformat()
