"""Per-user paper citation network backed by Neo4j."""
import asyncio
import hashlib
import re
from backend.config import (
    NEO4J_DATABASE,
    NEO4J_PASSWORD,
    NEO4J_URI,
    NEO4J_USERNAME,
)

DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s<>\"']+", re.IGNORECASE)
ARXIV_RE = re.compile(r"\barxiv\s*:?\s*(\d{4}\.\d{4,5})(?:v\d+)?", re.IGNORECASE)
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")

_driver = None
_driver_lock = asyncio.Lock()
_constraints_ready = False


def _doi(text: str) -> str | None:
    match = DOI_RE.search(text or "")
    if not match:
        return None
    return match.group(0).rstrip(".,;:)]}").lower()


def _arxiv_id(text: str) -> str | None:
    match = ARXIV_RE.search(text or "")
    return match.group(1).lower() if match else None


def _paper_key(owner_id: str, document_id: str, doi: str | None, arxiv_id: str | None) -> str:
    owner = str(owner_id)
    if doi:
        return f"{owner}|doi|{doi}"
    if arxiv_id:
        return f"{owner}|arxiv|{arxiv_id}"
    return f"{owner}|document|{document_id}"


def _normalized_reference(text: str) -> str:
    text = re.sub(r"^\s*\[\d+\]\s*", "", text or "")
    return re.sub(r"\W+", " ", text.casefold(), flags=re.UNICODE).strip()


def extract_network_data(
    owner_id: str,
    document_id: str,
    title: str,
    elements: list[dict],
) -> tuple[dict, list[dict], list[dict]]:
    """Derive a canonical uploaded-paper identity and its bibliography targets."""
    front_matter = "\n".join(
        element.get("content", "")
        for element in elements
        if element.get("type") == "text" and (element.get("page") or 1) <= 2
    )
    document_doi = _doi(front_matter)
    document_arxiv = _arxiv_id(front_matter)
    years = YEAR_RE.findall(front_matter)
    paper = {
        "paper_key": _paper_key(owner_id, document_id, document_doi, document_arxiv),
        "owner_id": str(owner_id),
        "document_id": document_id,
        "title": title or "Untitled paper",
        "doi": document_doi,
        "arxiv_id": document_arxiv,
        "year": int(years[0]) if years else None,
    }

    references = []
    unresolved = []
    for ordinal, element in enumerate(
        (item for item in elements if item.get("type") == "reference")
    ):
        text = (element.get("content") or "").strip()
        if not text:
            continue
        reference_doi = _doi(text) or element.get("doi")
        reference_arxiv = _arxiv_id(text) or element.get("arxiv_id")
        ref_id = element.get("ref_id")
        citation_id = f"{document_id}:{ref_id if ref_id is not None else ordinal}"
        common = {
            "citation_id": citation_id,
            "ref_id": ref_id,
            "reference_text": text[:4000],
            "title": text[:500],
            "year": element.get("year"),
            "doi": reference_doi,
            "arxiv_id": reference_arxiv,
        }
        if reference_doi or reference_arxiv:
            references.append({
                **common,
                "paper_key": _paper_key(
                    owner_id,
                    document_id,
                    reference_doi,
                    reference_arxiv,
                ),
            })
        else:
            normalized = _normalized_reference(text)
            if not normalized:
                continue
            reference_key = f"{owner_id}|reference|{hashlib.sha256(normalized.encode('utf-8')).hexdigest()}"
            unresolved.append({**common, "reference_key": reference_key})
    return paper, references, unresolved


async def _get_driver():
    global _driver
    if not NEO4J_URI:
        return None
    if _driver is None:
        async with _driver_lock:
            if _driver is None:
                from neo4j import AsyncGraphDatabase

                _driver = AsyncGraphDatabase.driver(
                    NEO4J_URI,
                    auth=(NEO4J_USERNAME, NEO4J_PASSWORD),
                )
    return _driver


async def _ensure_constraints(driver) -> None:
    global _constraints_ready
    if _constraints_ready:
        return
    await driver.execute_query(
        "CREATE CONSTRAINT paper_key_unique IF NOT EXISTS "
        "FOR (paper:Paper) REQUIRE paper.paper_key IS UNIQUE",
        database_=NEO4J_DATABASE,
    )
    await driver.execute_query(
        "CREATE CONSTRAINT reference_key_unique IF NOT EXISTS "
        "FOR (reference:Reference) REQUIRE reference.reference_key IS UNIQUE",
        database_=NEO4J_DATABASE,
    )
    _constraints_ready = True


async def sync_document_citations(
    owner_id: str,
    document_id: str,
    title: str,
    elements: list[dict],
) -> dict:
    driver = await _get_driver()
    if driver is None:
        return {"status": "disabled", "paper_key": None, "reference_count": 0}

    paper, references, unresolved = extract_network_data(
        owner_id, document_id, title, elements
    )
    await _ensure_constraints(driver)

    async def write_graph(transaction):
        await (await transaction.run(
            "MERGE (source:Paper {paper_key: $paper_key}) "
            "SET source.owner_id = $owner_id, source.document_id = $document_id, "
            "source.title = $title, source.doi = $doi, "
            "source.arxiv_id = $arxiv_id, source.year = $year, "
            "source.uploaded = true",
            paper,
        )).consume()
        await (await transaction.run(
            "MATCH (source:Paper {paper_key: $paper_key}) "
            "OPTIONAL MATCH (source)-[citation:CITES]->() "
            "DELETE citation",
            {"paper_key": paper["paper_key"]},
        )).consume()
        if references:
            await (await transaction.run(
                "MATCH (source:Paper {paper_key: $source_key}) "
                "UNWIND $references AS item "
                "MERGE (target:Paper {paper_key: item.paper_key}) "
                "ON CREATE SET target.owner_id = $owner_id, "
                "target.title = item.title, target.uploaded = false "
                "SET target.owner_id = $owner_id, "
                "target.title = coalesce(target.title, item.title), "
                "target.doi = coalesce(target.doi, item.doi), "
                "target.arxiv_id = coalesce(target.arxiv_id, item.arxiv_id), "
                "target.year = coalesce(target.year, item.year) "
                "MERGE (source)-[citation:CITES {citation_id: item.citation_id}]->(target) "
                "SET citation.ref_id = item.ref_id, "
                "citation.reference_text = item.reference_text",
                {
                    "source_key": paper["paper_key"],
                    "owner_id": str(owner_id),
                    "references": references,
                },
            )).consume()
        if unresolved:
            await (await transaction.run(
                "MATCH (source:Paper {paper_key: $source_key}) "
                "UNWIND $references AS item "
                "MERGE (target:Reference {reference_key: item.reference_key}) "
                "ON CREATE SET target.owner_id = $owner_id, "
                "target.title = item.title, "
                "target.reference_text = item.reference_text, "
                "target.year = item.year "
                "MERGE (source)-[citation:CITES {citation_id: item.citation_id}]->(target) "
                "SET citation.ref_id = item.ref_id, "
                "citation.reference_text = item.reference_text",
                {
                    "source_key": paper["paper_key"],
                    "owner_id": str(owner_id),
                    "references": unresolved,
                },
            )).consume()

    async with driver.session(database=NEO4J_DATABASE) as session:
        await session.execute_write(write_graph)

    return {
        "status": "ready",
        "paper_key": paper["paper_key"],
        "reference_count": len(references) + len(unresolved),
    }


async def get_document_citation_network(
    owner_id: str,
    document_id: str,
    edge_limit: int = 1500,
) -> dict:
    driver = await _get_driver()
    if driver is None:
        return {"status": "disabled", "nodes": [], "edges": []}
    await _ensure_constraints(driver)
    owner = str(owner_id)

    source_records, _, _ = await driver.execute_query(
        "MATCH (source:Paper {owner_id: $owner_id, document_id: $document_id}) "
        "RETURN {id: source.paper_key, kind: 'paper', title: source.title, "
        "document_id: source.document_id, uploaded: true, doi: source.doi, "
        "arxiv_id: source.arxiv_id, year: source.year} AS node LIMIT 1",
        owner_id=owner,
        document_id=document_id,
        database_=NEO4J_DATABASE,
    )
    edge_records, _, _ = await driver.execute_query(
        "MATCH (source:Paper {owner_id: $owner_id, document_id: $document_id})-"
        "[citation:CITES]->(target) "
        "WHERE target.owner_id = $owner_id "
        "RETURN source.paper_key AS source, "
        "CASE WHEN target:Paper THEN target.paper_key ELSE target.reference_key END AS target, "
        "CASE WHEN target:Paper THEN {id: target.paper_key, kind: 'paper', "
        "title: target.title, document_id: target.document_id, "
        "uploaded: coalesce(target.uploaded, false), doi: target.doi, "
        "arxiv_id: target.arxiv_id, year: target.year} "
        "ELSE {id: target.reference_key, kind: 'reference', "
        "title: target.title, year: target.year} END AS node, "
        "citation.ref_id AS ref_id, citation.reference_text AS reference_text "
        "ORDER BY ref_id LIMIT $edge_limit",
        owner_id=owner,
        document_id=document_id,
        edge_limit=edge_limit,
        database_=NEO4J_DATABASE,
    )
    nodes_by_id = {
        record["node"]["id"]: record["node"]
        for record in source_records
    }
    for record in edge_records:
        nodes_by_id[record["node"]["id"]] = record["node"]
    edges = [
        {
            "source": record["source"],
            "target": record["target"],
            "type": "CITES",
            "ref_id": record["ref_id"],
            "reference_text": record["reference_text"],
        }
        for record in edge_records
    ]
    return {
        "status": "ready",
        "document_id": document_id,
        "nodes": list(nodes_by_id.values()),
        "edges": edges,
    }


async def close_driver() -> None:
    global _driver, _constraints_ready
    if _driver is not None:
        await _driver.close()
        _driver = None
        _constraints_ready = False
