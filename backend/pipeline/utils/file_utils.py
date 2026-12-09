import json
from pathlib import Path


def load_json(path: Path):

    with open(
        path,
        "r",
        encoding="utf-8"
    ) as f:

        return json.load(f)


def save_json(path: Path, data):

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        path,
        "w",
        encoding="utf-8"
    ) as f:

        json.dump(
            data,
            f,
            indent=2,
            ensure_ascii=False
        )


def save_chunks_markdown(
    path: Path,
    chunks
):

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with open(
        path,
        "w",
        encoding="utf-8"
    ) as f:

        for chunk in chunks:

            metadata = chunk.get(
                "metadata",
                {}
            )

            f.write(
                "\n\n"
                + "=" * 80
                + "\n"
            )

            f.write(
                f"CHUNK: "
                f"{chunk.get('chunk_id')}\n"
            )

            f.write(
                f"TYPE: "
                f"{chunk.get('type')}\n"
            )

            f.write(
                f"PAGE: "
                f"{metadata.get('page_start')}-"
                f"{metadata.get('page_end')}\n"
            )

            if metadata.get("label"):
                f.write(
                    f"LABEL: {metadata['label']}\n"
                )

            f.write(
                f"SECTION: "
                f"{metadata.get('section')}\n"
            )

            f.write(
                f"SUBSECTION: "
                f"{metadata.get('subsection')}\n"
            )

            f.write(
                f"SOURCE ELEMENTS: "
                f"{metadata.get('source_element_ids')}\n"
            )

            f.write(
                "=" * 80
                + "\n\n"
            )

            f.write(
                chunk.get(
                    "content",
                    ""
                )
            )

            # ----------------------------------------------
            # Asset
            # ----------------------------------------------

            if metadata.get(
                "asset_path"
            ):

                f.write(
                    "\n\nASSET: "
                    + str(
                        metadata[
                            "asset_path"
                        ]
                    )
                )

            # ----------------------------------------------
            # Caption
            # ----------------------------------------------

            if metadata.get(
                "caption"
            ):

                f.write(
                    "\nCAPTION: "
                    + str(
                        metadata[
                            "caption"
                        ]
                    )
                )

            f.write("\n")