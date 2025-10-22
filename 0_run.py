from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Iterable

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, RDFS, SKOS, XSD

from sql_columns import extract_columns

# DATA points at the canonical CSV input for this loader; keeping it as a Path
# makes it easy to swap in other sources (or parameterise later) while still
# allowing pathlib to resolve platform‐specific separators for free.
DATA = Path("input.csv")

# EX is the base namespace for the KPI resources we mint. Using an
# application-specific URI stem under example.com keeps it obvious that these
# identifiers are generated locally without colliding with public vocabularies,
# and the trailing slash ensures new KPI URIs are concatenated cleanly
# (e.g. http://example.com/kpi/average-order-value).
EX = Namespace("http://example.com/kpi/")

# EXCOL separates column identifiers into their own namespace, so KPIs,
# queries, and columns do not share the same URI space. This mirrors how data
# warehouses treat columns as reusable artifacts that multiple KPIs can point
# at while avoiding ambiguity between a KPI name and a column name that happen
# to match.
EXCOL = Namespace("http://example.com/column/")

# SCHEMA references schema.org, which is a broadly adopted vocabulary for
# descriptive metadata. Even though we currently rely on SKOS and RDFS labels,
# binding schema.org upfront makes it straightforward to add richer
# annotations—like schema:creator or schema:inLanguage—without revisiting the
# namespace plumbing.
SCHEMA = Namespace("http://schema.org/")

# QB pulls in the RDF Data Cube vocabulary. KPIs are essentially measures over
# observations, so Data Cube concepts (qb:MeasureProperty, qb:Observation, etc.)
# are a natural fit when we graduate from basic triples to a full analytical
# model. Binding it now keeps the graph ready for those extensions while
# remaining a no-op if unused.
QB = Namespace("http://purl.org/linked-data/cube#")


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def build_graph(rows: Iterable[dict]) -> Graph:
    graph = Graph()
    graph.bind("ex", EX)
    graph.bind("col", EXCOL)
    graph.bind("schema", SCHEMA)
    graph.bind("qb", QB)

    for row in rows:
        kpi_id = slug(row["KPI_Name"])
        kpi_uri = EX[kpi_id]
        query_uri = URIRef(f"{kpi_uri}#query")

        graph.add((kpi_uri, RDF.type, EX.KPI))
        graph.add((kpi_uri, RDFS.label, Literal(row["KPI_Name"])))
        graph.add((kpi_uri, SKOS.definition, Literal(row["Definition"])))
        graph.add((kpi_uri, EX.hasQuery, query_uri))

        graph.add((query_uri, RDF.type, EX.SQLQuery))
        graph.add(
            (query_uri, EX.sqlText, Literal(row["SQL_Query"], datatype=XSD.string))
        )

        for column in sorted(extract_columns(row["SQL_Query"])):
            col_uri = EXCOL[slug(column)]
            graph.add((col_uri, RDF.type, EX.Column))
            graph.add((col_uri, RDFS.label, Literal(column)))
            graph.add((query_uri, EX.mentionsColumn, col_uri))
            graph.add((kpi_uri, EX.usesColumn, col_uri))

    return graph


def main() -> None:
    with DATA.open(newline="") as handle:
        reader = csv.DictReader(handle)
        graph = build_graph(reader)

    output = Path("kpis_0.ttl")
    output.write_text(graph.serialize(format="turtle"))


if __name__ == "__main__":
    main()
