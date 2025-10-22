from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Iterable, Iterator, Set

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import RDF, RDFS, SKOS, XSD

from sql_columns import extract_columns

DATA = Path("input.csv")

EX = Namespace("http://example.com/kpi/")
EXCOL = Namespace("http://example.com/column/")
SCHEMA = Namespace("http://schema.org/")
QB = Namespace("http://purl.org/linked-data/cube#")

GLOSSARY_URI = EX["glossary"]
GLOSSARY_LABEL = Literal("KPI Business Glossary", lang="en")
DEFAULT_LANG = "en"

TOP_CONCEPT_NAMES = (
    "Total_Revenue",
    "Customer_Acquisition_Rate",
    "Customer_Lifetime_Value",
    "Order_Fulfillment_Time",
)

HIERARCHY_MAP = {
    "Total_Revenue": (
        "Revenue_by_Product_Category",
        "Product_Performance_by_Brand",
        "Geographic_Revenue_Distribution",
        "Top_Selling_Products",
        "Average_Order_Value",
        "Revenue_Growth_Rate",
    ),
    "Customer_Acquisition_Rate": (
        "Conversion_Rate",
        "Customer_Acquisition_Cost",
        "Monthly_Active_Users",
    ),
    "Customer_Lifetime_Value": (
        "Repeat_Customer_Rate",
        "Return_Rate",
    ),
    "Order_Fulfillment_Time": ("Shipping_Performance",),
}


DIRECT_RELATION_QUERY = """
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

SELECT ?parentLabel ?childLabel
WHERE {
  ?parent skos:narrower ?child ;
          skos:prefLabel ?parentLabel .
  ?child skos:prefLabel ?childLabel .
}
ORDER BY LCASE(STR(?parentLabel)) LCASE(STR(?childLabel))
"""


TOP_CONCEPT_ROLLUP_QUERY = """
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

SELECT ?topLabel ?descLabel
WHERE {
  ?scheme skos:hasTopConcept ?top .
  ?top skos:prefLabel ?topLabel .
  ?descendant (skos:broader)+ ?top ;
              skos:prefLabel ?descLabel .
}
ORDER BY LCASE(STR(?topLabel)) LCASE(STR(?descLabel))
"""


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def split_pipe(value: str | None) -> Iterator[str]:
    if not value:
        return iter(())
    return (item.strip() for item in value.split("|") if item.strip())


def add_hierarchy(graph: Graph, concepts: Set[URIRef]) -> None:
    for parent_name, children in HIERARCHY_MAP.items():
        parent_uri = EX[slug(parent_name)]
        if parent_uri not in concepts:
            continue
        for child_name in children:
            child_uri = EX[slug(child_name)]
            if child_uri not in concepts:
                continue
            graph.add((parent_uri, SKOS.narrower, child_uri))
            graph.add((child_uri, SKOS.broader, parent_uri))

    for name in TOP_CONCEPT_NAMES:
        top_uri = EX[slug(name)]
        if top_uri not in concepts:
            continue
        graph.add((GLOSSARY_URI, SKOS.hasTopConcept, top_uri))
        graph.add((top_uri, SKOS.topConceptOf, GLOSSARY_URI))


def build_graph(rows: Iterable[dict]) -> Graph:
    graph = Graph()
    graph.bind("ex", EX)
    graph.bind("col", EXCOL)
    graph.bind("schema", SCHEMA)
    graph.bind("qb", QB)
    graph.bind("skos", SKOS)

    graph.add((GLOSSARY_URI, RDF.type, SKOS.ConceptScheme))
    graph.add((GLOSSARY_URI, SKOS.prefLabel, GLOSSARY_LABEL))

    graph.add((EX.KPI, RDFS.subClassOf, SKOS.Concept))
    graph.add((EX.hasQuery, RDFS.domain, EX.KPI))
    graph.add((EX.hasQuery, RDFS.range, EX.SQLQuery))
    graph.add((EX.usesColumn, RDFS.domain, EX.KPI))
    graph.add((EX.usesColumn, RDFS.range, EX.Column))
    graph.add((EX.mentionsColumn, RDFS.domain, EX.SQLQuery))
    graph.add((EX.mentionsColumn, RDFS.range, EX.Column))
    graph.add((EX.sqlText, RDFS.domain, EX.SQLQuery))
    graph.add((EX.sqlText, RDFS.range, XSD.string))

    minted_concepts: Set[URIRef] = set()

    for row in rows:
        kpi_name = row["KPI_Name"]
        kpi_id = slug(kpi_name)
        kpi_uri = EX[kpi_id]
        query_uri = URIRef(f"{kpi_uri}#query")
        language = (row.get("Language") or DEFAULT_LANG).strip() or DEFAULT_LANG

        minted_concepts.add(kpi_uri)

        graph.add((kpi_uri, RDF.type, EX.KPI))
        graph.add((kpi_uri, RDF.type, SKOS.Concept))
        graph.add((kpi_uri, SKOS.inScheme, GLOSSARY_URI))
        graph.add((kpi_uri, RDFS.label, Literal(kpi_name)))

        pref_label = Literal(kpi_name, lang=language)
        graph.add((kpi_uri, SKOS.prefLabel, pref_label))

        if "_" in kpi_name:
            natural_synonym = Literal(kpi_name.replace("_", " "), lang=language)
            graph.add((kpi_uri, SKOS.altLabel, natural_synonym))

        definition = row.get("Definition")
        if definition:
            graph.add((kpi_uri, SKOS.definition, Literal(definition, lang=language)))

        for synonym in split_pipe(row.get("Synonyms")):
            graph.add((kpi_uri, SKOS.altLabel, Literal(synonym, lang=language)))

        for hidden in split_pipe(row.get("Hidden_Labels") or row.get("Abbreviations")):
            graph.add((kpi_uri, SKOS.hiddenLabel, Literal(hidden, lang=language)))

        broader = row.get("Broader_KPI")
        if broader:
            graph.add((kpi_uri, SKOS.broader, EX[slug(broader)]))

        for narrower in split_pipe(row.get("Narrower_KPIs")):
            graph.add((kpi_uri, SKOS.narrower, EX[slug(narrower)]))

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

    add_hierarchy(graph, minted_concepts)

    return graph


def print_hierarchy_queries(graph: Graph) -> None:
    direct_query = DIRECT_RELATION_QUERY
    transitive_query = TOP_CONCEPT_ROLLUP_QUERY

    print("Direct SKOS broader/narrower pairs")
    for parent_label, child_label in graph.query(direct_query):
        print(f"- {parent_label} ⟶ {child_label}")

    print("\nHierarchy rolled up to top concepts")
    for top_label, descendant_label in graph.query(transitive_query):
        print(f"- {top_label} covers {descendant_label}")


def main() -> None:
    with DATA.open(newline="") as handle:
        reader = csv.DictReader(handle)
        graph = build_graph(reader)

    output = Path("kpis_1_hierarchy.ttl")
    output.write_text(graph.serialize(format="turtle"))

    print_hierarchy_queries(graph)


if __name__ == "__main__":
    main()
