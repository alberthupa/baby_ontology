from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Iterable, Iterator

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, RDFS, SKOS, XSD

from sql_columns import extract_columns

# DATA points at the canonical CSV input for this loader; keeping it as a Path
# makes it easy to swap in other sources (or parameterise later) while still
# allowing pathlib to resolve platform-specific separators for free.
DATA = Path("input_with_dbpedia_input.csv")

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
DBR = Namespace("http://dbpedia.org/resource/")

# Glossary configuration for the SKOS concept scheme we will emit. Keeping the
# URI and label close to the namespace declarations avoids scattering magic
# strings deeper in the builder logic.
GLOSSARY_URI = EX["glossary"]
GLOSSARY_LABEL = Literal("KPI Business Glossary", lang="en")
DEFAULT_LANG = "en"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def split_pipe(value: str | None) -> Iterator[str]:
    if not value:
        return iter(())
    return (item.strip() for item in value.split("|") if item.strip())


def build_graph(rows: Iterable[dict]) -> Graph:
    graph = Graph()
    graph.bind("ex", EX)
    graph.bind("col", EXCOL)
    graph.bind("schema", SCHEMA)
    graph.bind("qb", QB)
    graph.bind(
        "skos", SKOS
    )  # expose SKOS prefix so glossary triples use a readable namespace
    graph.bind("dbr", DBR)

    # Core SKOS glossary scaffolding.
    graph.add(
        (GLOSSARY_URI, RDF.type, SKOS.ConceptScheme)
    )  # declare the business glossary as a SKOS concept scheme
    graph.add(
        (GLOSSARY_URI, SKOS.prefLabel, GLOSSARY_LABEL)
    )  # give the scheme a human-friendly label for SKOS-aware UIs

    # Lightweight typing for key classes and properties used below.
    graph.add(
        (EX.KPI, RDFS.subClassOf, SKOS.Concept)
    )  # let every KPI inherit SKOS concept semantics
    graph.add((EX.hasQuery, RDFS.domain, EX.KPI))
    graph.add((EX.hasQuery, RDFS.range, EX.SQLQuery))
    graph.add((EX.usesColumn, RDFS.domain, EX.KPI))
    graph.add((EX.usesColumn, RDFS.range, EX.Column))
    graph.add((EX.mentionsColumn, RDFS.domain, EX.SQLQuery))
    graph.add((EX.mentionsColumn, RDFS.range, EX.Column))
    graph.add((EX.sqlText, RDFS.domain, EX.SQLQuery))
    graph.add((EX.sqlText, RDFS.range, XSD.string))

    for row in rows:
        kpi_name = row["KPI_Name"]
        kpi_id = slug(kpi_name)
        kpi_uri = EX[kpi_id]
        query_uri = URIRef(f"{kpi_uri}#query")
        language = (row.get("Language") or DEFAULT_LANG).strip() or DEFAULT_LANG

        graph.add((kpi_uri, RDF.type, EX.KPI))
        graph.add(
            (kpi_uri, RDF.type, SKOS.Concept)
        )  # type the KPI resource as a SKOS concept
        graph.add(
            (kpi_uri, SKOS.inScheme, GLOSSARY_URI)
        )  # place the KPI concept inside the business glossary scheme
        graph.add((kpi_uri, RDFS.label, Literal(kpi_name)))

        pref_label = Literal(kpi_name, lang=language)
        graph.add(
            (kpi_uri, SKOS.prefLabel, pref_label)
        )  # preferred label surfaces the KPI's canonical business name

        if "_" in kpi_name:
            natural_synonym = Literal(kpi_name.replace("_", " "), lang=language)
            graph.add(
                (kpi_uri, SKOS.altLabel, natural_synonym)
            )  # auto-mint a human-readable synonym by de-underscoring the label

        definition = row.get("Definition")
        if definition:
            graph.add(
                (kpi_uri, SKOS.definition, Literal(definition, lang=language))
            )  # attach the KPI definition in SKOS form

        for synonym in split_pipe(row.get("Synonyms")):
            graph.add(
                (kpi_uri, SKOS.altLabel, Literal(synonym, lang=language))
            )  # alternate labels capture business synonyms

        for hidden in split_pipe(row.get("Hidden_Labels") or row.get("Abbreviations")):
            graph.add(
                (kpi_uri, SKOS.hiddenLabel, Literal(hidden, lang=language))
            )  # hidden labels preserve abbreviations for search

        dbpedia_term = (row.get("dbpedia_term") or "").strip()
        if dbpedia_term:
            graph.add(
                (kpi_uri, SKOS.closeMatch, URIRef(dbpedia_term))
            )  # align KPI concept to the referenced DBpedia resource

        broader = row.get("Broader_KPI")
        if broader:
            graph.add(
                (kpi_uri, SKOS.broader, EX[slug(broader)])
            )  # link to the parent KPI concept for taxonomy navigation

        for narrower in split_pipe(row.get("Narrower_KPIs")):
            graph.add(
                (kpi_uri, SKOS.narrower, EX[slug(narrower)])
            )  # declare child KPI concepts to build the hierarchy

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

    output = Path("kpis_1_external.ttl")
    output.write_text(graph.serialize(format="turtle"))


if __name__ == "__main__":
    main()
