import re


CITATION_RE = re.compile(
    r"\[(\d+(?:\s*[,;–-]\s*\d+)*)\]"
)

VISUAL_RE = re.compile(
    r"\b(Figure|Fig\.|Table)\s+(\d+)",
    re.IGNORECASE
)

SECTION_RE = re.compile(
    r"\b(?:Section|Sec\.)\s+(\d+(?:\.\d+)*)",
    re.IGNORECASE
)


def expand_citation(group):
    """'5, 2, 35' -> [5, 2, 35];  '1-3' -> [1, 2, 3]"""

    ids = []

    for part in re.split(r"\s*[,;]\s*", group):

        rng = re.split(r"\s*[–-]\s*", part)

        if len(rng) == 2 and all(r.isdigit() for r in rng):

            lo, hi = int(rng[0]), int(rng[1])

            if 0 < hi - lo < 50:
                ids.extend(range(lo, hi + 1))
                continue

        ids.extend(int(r) for r in rng if r.isdigit())

    return ids


def normalize_label(kind, number):

    kind = "Table" if kind.lower() == "table" else "Figure"

    return f"{kind} {number}"


def build_citation_graph(chunks):
    """
    Builds a graph over chunks.

    Edge types:
      cites           text chunk  -> reference chunk   ("[5, 2]")
      mentions        text chunk  -> figure/chart/table chunk ("Figure 1")
      refers_to_section text chunk -> first text chunk of a section ("Section 3.2")

    Returns {"nodes": [...], "edges": [...], "stats": {...}}.
    """

    ref_by_id = {}
    visual_by_label = {}
    section_first_chunk = {}

    for c in chunks:

        meta = c["metadata"]

        if c["type"] == "reference" and meta.get("ref_id"):
            ref_by_id[meta["ref_id"]] = c["chunk_id"]

        elif meta.get("label"):
            visual_by_label[meta["label"]] = c["chunk_id"]

        if c["type"] == "text":

            for title in (
                meta.get("subsection"),
                meta.get("section")
            ):

                m = re.match(r"^(\d+(?:\.\d+)*)\b", title or "")

                if m:
                    section_first_chunk.setdefault(
                        m.group(1),
                        c["chunk_id"]
                    )

    edges = []
    seen = set()
    unresolved = []

    def add(src, dst, etype, **extra):

        key = (src, dst, etype)

        if key in seen or src == dst:
            return

        seen.add(key)

        edges.append({
            "source": src,
            "target": dst,
            "type": etype,
            **extra
        })

    for c in chunks:

        if c["type"] != "text":
            continue

        text = c["content"]

        for m in CITATION_RE.finditer(text):

            for ref_id in expand_citation(m.group(1)):

                target = ref_by_id.get(ref_id)

                if target:
                    add(
                        c["chunk_id"],
                        target,
                        "cites",
                        ref_id=ref_id
                    )

                else:
                    unresolved.append(
                        (c["chunk_id"], ref_id)
                    )

        for m in VISUAL_RE.finditer(text):

            label = normalize_label(m.group(1), m.group(2))

            target = visual_by_label.get(label)

            if target:
                add(
                    c["chunk_id"],
                    target,
                    "mentions",
                    label=label
                )

        for m in SECTION_RE.finditer(text):

            target = section_first_chunk.get(m.group(1))

            if target:
                add(
                    c["chunk_id"],
                    target,
                    "refers_to_section",
                    section=m.group(1)
                )

    nodes = [
        {
            "chunk_id": c["chunk_id"],
            "type": c["type"],
            "label": c["metadata"].get("label"),
            "ref_id": c["metadata"].get("ref_id"),
            "page": c["metadata"].get("page"),
        }
        for c in chunks
        if c["type"] in (
            "text", "reference", "table", "image", "chart"
        )
    ]

    stats = {}

    for e in edges:
        stats[e["type"]] = stats.get(e["type"], 0) + 1

    stats["unresolved_citations"] = len(unresolved)

    return {
        "nodes": nodes,
        "edges": edges,
        "stats": stats
    }
