import re
from html.parser import HTMLParser


class _TableParser(HTMLParser):

    def __init__(self):

        super().__init__()

        self.rows = []
        self.row = None
        self.cell = None

    def handle_starttag(self, tag, attrs):

        if tag == "tr":
            self.row = []

        elif tag in ("td", "th"):
            self.cell = []

        # keep exponents/subscripts readable: 10^20, d_model
        elif tag == "sup" and self.cell is not None:
            self.cell.append("^")

        elif tag == "sub" and self.cell is not None:
            self.cell.append("_")

    def handle_endtag(self, tag):

        if tag in ("td", "th") and self.cell is not None:

            if self.row is None:
                self.row = []

            self.row.append(
                re.sub(r"\s+", " ", "".join(self.cell)).strip()
            )

            self.cell = None

        elif tag == "tr" and self.row is not None:

            self.rows.append(self.row)

            self.row = None

    def handle_data(self, data):

        if self.cell is not None:
            self.cell.append(data)


def _clean_cell(cell):

    cell = re.sub(r"<sup>", "^", cell)
    cell = re.sub(r"<sub>", "_", cell)
    cell = re.sub(r"</?(sup|sub|b|i|em|strong)>", "", cell)

    return re.sub(r"\s+", " ", cell).strip()


def table_to_text(content, table_format):
    """
    Plain-text grid for embedding: one row per line,
    cells separated by ' | '. No HTML tags / markdown rules.
    """

    if not content:
        return ""

    if table_format == "html" or content.lstrip().startswith("<table"):

        parser = _TableParser()

        parser.feed(content)

        rows = parser.rows

    else:

        rows = []

        for line in content.splitlines():

            line = line.strip()

            if not line.startswith("|"):
                continue

            cells = [c.strip() for c in line.strip("|").split("|")]

            # markdown separator row: | --- | --- |
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells if c):
                continue

            rows.append(cells)

    lines = []

    for row in rows:

        cells = [_clean_cell(c) for c in row]

        if any(cells):
            lines.append(" | ".join(cells))

    return "\n".join(lines)
