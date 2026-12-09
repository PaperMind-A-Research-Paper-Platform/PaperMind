import re


class DocumentNormalizer:

    TEXT_TYPES = {
        "text"
    }

    TITLE_TYPES = {
        "paragraph_title"
    }

    EQUATION_TYPES = {
        "equation"
    }

    TABLE_TYPES = {
        "table"
    }

    VISUAL_TYPES = {
        "image",
        "chart"
    }

    REFERENCE_TYPES = {
        "ref_text"
    }

    FOOTNOTE_TYPES = {
        "page_footnote"
    }

    IGNORE_TYPES = {
        "page_number",
        "footer",
        "aside_text"
    }

    def __init__(self, document_id):

        self.document_id = document_id

        self.current_section = "Front Matter"
        self.current_subsection = None

        self.title = None

        self.element_counter = 0

    # --------------------------------------------------------
    # TEXT CLEANING
    # --------------------------------------------------------

    @staticmethod
    def clean_text(text):

        if text is None:
            return ""

        if not isinstance(text, str):
            text = str(text)

        text = text.replace(
            "\n",
            " "
        )

        text = re.sub(
            r"\s+",
            " ",
            text
        )

        return text.strip()

    @staticmethod
    def clean_raw(text):
        """Strip only; keeps newlines so markdown/HTML tables survive."""

        if not isinstance(text, str):
            return ""

        return text.strip()

    # --------------------------------------------------------
    # RECURSIVE CONTENT EXTRACTION
    # --------------------------------------------------------

    def extract_content(self, content):

        if content is None:
            return ""

        if isinstance(content, str):

            return self.clean_text(
                content
            )

        if isinstance(content, list):

            parts = []

            for item in content:

                value = self.extract_content(
                    item
                )

                if value:
                    parts.append(value)

            return " ".join(parts)

        if isinstance(content, dict):

            if "content" in content:

                return self.extract_content(
                    content["content"]
                )

            for key in [
                "text",
                "value",
                "latex"
            ]:

                if key in content:

                    return self.extract_content(
                        content[key]
                    )

        return ""

    # --------------------------------------------------------
    # ASSET
    # --------------------------------------------------------

    def find_asset(self, block):

        possible_keys = [
            "image_source",
            "img_path",
            "image_path",
            "asset_path",
            "path",
            "image",
            "img"
        ]

        for key in possible_keys:

            value = block.get(key)

            if isinstance(value, str):

                return value

            if isinstance(value, dict):

                for nested_key in [
                    "path",
                    "img_path",
                    "image_path"
                ]:

                    nested_value = (
                        value.get(nested_key)
                    )

                    if isinstance(
                        nested_value,
                        str
                    ):

                        return nested_value

        return None

    # --------------------------------------------------------
    # CAPTION
    # --------------------------------------------------------

    LABEL_RE = re.compile(
        r"^\s*(Figure|Fig\.|Table)\s+(\d+)",
        re.IGNORECASE
    )

    def find_caption(self, block):
        """
        MinerU stores captions as a list of
        {"bbox":..., "content":...}. Keep only real
        "Figure N" / "Table N" captions when present
        (MinerU can add stray page headings).
        """

        captions = block.get("captions")

        if captions is None:
            captions = [
                block.get(k)
                for k in (
                    "caption",
                    "caption_text",
                    "img_caption",
                    "table_caption"
                )
                if block.get(k)
            ]

        texts = [
            self.extract_content(c)
            for c in captions
        ]

        texts = [t for t in texts if t]

        labelled = [
            t for t in texts
            if self.LABEL_RE.match(t)
        ]

        texts = labelled or texts

        return " ".join(texts) if texts else None

    def find_label(self, caption):
        """'Figure 3: ...' -> 'Figure 3'"""

        if not caption:
            return None

        m = self.LABEL_RE.match(caption)

        if not m:
            return None

        kind = m.group(1).lower()

        kind = "Table" if kind == "table" else "Figure"

        return f"{kind} {m.group(2)}"

    def find_footnotes(self, block):

        notes = [
            self.extract_content(f)
            for f in block.get("footnotes") or []
        ]

        return [n for n in notes if n]

    @staticmethod
    def find_equation_number(latex):

        m = re.search(
            r"\\tag\{\(?(\d+)\)?\}?",
            latex or ""
        )

        return m.group(1) if m else None

    @staticmethod
    def parse_reference(text):

        m = re.match(r"^\[(\d+)\]", text)

        year = re.findall(r"\b(?:19|20)\d{2}\b", text)

        arxiv = re.search(
            r"arXiv:?\s*(\d{4}\.\d{4,5})",
            text
        )

        doi = re.search(
            r"\b10\.\d{4,9}/[^\s<>\"']+",
            text,
            re.IGNORECASE,
        )

        doi_value = doi.group(0).rstrip(".,;:)]}").lower() if doi else None

        return {
            "ref_id":
                int(m.group(1)) if m else None,
            "year":
                int(year[-1]) if year else None,
            "arxiv_id":
                arxiv.group(1) if arxiv else None,
            "doi": doi_value,
        }

    # --------------------------------------------------------
    # SECTION HANDLING
    # --------------------------------------------------------

    TOP_LEVEL_NAMES = re.compile(
        r"^(abstract|references|bibliography|acknowledge?ments?|"
        r"appendix|conclusions?)\b",
        re.IGNORECASE
    )

    def update_section(self, title):

        title = self.clean_text(title)

        if not title:
            return

        # 3.2 / 3.2.1
        if re.match(r"^\d+\.\d+", title):

            self.current_subsection = title

        # 3 / 4 / 5
        elif re.match(r"^\d+(\s|$)", title):

            self.current_section = title
            self.current_subsection = None

        # Unnumbered: Abstract, References, Appendix ...
        elif (
            self.TOP_LEVEL_NAMES.match(title)
            or self.current_section is None
            # previous section is unnumbered too
            # (Front Matter, References) -> new section
            or not re.match(r"^\d", self.current_section)
        ):

            self.current_section = title
            self.current_subsection = None

        else:

            self.current_subsection = title

    # --------------------------------------------------------
    # ELEMENT CREATION
    # --------------------------------------------------------

    def create_element(
        self,
        page_number,
        block_index,
        block_type,
        content,
        bbox=None,
        asset_path=None,
        caption=None,
        extra=None
    ):

        self.element_counter += 1

        element = {

            "element_id":
                f"element_"
                f"{self.element_counter:05d}",

            "document_id":
                self.document_id,

            "page":
                page_number,

            "block_index":
                block_index,

            "type":
                block_type,

            "section":
                self.current_section,

            "subsection":
                self.current_subsection,

            "content":
                content,

            "bbox":
                bbox,

            "asset_path":
                asset_path,

            "caption":
                caption
        }

        if extra:
            element.update(extra)

        return element

    # --------------------------------------------------------
    # NORMALIZE
    # --------------------------------------------------------

    def normalize(self, data):

        elements = []

        for page in data.get(
            "pages",
            []
        ):

            page_idx = page.get(
                "page_idx",
                0
            )

            page_number = page_idx + 1

            for block_index, block in enumerate(
                page.get("blocks", [])
            ):

                block_type = block.get(
                    "type",
                    "unknown"
                )

                # --------------------------------------------
                # IGNORE
                # --------------------------------------------

                if block_type in self.IGNORE_TYPES:
                    continue

                # --------------------------------------------
                # DOCUMENT TITLE
                # --------------------------------------------

                if block_type == "doc_title":

                    self.title = self.extract_content(
                        block.get("content")
                    )

                    continue

                # --------------------------------------------
                # SECTION
                # --------------------------------------------

                if block_type in self.TITLE_TYPES:

                    content = self.extract_content(
                        block.get("content")
                    )

                    if not content:
                        continue

                    self.update_section(
                        content
                    )

                    elements.append(
                        self.create_element(
                            page_number,
                            block_index,
                            "section_title",
                            content,
                            block.get("bbox")
                        )
                    )

                    continue

                # --------------------------------------------
                # TEXT
                # --------------------------------------------

                if block_type in self.TEXT_TYPES:

                    content = self.extract_content(
                        block.get("content")
                    )

                    if not content:
                        continue

                    elements.append(
                        self.create_element(
                            page_number,
                            block_index,
                            "text",
                            content,
                            block.get("bbox")
                        )
                    )

                    continue

                # --------------------------------------------
                # EQUATION
                # --------------------------------------------

                if block_type in self.EQUATION_TYPES:

                    latex = self.clean_raw(
                        block.get("content")
                    )

                    elements.append(
                        self.create_element(
                            page_number,
                            block_index,
                            "equation",
                            latex,
                            block.get("bbox"),
                            self.find_asset(block),
                            None,
                            {
                                "equation_number":
                                    self.find_equation_number(
                                        latex
                                    )
                            }
                        )
                    )

                    continue

                # --------------------------------------------
                # TABLE
                # --------------------------------------------

                if block_type in self.TABLE_TYPES:

                    caption = self.find_caption(block)

                    raw = self.clean_raw(
                        block.get("content")
                    )

                    elements.append(
                        self.create_element(
                            page_number,
                            block_index,
                            "table",
                            raw,
                            block.get("bbox"),
                            self.find_asset(block),
                            caption,
                            {
                                "label":
                                    self.find_label(caption),
                                "table_format":
                                    "html"
                                    if raw.lstrip().startswith(
                                        "<table"
                                    )
                                    else "markdown",
                                "footnotes":
                                    self.find_footnotes(block)
                            }
                        )
                    )

                    continue

                # --------------------------------------------
                # IMAGE / CHART
                # --------------------------------------------

                if block_type in self.VISUAL_TYPES:

                    caption = self.find_caption(block)

                    elements.append(
                        self.create_element(
                            page_number,
                            block_index,
                            block_type,
                            self.extract_content(
                                block.get("content")
                            ),
                            block.get("bbox"),
                            self.find_asset(block),
                            caption,
                            {
                                "label":
                                    self.find_label(caption),
                                "footnotes":
                                    self.find_footnotes(block)
                            }
                        )
                    )

                    continue

                # --------------------------------------------
                # REFERENCES
                # --------------------------------------------

                if block_type in self.REFERENCE_TYPES:

                    content = self.extract_content(
                        block.get("content")
                    )

                    if content:

                        elements.append(
                            self.create_element(
                                page_number,
                                block_index,
                                "reference",
                                content,
                                block.get("bbox"),
                                None,
                                None,
                                self.parse_reference(content)
                            )
                        )

                    continue

                # --------------------------------------------
                # FOOTNOTE
                # --------------------------------------------

                if block_type in self.FOOTNOTE_TYPES:

                    content = self.extract_content(
                        block.get("content")
                    )

                    if content:

                        elements.append(
                            self.create_element(
                                page_number,
                                block_index,
                                "footnote",
                                content,
                                block.get("bbox")
                            )
                        )

        return elements
