import json
import logging
import os
import shlex
import subprocess
import sys
import tempfile
from collections import Counter
from functools import lru_cache
from pathlib import Path

from backend.pipeline.chunking.text_chunker import StructureAwareChunker
from backend.pipeline.config import MAX_CHUNK_CHARACTERS
from backend.pipeline.graph.citation_graph import build_citation_graph
from backend.pipeline.parser.mineru_parser import MinerUParser
from backend.pipeline.parser.normalizer import DocumentNormalizer
from backend.pipeline.rag.embedder import Embedder
from backend.pipeline.rag.generator import generate
from backend.pipeline.rag.index import VectorIndex
from backend.pipeline.utils.file_utils import save_chunks_markdown, save_json

from backend.config import MINERU_COMMAND, MINERU_TIMEOUT_SECONDS

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _get_embedder() -> Embedder:
    return Embedder()


def _write_status(document_dir: Path, status: dict) -> None:
    status_path = document_dir / "status.json"
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=document_dir,
        delete=False,
    ) as temporary_file:
        json.dump(status, temporary_file, ensure_ascii=False, indent=2)
        temporary_path = Path(temporary_file.name)
    os.replace(temporary_path, status_path)


def read_status(document_dir: Path) -> dict:
    status_path = document_dir / "status.json"
    if not status_path.is_file():
        raise FileNotFoundError("Document does not exist.")
    return json.loads(status_path.read_text(encoding="utf-8"))


def _find_structured_content(document_dir: Path) -> Path:
    candidates = sorted(document_dir.rglob("structured_content.json"))
    if not candidates:
        raise FileNotFoundError(
            "MinerU did not create structured_content.json. Configure "
            "MINERU_COMMAND to produce the pages/blocks JSON format expected "
            "by this pipeline, or upload that JSON with the PDF."
        )
    return candidates[0]


def _run_mineru(pdf_path: Path, document_dir: Path) -> Path:
    if not MINERU_COMMAND:
        raise RuntimeError(
            "PDF extraction is not configured. Set MINERU_COMMAND to a "
            "MinerU command template containing {input} and {output_dir}, "
            "or upload compatible structured_content JSON."
        )

    output_dir = document_dir / "mineru"
    output_dir.mkdir(parents=True, exist_ok=True)
    values = {
        "input": str(pdf_path.resolve()),
        "output_dir": str(output_dir.resolve()),
        "python": sys.executable,
    }
    template = shlex.split(MINERU_COMMAND)
    try:
        command = [
            argument.format(**values)
            for argument in template
        ]
    except (KeyError, ValueError) as error:
        raise ValueError(
            "MINERU_COMMAND must be a valid command template using only "
            "{input}, {output_dir}, and {python} placeholders."
        ) from error

    if not command or not any("{input}" in item for item in template):
        raise ValueError("MINERU_COMMAND must include the {input} placeholder.")
    if not any(
        "{output_dir}" in item for item in template
    ):
        raise ValueError(
            "MINERU_COMMAND must include the {output_dir} placeholder."
        )

    result = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        timeout=MINERU_TIMEOUT_SECONDS,
    )
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip()
        raise RuntimeError(
            f"MinerU extraction failed with exit code {result.returncode}: "
            f"{detail[-2000:]}"
        )
    return _find_structured_content(output_dir)


def _resolve_generated_asset_paths(
    elements: list[dict],
    structured_file: Path,
    document_dir: Path,
) -> None:
    document_root = document_dir.resolve()
    extraction_root = (document_dir / "mineru").resolve()
    search_roots = []
    current = structured_file.parent.resolve()
    while current == extraction_root or extraction_root in current.parents:
        search_roots.append(current)
        if current == extraction_root:
            break
        current = current.parent

    for element in elements:
        asset_path = element.get("asset_path")
        if not isinstance(asset_path, str) or not asset_path:
            continue

        asset = Path(asset_path)
        candidates = (
            [asset]
            if asset.is_absolute()
            else [root / asset for root in search_roots]
        )
        for candidate in candidates:
            try:
                resolved = candidate.resolve(strict=True)
            except OSError:
                continue
            if resolved.is_file() and extraction_root in resolved.parents:
                element["asset_path"] = resolved.relative_to(
                    document_root
                ).as_posix()
                break
        else:
            logger.warning(
                "MinerU asset %r for element %s was not found inside %s",
                asset_path,
                element.get("element_id"),
                extraction_root,
            )


def process_document(document_id: str, document_dir: Path) -> None:
    status = read_status(document_dir)
    status.update(status="processing", error=None)
    _write_status(document_dir, status)

    try:
        structured_file = document_dir / "structured_content.json"
        generated_by_mineru = not structured_file.is_file()
        if not structured_file.is_file():
            structured_file = _run_mineru(
                document_dir / "original.pdf", document_dir
            )

        parser = MinerUParser(structured_file)
        data = parser.load()
        pages = parser.get_pages()
        if not pages:
            raise ValueError(
                "MinerU output must contain at least one page in a 'pages' list."
            )

        normalizer = DocumentNormalizer(document_id)
        elements = normalizer.normalize(data)
        if generated_by_mineru:
            _resolve_generated_asset_paths(
                elements,
                structured_file,
                document_dir,
            )
        document_title = (
            normalizer.title or document_dir.name
        )
        chunks = StructureAwareChunker(
            max_chars=MAX_CHUNK_CHARACTERS,
            document_title=document_title,
        ).create_chunks(elements, document_id)
        if not chunks:
            raise ValueError("The uploaded document produced no searchable chunks.")

        graph = build_citation_graph(chunks)
        save_json(
            document_dir / "normalized_document.json",
            {
                "document_id": document_id,
                "source": "MinerU",
                "title": normalizer.title,
                "elements": elements,
            },
        )
        save_json(
            document_dir / "chunks.json",
            {
                "document_id": document_id,
                "title": document_title,
                "chunks": chunks,
            },
        )
        save_json(document_dir / "citation_graph.json", graph)
        save_chunks_markdown(document_dir / "chunks.md", chunks)

        embedder = _get_embedder()
        index = VectorIndex.create(chunks, embedder, document_dir / "index")
        index.close()

        status.update(
            status="ready",
            title=document_title,
            page_count=len(pages),
            element_count=len(elements),
            chunk_count=len(chunks),
            chunk_types=dict(Counter(chunk["type"] for chunk in chunks)),
            citation_graph_stats=graph["stats"],
            citation_node_count=len(graph["nodes"]),
            citation_edge_count=len(graph["edges"]),
            error=None,
        )
        _write_status(document_dir, status)
    except Exception as error:
        logger.exception("Document processing failed for %s", document_id)
        status.update(status="failed", error=str(error))
        _write_status(document_dir, status)


def answer_question(
    document_id: str,
    document_dir: Path,
    question: str,
    k: int,
    mode: str,
    include_references: bool,
) -> dict:
    embedder = _get_embedder()
    index = VectorIndex.load(document_dir / "index", embedder)
    try:
        hits = index.search(
            question,
            k=k,
            mode=mode,
            exclude_types=() if include_references else ("reference",),
        )
    finally:
        index.close()
    if not hits:
        raise ValueError("No relevant chunks were found for this question.")

    answer_text, answer_mode = generate(
        question,
        hits,
        image_root=document_dir,
    )
    sources = []
    for rank, hit in enumerate(hits, start=1):
        chunk = hit["chunk"]
        metadata = chunk["metadata"]
        sources.append(
            {
                "rank": rank,
                "chunk_id": chunk["chunk_id"],
                "type": chunk["type"],
                "page": metadata.get("page"),
                "section": metadata.get("section"),
                "content": chunk["content"][:1000],
                "asset_path": metadata.get("asset_path"),
                "caption": metadata.get("caption"),
                "label": metadata.get("label"),
                "score": hit["score"],
                "dense_score": hit["dense"],
                "bm25_score": hit["bm25"],
            }
        )

    return {
        "document_id": document_id,
        "question": question,
        "answer": answer_text,
        "answer_mode": answer_mode,
        "sources": sources,
    }
