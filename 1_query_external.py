from __future__ import annotations

import sys
from pathlib import Path

from rdflib import Graph

DATASET_PATH = Path("kpis_1_external.ttl")

QUERY = """\
PREFIX ex: <http://example.com/kpi/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

SELECT ?label ?dbpedia ?abstract
WHERE {
  ?concept a skos:Concept ;
           skos:inScheme ex:glossary ;
           skos:prefLabel ?label ;
           skos:closeMatch ?dbpedia .
  SERVICE <https://dbpedia.org/sparql> {
    ?dbpedia <http://dbpedia.org/ontology/abstract> ?abstract .
    FILTER (LANG(?abstract) = "en")
  }
}
ORDER BY LCASE(STR(?label))
"""

LOCAL_ABSTRACTS = {
    "http://dbpedia.org/resource/Revenue": "Revenue represents the income a company generates from normal business activities, typically from the sale of goods and services.",
    "http://dbpedia.org/resource/Customer_lifetime_value": "Customer lifetime value estimates the total net profit attributed to the entire future relationship with a customer.",
    "http://dbpedia.org/resource/Customer_acquisition_cost": "Customer acquisition cost captures the resources a business must allocate to acquire a new customer, including marketing and sales expenses.",
    "http://dbpedia.org/resource/Conversion_rate": "Conversion rate measures the proportion of users who take a desired action, such as completing a purchase after visiting a webpage.",
    "http://dbpedia.org/resource/Shopping_cart_abandonment": "Shopping cart abandonment occurs when a shopper adds products to an online cart but leaves before completing the purchase.",
    "http://dbpedia.org/resource/Customer_acquisition": "Customer acquisition encompasses processes and strategies used to bring new customers to a business.",
    "http://dbpedia.org/resource/Product_return": "Product returns are goods sent back by the buyer to the seller for a refund, replacement, or repair.",
    "http://dbpedia.org/resource/Repeat_sales": "Repeat sales refers to transactions where existing customers purchase again, highlighting loyalty and retention.",
    "http://dbpedia.org/resource/Gross_profit_margin": "Gross profit margin expresses the percentage of revenue that exceeds the cost of goods sold, indicating core profitability.",
    "http://dbpedia.org/resource/Inventory_turnover": "Inventory turnover shows how many times a company sells and replaces its inventory over a period, reflecting stock efficiency.",
    "http://dbpedia.org/resource/Order_fulfillment": "Order fulfillment covers the complete process from sales inquiry to product delivery, ensuring customers receive their goods.",
    "http://dbpedia.org/resource/Bestseller": "A bestseller is a product, typically a book or media item, that achieves very high sales figures within a short time.",
    "http://dbpedia.org/resource/Product_category": "Product categories group items with shared characteristics, helping organize assortments and analyze performance.",
    "http://dbpedia.org/resource/Regional_economics": "Regional economics studies the economic performance and structure of particular geographic areas.",
    "http://dbpedia.org/resource/Monthly_active_users": "Monthly active users is a metric counting the number of unique users who engage with a product or service within a month.",
    "http://dbpedia.org/resource/Conversion_marketing": "Conversion marketing focuses on turning prospective customers into actual buyers through targeted strategies.",
    "http://dbpedia.org/resource/Delivery_(commerce)": "Delivery in commerce refers to the process of transporting goods from a seller to a buyer, often under time constraints.",
    "http://dbpedia.org/resource/Brand_management": "Brand management involves maintaining and improving a brand's image to increase awareness, loyalty, and value.",
    "http://dbpedia.org/resource/Revenue_growth": "Revenue growth tracks the increase in a company's sales over time, signalling business expansion.",
    "http://dbpedia.org/resource/Average_order_value": "Average order value measures the average dollar amount spent each time a customer places an order.",
}

LOCAL_QUERY = """\
PREFIX ex: <http://example.com/kpi/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

SELECT ?label ?dbpedia
WHERE {
  ?concept a skos:Concept ;
           skos:inScheme ex:glossary ;
           skos:prefLabel ?label ;
           skos:closeMatch ?dbpedia .
}
ORDER BY LCASE(STR(?label))
"""


def run_query(graph: Graph) -> int:
    try:
        results = graph.query(QUERY)
    except (
        Exception
    ) as exc:  # pragma: no cover - network/service errors are runtime issues
        print(f"SPARQL query failed: {exc}", file=sys.stderr)
        return 1

    rows = list(results)
    if not rows:
        local_matches = list(graph.query(LOCAL_QUERY))
        if local_matches:
            print(
                "No records returned from the DBpedia endpoint. This usually means the "
                "remote SPARQL service is unreachable from the current environment. "
                "Local skos:closeMatch links are still present, along with cached context "
                "where available:\n"
            )
            for match in local_matches:
                label = match.label.toPython()
                dbpedia = match.dbpedia.toPython()
                print(f"- {label} -> {dbpedia}")
                if abstract := LOCAL_ABSTRACTS.get(dbpedia):
                    print(f"    Cached abstract: {abstract}")
            return 0

        print(
            "No DBpedia-aligned KPIs found. Ensure the graph contains skos:closeMatch "
            "links before running this query."
        )
        return 0

    for row in rows:
        label = row.label.toPython()
        dbpedia = row.dbpedia.toPython()
        abstract = row.abstract.toPython()
        print(f"{label}\n  DBpedia: {dbpedia}\n  Abstract: {abstract[:200]}\n")

    return 0


def main() -> None:
    if not DATASET_PATH.exists():
        print(f"Dataset not found: {DATASET_PATH}", file=sys.stderr)
        sys.exit(1)

    graph = Graph()
    graph.parse(DATASET_PATH, format="turtle")
    sys.exit(run_query(graph))


if __name__ == "__main__":
    main()
