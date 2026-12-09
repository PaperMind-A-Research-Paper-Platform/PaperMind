import re

from backend.pipeline.utils.table_utils import table_to_text


class StructureAwareChunker:
    """
    Converts normalized MinerU elements into
    structure-aware chunks suitable for RAG.

    Design:
    - Section titles become metadata/context.
    - Text blocks are grouped within the same section/subsection.
    - Equations, tables, images and charts remain individual units.
    - References and footnotes remain separate.
    """

    SPECIAL_TYPES = {
        "equation",
        "table",
        "image",
        "chart",
        "reference",
        "footnote",
    }

    # MinerU places these in reading order, often in the middle of
    # a paragraph. They are emitted after the paragraph instead of
    # splitting it.
    FLOAT_TYPES = {
        "equation",
        "table",
        "image",
        "chart",
        "footnote",
    }

    def __init__(
        self,
        max_chars=1500,
        document_title=None
    ):

        # max size of one text chunk (whole paragraphs are kept
        # together; chunks never cross a section heading)
        self.max_chars = max_chars

        self.document_title = document_title

        self.chunk_counter = 0

    # ---------------------------------------------------------
    # CHUNK ID
    # ---------------------------------------------------------

    def _next_chunk_id(self):

        self.chunk_counter += 1

        return f"chunk_{self.chunk_counter:05d}"

    # ---------------------------------------------------------
    # TEXT CLEANING
    # ---------------------------------------------------------

    @staticmethod
    def clean_text(text):

        if not text:
            return ""

        text = str(text)

        text = re.sub(
            r"\s+",
            " ",
            text
        )

        return text.strip()

    # ---------------------------------------------------------
    # SENTENCE SPLITTING
    # ---------------------------------------------------------

    def split_sentences(self, text):

        return re.split(
            r"(?<=[.!?])\s+",
            text
        )

    # ---------------------------------------------------------
    # TEXT CHUNKING
    # ---------------------------------------------------------

    def split_text(self, text, limit=None):

        limit = self.max_chars if limit is None else limit
        if limit < 1:
            raise ValueError("The text chunk limit must be greater than zero.")

        text = self.clean_text(text)

        if not text:
            return []

        sentences = self.split_sentences(text)

        chunks = []

        current = ""

        for sentence in sentences:

            sentence = sentence.strip()

            if not sentence:
                continue

            candidate = (
                current + " " + sentence
            ).strip()

            if len(candidate) <= limit:

                current = candidate

            else:

                if current:
                    chunks.append(current)

                # Handle an unusually long sentence
                if len(sentence) > limit:

                    for i in range(
                        0,
                        len(sentence),
                        limit
                    ):

                        chunks.append(
                            sentence[
                                i:i + limit
                            ]
                        )

                    current = ""

                else:

                    current = sentence

        if current:
            chunks.append(current)

        return chunks

    # ---------------------------------------------------------
    # PARAGRAPHS -> PARENT SPLITS
    # ---------------------------------------------------------

    def group_paragraphs(self, paragraphs, element_ids, pages):
        """
        Packs whole paragraphs into chunks of at most
        max_chars. A paragraph longer than max_chars is split on
        sentence boundaries. Returns [(text, element_ids, pages)].
        """

        groups = []

        cur_text, cur_ids, cur_pages = "", [], []

        def close():

            nonlocal cur_text, cur_ids, cur_pages

            if cur_text:
                groups.append((
                    cur_text,
                    cur_ids,
                    sorted(set(cur_pages))
                ))

            cur_text, cur_ids, cur_pages = "", [], []

        for text, eid, page in zip(paragraphs, element_ids, pages):

            if len(text) > self.max_chars:

                close()

                for piece in self.split_text(text, limit=self.max_chars):

                    groups.append((piece, [eid], [page]))

                continue

            candidate = (cur_text + " " + text).strip()

            if len(candidate) > self.max_chars:
                close()
                candidate = text

            cur_text = candidate

            cur_ids = cur_ids + [eid]

            cur_pages = cur_pages + [page]

        close()

        return groups

    # ---------------------------------------------------------
    # CONTEXT HELPERS
    # ---------------------------------------------------------

    @staticmethod
    def section_path(section, subsection):

        return [
            x for x in (section, subsection) if x
        ]

    def context_header(self, section, subsection):

        parts = []

        if self.document_title:
            parts.append(self.document_title)

        parts += self.section_path(section, subsection)

        return " > ".join(parts)

    # ---------------------------------------------------------
    # CREATE TEXT CHUNK
    # ---------------------------------------------------------

    def create_text_chunk(
        self,
        text,
        document_id,
        pages,
        section,
        subsection,
        element_ids
    ):

        header = self.context_header(
            section,
            subsection
        )

        return {

            "chunk_id":
                self._next_chunk_id(),

            "document_id":
                document_id,

            "type":
                "text",

            "content":
                text,

            # Text to embed: content + heading context
            "embedding_text":
                f"{header}\n\n{text}" if header else text,

            "metadata": {

                "page":
                    pages[0] if pages else None,

                "page_start":
                    pages[0] if pages else None,

                "page_end":
                    pages[-1] if pages else None,

                "section":
                    section,

                "subsection":
                    subsection,

                "section_path":
                    self.section_path(
                        section,
                        subsection
                    ),

                "source_element_ids":
                    element_ids
            }
        }

    # ---------------------------------------------------------
    # CREATE SPECIAL CHUNK
    # ---------------------------------------------------------

    def create_special_chunk(
        self,
        element,
        document_id
    ):

        etype = element.get("type")

        metadata = {

            "page":
                element.get("page"),

            "page_start":
                element.get("page"),

            "page_end":
                element.get("page"),

            "section":
                element.get("section"),

            "subsection":
                element.get("subsection"),

            "section_path":
                self.section_path(
                    element.get("section"),
                    element.get("subsection")
                ),

            "source_element_ids":
                [element.get("element_id")]
        }

        # Asset (image crop), caption, label, etc.
        for key in (
            "asset_path",
            "caption",
            "label",
            "footnotes",
            "equation_number",
            "table_format",
            "ref_id",
            "year",
            "arxiv_id",
        ):

            value = element.get(key)

            if value:
                metadata[key] = value

        raw = element.get("content") or ""

        # Tables / equations must keep their newlines
        if etype in ("table", "equation"):
            content = raw.strip()
        else:
            content = self.clean_text(raw)

        # Embedding text: what a user would search for
        embed = []

        if metadata.get("label"):
            embed.append(metadata["label"])

        if metadata.get("caption"):
            embed.append(metadata["caption"])

        if etype == "table":
            body = table_to_text(
                content,
                metadata.get("table_format")
            )
        else:
            body = content

        if body:
            embed.append(body)

        for note in metadata.get("footnotes", []):
            embed.append(note)

        embedding_text = "\n".join(embed)

        header = self.context_header(
            element.get("section"),
            element.get("subsection")
        )

        if header and etype not in ("reference", "footnote"):
            embedding_text = (
                f"{header}\n\n{embedding_text}"
            )

        return {

            "chunk_id":
                self._next_chunk_id(),

            "document_id":
                document_id,

            "type":
                etype,

            "content":
                content,

            "embedding_text":
                embedding_text,

            "metadata":
                metadata
        }

    # ---------------------------------------------------------
    # CREATE CHUNKS
    # ---------------------------------------------------------

    def create_chunks(
        self,
        elements,
        document_id
    ):

        chunks = []

        text_buffer = []

        current_section = None
        current_subsection = None

        current_pages = []

        pending_floats = []

        current_element_ids = []

        # -----------------------------------------------------
        # FLUSH TEXT BUFFER
        # -----------------------------------------------------

        def flush_text():

            nonlocal text_buffer
            nonlocal current_element_ids
            nonlocal current_pages

            if not text_buffer:
                emit_floats()
                return

            groups = self.group_paragraphs(
                text_buffer,
                current_element_ids,
                current_pages
            )

            for text, ids, grp_pages in groups:

                chunks.append(
                    self.create_text_chunk(
                        text,
                        document_id,
                        grp_pages,
                        current_section,
                        current_subsection,
                        ids
                    )
                )

            text_buffer = []

            current_element_ids = []

            current_pages = []

            emit_floats()

        def emit_floats():

            for element in pending_floats:

                chunks.append(
                    self.create_special_chunk(
                        element,
                        document_id
                    )
                )

            pending_floats.clear()

        # -----------------------------------------------------
        # PROCESS ELEMENTS
        # -----------------------------------------------------

        for element in elements:

            element_type = element.get(
                "type"
            )

            # ================================================
            # SECTION TITLE
            # ================================================

            if element_type == "section_title":

                # Finish previous text
                flush_text()

                # IMPORTANT:
                # Section title itself is NOT a chunk.

                current_section = (
                    element.get(
                        "section"
                    )
                )

                current_subsection = (
                    element.get(
                        "subsection"
                    )
                )

                continue

            # ================================================
            # NORMAL TEXT
            # ================================================

            if element_type == "text":

                element_page = element.get(
                    "page"
                )

                element_section = element.get(
                    "section"
                )

                element_subsection = element.get(
                    "subsection"
                )

                # If section changes, flush previous text
                if (
                    text_buffer
                    and
                    (
                        element_section
                        != current_section
                        or
                        element_subsection
                        != current_subsection
                    )
                ):

                    flush_text()

                current_section = (
                    element_section
                )

                current_subsection = (
                    element_subsection
                )

                content = self.clean_text(
                    element.get(
                        "content",
                        ""
                    )
                )

                if content:

                    text_buffer.append(
                        content
                    )

                    current_pages.append(
                        element_page
                    )

                    current_element_ids.append(
                        element.get(
                            "element_id"
                        )
                    )

                continue

            # ================================================
            # SPECIAL CONTENT
            # ================================================

            if element_type in self.SPECIAL_TYPES:

                # Do not split a paragraph that a figure, table
                # or footnote interrupts: emit it after the text.
                if (
                    element_type in self.FLOAT_TYPES
                    and text_buffer
                ):

                    pending_floats.append(element)

                    continue

                # Finish text before special content
                flush_text()

                special_chunk = (
                    self.create_special_chunk(
                        element,
                        document_id
                    )
                )

                chunks.append(
                    special_chunk
                )

                continue

            # ================================================
            # UNKNOWN TYPES
            # ================================================

            flush_text()

            content = self.clean_text(
                element.get(
                    "content",
                    ""
                )
            )

            if content:

                chunks.append({

                    "chunk_id":
                        self._next_chunk_id(),

                    "document_id":
                        document_id,

                    "type":
                        element_type,

                    "content":
                        content,

                    "metadata": {

                        "page":
                            element.get(
                                "page"
                            ),

                        "section":
                            element.get(
                                "section"
                            ),

                        "subsection":
                            element.get(
                                "subsection"
                            ),

                        "source_element_ids":
                            [
                                element.get(
                                    "element_id"
                                )
                            ]
                    }
                })

        # Flush remaining text
        flush_text()

        self.assign_float_sections(chunks)

        return chunks

    # ---------------------------------------------------------
    # FIX SECTION OF FIGURES / TABLES
    # ---------------------------------------------------------

    MENTION_RE = re.compile(
        r"\b(Figure|Fig\.|Table)\s+(\d+)",
        re.IGNORECASE
    )

    def assign_float_sections(self, chunks):
        """
        Reading order often puts a table/figure just before the next
        heading, so it lands in the wrong section. A float belongs
        where the text refers to it ("see Table 2"), so use
        the section of the nearest such mention.
        """

        mentions = {}

        for c in chunks:

            if c["type"] != "text":
                continue

            for m in self.MENTION_RE.finditer(c["content"]):

                kind = (
                    "Table"
                    if m.group(1).lower() == "table"
                    else "Figure"
                )

                mentions.setdefault(
                    f"{kind} {m.group(2)}",
                    []
                ).append(c)

        for c in chunks:

            meta = c["metadata"]

            label = meta.get("label")

            if (
                not label
                or c["type"] not in ("table", "image", "chart")
                or label not in mentions
            ):
                continue

            # Reading order prints a float before the heading it
            # belongs to, so only a mention that comes AFTER it can
            # move it. The first such mention wins.
            position = chunks.index(c)

            later = [
                m for m in mentions[label]
                if chunks.index(m) > position
            ]

            if not later:
                continue

            src = later[0]

            smeta = src["metadata"]

            if (
                smeta["section"] == meta["section"]
                and smeta["subsection"] == meta["subsection"]
            ):
                continue

            meta["layout_section"] = {
                "section": meta["section"],
                "subsection": meta["subsection"],
            }

            meta["section"] = smeta["section"]

            meta["subsection"] = smeta["subsection"]

            meta["section_path"] = list(smeta["section_path"])

            header = self.context_header(
                meta["section"],
                meta["subsection"]
            )

            body = c["embedding_text"].split("\n\n", 1)[-1]

            c["embedding_text"] = f"{header}\n\n{body}"
