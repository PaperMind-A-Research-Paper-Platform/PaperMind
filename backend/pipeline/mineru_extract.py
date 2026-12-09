"""Extract a PDF into MinerU structured content and image assets."""
import argparse
from pathlib import Path

from mineru.parser import parse
from mineru.parser.writer import FileBasedDataWriter


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()

    if not args.input.is_file():
        raise FileNotFoundError(f"PDF not found: {args.input}")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    result = parse(str(args.input), tier="standard")
    result.save(FileBasedDataWriter(str(args.output_dir)))

    structured_file = args.output_dir / "structured_content.json"
    if not structured_file.is_file():
        raise FileNotFoundError(
            "MinerU did not write structured_content.json to the output directory."
        )


if __name__ == "__main__":
    main()
