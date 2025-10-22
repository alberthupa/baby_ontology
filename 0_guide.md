# Ontology Step 0: Building KPI Graphs with `rdf_ingestion.py`

## What the script does
- Reads KPI metadata from `input.csv` using `csv.DictReader`.
- Mints RDF resources with [rdflib](https://rdflib.readthedocs.io/) to describe KPIs, their SQL, and the columns they rely on.
- Serialises the resulting graph to Turtle (`kpis2.ttl`), using namespaces that make the triples easy to query.

## rdflib building blocks in play
- `Graph()`: an in-memory RDF graph where triples are stored before being written out.
- `Namespace()`: convenience wrappers for URI stems such as `http://example.com/kpi/`, letting you write `EX["total-revenue"]` instead of concatenating strings.
- Vocabulary terms from `RDF`, `RDFS`, and `SKOS`: these provide standard predicates like `rdf:type`, `rdfs:label`, and `skos:definition`.
  - RDF (Resource Description Framework) is the core data model: it lets you state simple triples like “subject–predicate–object,” e.g. use rdf:type to say a KPI is a certain class. RDFS (RDF Schema) layers schema vocabulary on top of that model so you can describe those classes and properties—rdfs:label, hierarchies (rdfs:subClassOf), domains, ranges, etc. In 0_guide.md they’re grouped together because the script uses both: RDF supplies the structural predicates, while RDFS adds the descriptive metadata for those resources.
- `Literal()` and `URIRef()`: rdflib value types for plain data values (strings, numbers) and concrete URIs.

## Custom namespaces the script binds
| Prefix | Base URI | Used for |
| --- | --- | --- |
| `ex` | `http://example.com/kpi/` | KPI resources and custom properties such as `ex:hasQuery` |
| `col` | `http://example.com/column/` | Column resources referenced by KPIs and SQL queries |
| `schema` | `http://schema.org/` | Reserved for optional descriptive metadata (not yet populated) |
| `qb` | `http://purl.org/linked-data/cube#` | Pre-bound for future alignment with the RDF Data Cube vocabulary |

Binding the prefixes early means any Turtle serialisation will reuse them, yielding human-readable triples like `ex:total-revenue` instead of long URIs.

## How KPI resources are minted
For every row in the CSV:
1. `slug()` normalises the KPI name (lower-case, hyphen separated) so it can safely appear in a URI.
2. A KPI resource `ex:<slug>` is created with:
   - `rdf:type ex:KPI`
   - `rdfs:label` containing the original KPI name
   - `skos:definition` mirroring the textual definition from the CSV
3. A query node `<ex:<slug>#query>` is linked via `ex:hasQuery`. It carries:
   - `rdf:type ex:SQLQuery`
   - `ex:sqlText` holding the SQL string as an explicit `xsd:string`
4. Every SQL column discovered by `extract_columns()` from `sql_columns.py` becomes a `col:<slug>` resource typed as `ex:Column`, labelled with the raw column name, and linked via both `ex:usesColumn` (from the KPI) and `ex:mentionsColumn` (from the query node).

These triples capture not only what each KPI measures but also the lineage from KPI → query → column, which is essential once you start traversing dependencies or reuse columns between KPIs.

## Control flow of `rdf_ingestion.py`
```mermaid
graph TD
    A[input.csv] --> B[DictReader rows]
    B --> C[build_graph]
    C -->|Graph of triples| D[kpis2.ttl]
```
- `main()` opens `input.csv`, feeds its rows into `build_graph()`, and writes the graph to `kpis2.ttl`.
- Swapping in a different CSV is as simple as pointing `DATA` at a new path or reusing `build_graph()` with another iterable of dictionaries.

## Linking back to the sample Turtle (`kpis.ttl`)
The provided `kpis.ttl` file is an example of what `rdf_ingestion.py` emits. Each KPI block follows the pattern described above, e.g.:
```turtle
ex:total-revenue a ex:KPI ;
    rdfs:label "Total_Revenue" ;
    ex:hasQuery <http://example.com/kpi/total-revenue#query> ;
    ex:usesColumn col:sale-price,
        col:status ;
    skos:definition "Total revenue generated from all completed orders" .
```
And at the bottom you will find the reusable column resources:
```turtle
col:sale-price a ex:Column ;
    rdfs:label "sale_price" .
```

## SPARQL things to try
Use these queries against `kpis.ttl` (or the freshly generated `kpis2.ttl`) to explore the graph.

### 1. List every KPI with its human-readable definition
```sparql
PREFIX ex: <http://example.com/kpi/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>

SELECT ?kpi ?label ?definition
WHERE {
  ?kpi a ex:KPI ;
       rdfs:label ?label ;
       skos:definition ?definition .
}
ORDER BY ?label
```
_Sample rows: `ex:average-order-value` · "Average_Order_Value" · "Average monetary value of orders placed by customers"_

### 2. Show which columns each KPI depends on
```sparql
PREFIX ex: <http://example.com/kpi/>
PREFIX col: <http://example.com/column/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?kpiLabel ?columnLabel
WHERE {
  ?kpi a ex:KPI ;
       rdfs:label ?kpiLabel ;
       ex:usesColumn ?column .
  ?column rdfs:label ?columnLabel .
}
ORDER BY ?kpiLabel ?columnLabel
```
_This surfaces, for example, that "Gross_Profit_Margin" and "Top_Selling_Products" both rely on `sale_price`._

### 3. Retrieve the SQL text associated with each KPI query
```sparql
PREFIX ex: <http://example.com/kpi/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>

SELECT ?kpiLabel ?sql
WHERE {
  ?kpi a ex:KPI ;
       rdfs:label ?kpiLabel ;
       ex:hasQuery ?query .
  ?query ex:sqlText ?sql .
}
ORDER BY ?kpiLabel
```
_A useful starting point when validating that the SQL behind a KPI matches its documented definition._

### 4. Find KPIs that reuse the same column
```sparql
PREFIX ex: <http://example.com/kpi/>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX col: <http://example.com/column/>

SELECT ?columnLabel (GROUP_CONCAT(?kpiLabel; separator=", ") AS ?kpis)
WHERE {
  ?kpi a ex:KPI ;
       rdfs:label ?kpiLabel ;
       ex:usesColumn ?column .
  ?column rdfs:label ?columnLabel .
}
GROUP BY ?columnLabel
HAVING (COUNT(?kpi) > 1)
ORDER BY DESC(COUNT(?kpi))
```
_You will see high-traffic columns such as `sale_price` appear in many KPIs, highlighting potential hotspots if that column changes upstream._

## Where to go next
- Extend the graph with provenance (e.g. `schema:creator`, `schema:inLanguage`) or Data Cube structures (`qb:MeasureProperty`) now that the namespaces are already prepared.
- Hook the SPARQL examples into a local triple store (Blazegraph, rdf4j, rdflib’s built-in SPARQL engine) so you can iterate on the ontology interactively.
