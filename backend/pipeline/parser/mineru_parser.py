import json
from pathlib import Path


class MinerUParser:
    """
    Reads MinerU structured_content.json
    and exposes its pages and blocks.
    """

    def __init__(self, json_path: Path):

        self.json_path = json_path
        self.data = None

    def load(self):

        if not self.json_path.exists():

            raise FileNotFoundError(
                f"MinerU JSON not found: "
                f"{self.json_path}"
            )

        with open(
            self.json_path,
            "r",
            encoding="utf-8"
        ) as f:

            self.data = json.load(f)

        return self.data

    def get_pages(self):

        if self.data is None:
            self.load()

        return self.data.get(
            "pages",
            []
        )

    def get_blocks(self):

        blocks = []

        for page in self.get_pages():

            page_idx = page.get(
                "page_idx",
                0
            )

            for block_index, block in enumerate(
                page.get("blocks", [])
            ):

                blocks.append({
                    "page_idx": page_idx,
                    "block_index": block_index,
                    "block": block
                })

        return blocks

    def get_block_types(self):

        types = []

        for item in self.get_blocks():

            block_type = item[
                "block"
            ].get(
                "type",
                "unknown"
            )

            types.append(block_type)

        return types