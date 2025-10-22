https://semantechs.co.uk/turtle-editor-viewer/


# Semantic Graph Onboarding – Step 1

## Core Modeling
- **Meaning:** Model KPIs as SKOS concepts inside a managed glossary; use SKOS structures (concept schemes, preferred/alternate/hidden labels, definitions, broader/narrower) plus lightweight RDFS typing for entity categories and property domains/ranges. SKOS (Simple Knowledge Organization System) is a W3C RDF vocabulary for modeling glossaries and taxonomies; rdflib simply exposes the SKOS namespace so you can use those URIs without hardcoding them.

    - SKOS Primer
        - SKOS stands for “Simple Knowledge Organization System.” It’s a W3C standard vocabulary for describing controlled vocabularies—think business glossaries, taxonomies, thesauri, code lists.
        - SKOS itself is independent of any library. It’s defined in RDF (so it’s just a set of URIs like skos:Concept, skos:broader, etc.) that you can use in any RDF-compatible tool or triple store.
        - Libraries such as rdflib simply ship a convenient namespace constant (from rdflib.namespace import SKOS) so you can address those URIs without hardcoding them; rdflib doesn’t define or own SKOS.
        - Because SKOS is just RDF vocabulary, you can mix it with other ontologies (RDFS, OWL, schema.org) in the same graph, regardless of the software you use to build or store that graph.
        - Core SKOS structures you will model: 
            - concept-focused resources (`skos:Concept`, `skos:ConceptScheme`, `skos:Collection`, `skos:OrderedCollection`), 
            - labeling properties (`skos:prefLabel`, `skos:altLabel`, `skos:hiddenLabel`, 
            - SKOS-XL when labels need metadata), 
            - documentation notes (e.g. `skos:definition`, `skos:scopeNote`, `skos:example`, `skos:historyNote`), 
            - semantic links (`skos:broader`, `skos:narrower`, `skos:related`, their transitive forms, `skos:hasTopConcept`/`skos:topConceptOf`), 
            - and cross-scheme mapping predicates (`skos:exactMatch`, `skos:closeMatch`, `skos:relatedMatch`, `skos:broadMatch`, `skos:narrowMatch`).

- **What happens now:** `rdf_ingestion.py` only types KPIs as `ex:KPI`, adds a single `rdfs:label` and `skos:definition`, and models columns with `rdfs:label`. There is no concept scheme, no hierarchy, and no multilingual or synonym labels.
- **What should happen later:** Introduce a `skos:ConceptScheme`, treat each KPI as a `skos:Concept`, capture synonyms via `skos:altLabel`/`skos:hiddenLabel`, add broader/narrower relationships, and declare `rdfs:domain`/`rdfs:range` for custom properties.

### Code sketch
```python
scheme_uri = EX["glossary"]
graph.add((scheme_uri, RDF.type, SKOS.ConceptScheme))
graph.add((EX.KPI, RDFS.subClassOf, SKOS.Concept))

graph.add((EX.hasQuery, RDFS.domain, EX.KPI))
graph.add((EX.hasQuery, RDFS.range, EX.SQLQuery))
graph.add((EX.usesColumn, RDFS.range, EX.Column))

concept_uri = EX[kpi_id]
graph.add((concept_uri, RDF.type, SKOS.Concept))
graph.add((concept_uri, SKOS.inScheme, scheme_uri))
pref_label = Literal(row["KPI_Name"], lang="en")
graph.add((concept_uri, SKOS.prefLabel, pref_label))
if "_" in row["KPI_Name"]:
    graph.add((concept_uri, SKOS.altLabel, Literal(row["KPI_Name"].replace("_", " "), lang="en")))
for synonym in row.get("Synonyms", "").split("|"):
    if synonym.strip():
        graph.add((concept_uri, SKOS.altLabel, Literal(synonym.strip(), lang="en")))
```

### SPARQL examples: exploring the concept scheme
- **Concept scheme overview** — confirms the glossary was promoted to a managed `skos:ConceptScheme` and shows how many SKOS concepts participate. This returns no rows against the step 0 graph because no scheme or `skos:inScheme` links existed yet.

```sparql
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

SELECT ?scheme ?schemeLabel (COUNT(?concept) AS ?conceptCount)
WHERE {
  ?scheme a skos:ConceptScheme ;
          skos:prefLabel ?schemeLabel .
  ?concept skos:inScheme ?scheme .
}
GROUP BY ?scheme ?schemeLabel
```

- **Preferred, alternate, and hidden labels** — surfaces the language-tagged preferred labels, business synonyms, and hidden abbreviations that now hang off each KPI concept. From Step 1 onward the loader also auto-mints a readable synonym by replacing underscores with spaces (for example `Total_Revenue` ⇒ `"Total Revenue"@en`). Step 0 only had `rdfs:label`, so the extra columns would come back empty there.

```sparql
PREFIX ex: <http://example.com/kpi/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

SELECT ?concept ?prefLabel
       (GROUP_CONCAT(DISTINCT ?altLabel; separator=", ") AS ?synonyms)
       (GROUP_CONCAT(DISTINCT ?hiddenLabel; separator=", ") AS ?abbreviations)
WHERE {
  ?concept a skos:Concept ;
           skos:inScheme ex:glossary ;
           skos:prefLabel ?prefLabel .
  OPTIONAL { ?concept skos:altLabel ?altLabel }
  OPTIONAL { ?concept skos:hiddenLabel ?hiddenLabel }
}
GROUP BY ?concept ?prefLabel
ORDER BY LCASE(STR(?prefLabel))
```

- **Underscore-to-space synonym check** — focuses on the auto-generated SKOS synonyms to confirm they exist alongside the canonical business label. Because the synonym is derived, you should always see at least one `skos:altLabel` per KPI once Step 1 data is loaded.

```sparql
PREFIX ex: <http://example.com/kpi/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

SELECT ?prefLabel ?autoSynonym
WHERE {
  ?concept a skos:Concept ;
           skos:inScheme ex:glossary ;
           skos:prefLabel ?prefLabel ;
           skos:altLabel ?autoSynonym .
  FILTER(STR(?autoSynonym) = REPLACE(STR(?prefLabel), "_", " "))
}
ORDER BY LCASE(STR(?prefLabel))
```

- **Hierarchy navigation** — traverses the broader/narrower taxonomy now available because KPIs are first-class SKOS concepts. Without those links, the step 0 graph could not answer hierarchy questions.

```sparql
PREFIX ex: <http://example.com/kpi/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

SELECT ?child ?childLabel ?parentLabel
WHERE {
  ?child skos:broader ?parent ;
         skos:inScheme ex:glossary ;
         skos:prefLabel ?childLabel .
  ?parent skos:prefLabel ?parentLabel .
}
ORDER BY ?parentLabel ?childLabel
```

- **Direct hierarchy pairs** — validates which concepts are connected with explicit broader/narrower assertions. Helpful for UI tree widgets that only need one level of depth at a time.

```sparql
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

SELECT ?parentLabel ?childLabel
WHERE {
  ?parent skos:narrower ?child ;
          skos:prefLabel ?parentLabel .
  ?child skos:prefLabel ?childLabel .
}
ORDER BY LCASE(STR(?parentLabel)) LCASE(STR(?childLabel))
```

- **Roll up to top concepts** — uses the transitive closure of `skos:broader` to group every descendant under the declared top concepts for the scheme, demonstrating property paths in SPARQL 1.1.

```sparql
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

SELECT ?topLabel ?descLabel
WHERE {
  ?scheme skos:hasTopConcept ?top .
  ?top skos:prefLabel ?topLabel .
  ?descendant (skos:broader)+ ?top ;
              skos:prefLabel ?descLabel .
}
ORDER BY LCASE(STR(?topLabel)) LCASE(STR(?descLabel))
```

## External Standards Alignment (Referential)
- **Meaning:** Reuse industry vocabularies like schema.org and GS1 to align your glossary with shared identifiers without deep re-modeling.
- **What happens now:** The code binds `schema:` but never links KPIs or columns to external IRIs or codes.
- **What should happen later:** Map concepts to external IRIs (for example `skos:closeMatch schema:Product`) and treat GTIN/GLN as controlled identifier literals in the graph.

### Code sketch
```python
if row.get("SchemaAlignment") == "Product":
    graph.add((concept_uri, SKOS.closeMatch, SCHEMA.Product))

if gtin := row.get("GTIN"):
    graph.add((concept_uri, SCHEMA.gtin, Literal(gtin)))
```

### Suggested CSV columns
- **SchemaAlignment** — seed values like `Product`, `Organization`, `Offer`, `WebSite`, or `Demand`; the loader can translate them into `skos:closeMatch schema:<value>` links.
- **ExternalIRI** — drop the exact URI for a published concept, e.g. `https://schema.org/GrossProfit`, `http://purl.org/goodrelations/v1#hasPriceSpecification`, or `http://dbpedia.org/resource/Customer_lifetime_value`.
- **GTIN** — manufacturer product codes for SKU-specific KPIs such as `0885909950805`; leave them as numeric strings so they serialize cleanly.
- **GLN** — location identifiers like `9501101530003` to anchor logistics or fulfillment metrics.
- **ISOCode** — country or currency rollups (e.g. `US`, `USD`) that align with ISO standards.
- **NAICS** — industry classification codes (e.g. `541511` for Custom Computer Programming Services) to unlock government or regulatory datasets.

### Finding external schemas
- Use Linked Open Vocabularies (https://lov.linkeddata.es) to search across curated RDF vocabularies and inspect how terms are used.
- Browse schema.org's full type hierarchy (https://schema.org/docs/full.html) for broadly adopted business and product classes.
- Pull identifier vocabularies from GS1 (https://www.gs1.org/standards/gs1-web-vocabulary) when you need GTIN/GLN semantics.
- Leverage DBpedia (https://dbpedia.org/ontology/) or Wikidata (https://www.wikidata.org/wiki/Special:Search) when encyclopedic reference concepts are a better fit than schema.org.
- Match concepts by comparing your KPI definitions to candidate terms, then choose the tightest SKOS mapping predicate—`skos:exactMatch` for identical meanings, `skos:closeMatch` when they are nearly equivalent.

### SPARQL examples: DBpedia alignment
- **Local DBpedia links** — lists KPI concepts that carry a `skos:closeMatch` into DBpedia along with the raw DBpedia URI.

```sparql
PREFIX ex: <http://example.com/kpi/>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

SELECT ?concept ?label ?dbpedia
WHERE {
  ?concept a skos:Concept ;
           skos:inScheme ex:glossary ;
           skos:prefLabel ?label ;
           skos:closeMatch ?dbpedia .
}
ORDER BY LCASE(STR(?label))
```

- **Federated enrichment** — reaches out to the public DBpedia endpoint to pull English abstracts for each aligned KPI, demonstrating how `SERVICE` clauses let you blend internal and external knowledge.

```sparql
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
```

## Identity and Graph Design
- **Meaning:** Mint stable, dereferenceable IRIs so concepts survive renames, and split glossary/reference data from instance data using named graphs.
- **What happens now:** KPI IRIs are slugified KPI names, so renames change identifiers, and everything goes into the default `rdflib.Graph`.
- **What should happen later:** Base IRIs on durable keys (internal IDs) at a managed domain, publish dereferenceable content, and shift to `rdflib.Dataset` with separate named graphs for reference vocabularies and operational data.

Identity recap: Persistent IRIs should be anchored to durable internal keys so business-friendly labels can change without breaking links. Aim for URLs you control (for example `https://data.example.com/kpi/12345`) that resolve to helpful RDF or HTML descriptions when dereferenced.

Graph partitioning: Instead of storing everything in one default graph, load curated glossary SKOS triples into a dedicated named graph and stream operational KPI facts into a separate named graph. This keeps managed vocabularies cleanly isolated from frequently changing measurements.

Why it matters: Stable identifiers preserve history across renames, dereferenceable IRIs double as documentation endpoints, and named graphs let you version, permission, and publish glossary and instance data independently.

### Code sketch
```python
dataset = Dataset()
glossary_graph = dataset.graph(URIRef("https://data.example.com/graph/glossary"))
instance_graph = dataset.graph(URIRef("https://data.example.com/graph/instances"))

glossary_graph.add((concept_uri, RDF.type, SKOS.Concept))
instance_graph.add((kpi_uri, RDF.type, EX.KPIInstance))
```

## Suggested Next Steps
1. Extend the CSV (or other input) with synonyms, hierarchy cues, and external IDs.
2. Update `rdf_ingestion.py` to build the SKOS concept scheme and domains/ranges.
3. Transition to `rdflib.Dataset` once the glossary foundations are ready.
