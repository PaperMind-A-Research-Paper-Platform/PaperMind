import base64
import mimetypes
import os
from pathlib import Path

from langchain_core.messages import HumanMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.runnables import RunnableLambda

from backend.pipeline.rag.env import load_env
from backend.pipeline.rag.textclean import clean_chunk_text, latex_to_text

load_env()

GROQ_MODEL = "openai/gpt-oss-120b"
GROQ_VISION_MODEL = os.environ.get(
    "GROQ_VISION_MODEL",
    "qwen/qwen3.8-27b",
)
MAX_VISION_IMAGES = 3
MAX_VISION_IMAGE_BYTES = 10 * 1024 * 1024

SYSTEM = (
    "You answer questions about a research paper using ONLY the numbered "
    "context passages provided. Cite passages inline like [1], [2]. "
    "Format your answer as Markdown when it improves readability: use clear "
    "headings, concise paragraphs, bullet or numbered lists, and bold key "
    "terms. Do not return HTML. Write formulas in readable text, e.g. "
    "softmax(Q*K^T / sqrt(d_k))*V; do not use LaTeX commands or dollar "
    "delimiters. "
    "When image inputs are attached, inspect them as evidence and connect "
    "observations to the numbered source passages. Do not guess unreadable "
    "chart values. "
    "If the context does not contain the answer, say so plainly."
)

ANSWER_PROMPT = ChatPromptTemplate.from_messages([
    ("system", SYSTEM),
    MessagesPlaceholder(variable_name="messages"),
])


def build_prompt(question, hits):
    parts = []
    for n, h in enumerate(hits, 1):
        c, m = h["chunk"], h["chunk"]["metadata"]
        body = clean_chunk_text(c)
        parts.append(f"[{n}] (page {m.get('page')}, "
                     f"section: {m.get('section')}, type: {c['type']})\n{body}")
    return ("Context:\n\n" + "\n\n".join(parts)
            + f"\n\nQuestion: {question}")


def collect_vision_images(hits, image_root):
    """Load up to three safe, local image assets referenced by retrieved hits."""
    if image_root is None:
        return []

    root = Path(image_root).resolve()
    images = []
    seen = set()
    for rank, hit in enumerate(hits, 1):
        metadata = hit["chunk"].get("metadata", {})
        asset_path = metadata.get("asset_path")
        if not asset_path:
            continue
        try:
            asset = (root / asset_path).resolve(strict=True)
            asset.relative_to(root)
            if not asset.is_file() or asset in seen:
                continue
            mime_type, _ = mimetypes.guess_type(asset.name)
            if not mime_type or not mime_type.startswith("image/"):
                continue
            if asset.stat().st_size > MAX_VISION_IMAGE_BYTES:
                continue
            encoded = base64.b64encode(asset.read_bytes()).decode("ascii")
        except (OSError, ValueError):
            continue

        seen.add(asset)
        images.append({
            "rank": rank,
            "page": metadata.get("page"),
            "label": metadata.get("label"),
            "caption": metadata.get("caption"),
            "data_url": f"data:{mime_type};base64,{encoded}",
        })
        if len(images) >= MAX_VISION_IMAGES:
            break
    return images


def _response_text(response):
    """Normalize chat replies and multimodal text blocks to plain text."""
    content = response.content if hasattr(response, "content") else response
    if isinstance(content, list):
        return "\n".join(
            part.get("text", "") if isinstance(part, dict) else str(part)
            for part in content
        )
    return str(content)


def generate(question, hits, model=GROQ_MODEL, image_root=None):
    """Return an answer, using retrieved figures when a vision model is available."""
    if os.environ.get("GROQ_API_KEY"):
        from langchain_groq import ChatGroq

        images = collect_vision_images(hits, image_root)
        selected_model = GROQ_VISION_MODEL if images else model
        content = [{"type": "text", "text": build_prompt(question, hits)}]
        for image in images:
            details = [f"Source [{image['rank']}]"]
            if image["page"] is not None:
                details.append(f"page {image['page']}")
            if image["label"]:
                details.append(image["label"])
            if image["caption"]:
                details.append(image["caption"])
            content.append({"type": "text", "text": "Attached figure: " + ", ".join(details)})
            content.append({
                "type": "image_url",
                "image_url": {"url": image["data_url"]},
            })

        chat_model = ChatGroq(
            model=selected_model,
            temperature=0.2,
            max_tokens=1500,
        )
        answer_chain = (
            ANSWER_PROMPT
            | chat_model
            | RunnableLambda(_response_text)
            | StrOutputParser()
        )
        answer = answer_chain.invoke({
            "messages": [HumanMessage(content=content)],
        })
        suffix = f" (vision: {len(images)} image{'s' if len(images) != 1 else ''})" if images else ""
        return latex_to_text(answer), f"llm: {selected_model}{suffix}"
    top = hits[0]["chunk"]
    return ("(No GROQ_API_KEY set, so no LLM generation. "
            "Best matching passage:)\n\n"
            + clean_chunk_text(top)), \
        "extractive"
