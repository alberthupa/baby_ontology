"""Helpers for extracting column identifiers from SQL snippets."""

from __future__ import annotations

import re
from typing import Dict, Set

WORD_PATTERN = re.compile(r"\b[a-zA-Z_][\w]*\b|[(),]")
ALIAS_COLUMN_PATTERN = re.compile(r"\b([a-zA-Z_][\w]*)\s*\.\s*([a-zA-Z_][\w]*)\b")
AS_ALIAS_PATTERN = re.compile(r"\bAS\s+([a-zA-Z_][\w]*)\b", re.IGNORECASE)
SUBQUERY_ALIAS_PATTERN = re.compile(r"\)\s*([a-zA-Z_][\w]*)\b")

# Core SQL grammar and control keywords.
SQL_KEYWORDS: Set[str] = {
    "SELECT",
    "FROM",
    "JOIN",
    "LEFT",
    "RIGHT",
    "FULL",
    "OUTER",
    "INNER",
    "CROSS",
    "ON",
    "WHERE",
    "GROUP",
    "BY",
    "ORDER",
    "HAVING",
    "LIMIT",
    "OFFSET",
    "UNION",
    "ALL",
    "DISTINCT",
    "ASC",
    "DESC",
    "AS",
    "CASE",
    "WHEN",
    "THEN",
    "ELSE",
    "END",
    "AND",
    "OR",
    "NOT",
    "IN",
    "IS",
    "NULL",
    "LIKE",
    "ILIKE",
    "BETWEEN",
    "EXISTS",
    "WITH",
    "OVER",
    "PARTITION",
    "ROWS",
    "RANGE",
    "FILTER",
    "USING",
    "LATERAL",
    "VALUES",
    "INSERT",
    "INTO",
    "UPDATE",
    "DELETE",
    "RETURNING",
    "TOP",
    "SET",
    "UNBOUNDED",
    "PRECEDING",
    "FOLLOWING",
    "CURRENT",
    "ROW",
    "WINDOW",
    "UNIQUE",
    "PRIMARY",
    "KEY",
    "FOREIGN",
    "REFERENCES",
    "DEFAULT",
    "TABLE",
}

# Common SQL functions that should not be mistaken for columns.
FUNCTION_KEYWORDS: Set[str] = {
    "SUM",
    "AVG",
    "MIN",
    "MAX",
    "COUNT",
    "DATE_TRUNC",
    "EXTRACT",
    "COALESCE",
    "ROUND",
    "ABS",
    "LAG",
    "LEAD",
    "ROW_NUMBER",
    "NTILE",
    "DENSE_RANK",
    "RANK",
    "IFNULL",
    "NVL",
    "GREATEST",
    "LEAST",
}

MISC_KEYWORDS: Set[str] = {
    "TRUE",
    "FALSE",
    "OVERLAPS",
    "INTERVAL",
    "EPOCH",
}

KEYWORDS = SQL_KEYWORDS | FUNCTION_KEYWORDS | MISC_KEYWORDS
TABLE_KEYWORDS = {"FROM", "JOIN", "UPDATE", "INTO", "DELETE", "WITH"}


def strip_comments(sql: str) -> str:
    without_line = re.sub(r"--.*?$", "", sql, flags=re.MULTILINE)
    return re.sub(r"/\*.*?\*/", "", without_line, flags=re.DOTALL)


def strip_literals(sql: str) -> str:
    return re.sub(
        r"('(?:''|[^'])*'|\"(?:\"\"|[^\"])*\"|`(?:``|[^`])*`|\[[^\]]+\])",
        " ",
        sql,
    )


def _inside_function(paren_stack: list[dict]) -> bool:
    return any(frame.get("function") for frame in paren_stack)


def _add_column(columns: Dict[str, str], candidate: str) -> None:
    key = candidate.lower()
    if key and key not in columns:
        columns[key] = candidate


def extract_columns(sql: str) -> Set[str]:
    """Return the set of probable column identifiers found in ``sql``."""

    sql_no_comments = strip_comments(sql)
    columns: Dict[str, str] = {}

    for _, column in ALIAS_COLUMN_PATTERN.findall(sql_no_comments):
        _add_column(columns, column)

    cleaned = ALIAS_COLUMN_PATTERN.sub(" ", sql_no_comments)
    cleaned = strip_literals(cleaned)

    alias_names = {match.lower() for match in AS_ALIAS_PATTERN.findall(sql_no_comments)}
    alias_names.update(match.lower() for match in SUBQUERY_ALIAS_PATTERN.findall(sql_no_comments))

    paren_stack: list[dict] = []
    awaiting_table_identifier = False
    awaiting_table_alias = False
    expect_alias_after_as = False
    expect_alias_after_paren = False
    prev_token = ""
    prev_token_type = ""

    for token in WORD_PATTERN.findall(cleaned):
        if token in "(),":
            if token == "(":
                is_function = prev_token_type == "word" and prev_token.upper() not in KEYWORDS
                frame = {"function": is_function}
                if awaiting_table_identifier:
                    frame["from_subquery"] = True
                    awaiting_table_identifier = False
                    awaiting_table_alias = False
                paren_stack.append(frame)
            elif token == ")":
                if paren_stack:
                    frame = paren_stack.pop()
                    if frame.get("from_subquery"):
                        expect_alias_after_paren = True
            awaiting_table_alias = False
            prev_token = token
            prev_token_type = "punct"
            continue

        word = token
        upper = word.upper()
        lower = word.lower()

        if expect_alias_after_as:
            alias_names.add(lower)
            expect_alias_after_as = False
            awaiting_table_alias = False
            prev_token = word
            prev_token_type = "word"
            continue

        if expect_alias_after_paren:
            alias_names.add(lower)
            expect_alias_after_paren = False
            prev_token = word
            prev_token_type = "word"
            continue

        if awaiting_table_identifier:
            awaiting_table_identifier = False
            awaiting_table_alias = True
            prev_token = word
            prev_token_type = "word"
            continue

        if awaiting_table_alias:
            alias_names.add(lower)
            awaiting_table_alias = False
            prev_token = word
            prev_token_type = "word"
            continue

        if upper in KEYWORDS:
            if upper in TABLE_KEYWORDS and not _inside_function(paren_stack):
                awaiting_table_identifier = True
                awaiting_table_alias = False
            elif upper == "AS":
                expect_alias_after_as = True
                awaiting_table_alias = False
            else:
                awaiting_table_alias = False
            prev_token = word
            prev_token_type = "word"
            continue

        if lower in alias_names:
            prev_token = word
            prev_token_type = "word"
            continue

        _add_column(columns, word)
        prev_token = word
        prev_token_type = "word"

    return set(columns.values())


__all__ = ["extract_columns"]
