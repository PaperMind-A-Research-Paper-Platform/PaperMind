"""Standalone PDF extraction using the existing local MinerU environment."""
import argparse
import json
import os
from pathlib import Path
import sys
from time import perf_counter


def check_cache():
    # Set process-local options before importing MinerU (it caches configuration).
    os.environ.update(
        MINERU_MODEL_SOURCE="local",
        MINERU_MODEL_SMALL_BACKEND="onnx",
        MINERU_MODEL_ONNX_DEVICE="cpu",
        MINERU_MODEL_VLM_ENGINE="llama-cpp",
        MINERU_LLAMA_CPP_BACKEND="cpu",
        MINERU_PROCESSING_WINDOW_SIZE="1",
        MINERU_PDF_RENDER_THREADS="1",
        HF_HUB_OFFLINE="1",
    )
    from mineru.config import get_config
    from mineru.model.download import verify_model_repo
    from mineru.model.registry import (
        MINERU_4_MODELS_ONNX, MINERU_2_5_PRO_2605_1_2B_GGUF,
    )

    model = get_config().model
    if (model.source, model.small_backend, model.onnx_device, model.vlm.engine) != (
        "local", "onnx", "cpu", "llama-cpp"
    ):
        raise RuntimeError("MinerU did not accept the local CPU settings.")
    for repo in (MINERU_4_MODELS_ONNX, MINERU_2_5_PRO_2605_1_2B_GGUF):
        status = verify_model_repo(repo)
        if not status.ready:
            raise RuntimeError(f"Missing or invalid files in {status.root}: {status.missing_paths}")
        print(f"Cache ready: {status.root}")


def validate_input(pdf, destination):
    if pdf.suffix.lower() != ".pdf" or not pdf.is_file():
        raise ValueError(f"Expected a local PDF file: {pdf}")
    with pdf.open("rb") as stream:
        if b"%PDF-" not in stream.read(1024):
            raise ValueError("Missing PDF header.")
    if destination.exists():
        raise FileExistsError(f"Choose a new output directory: {destination}")


def extract(pdf, destination, pages):
    from mineru.parser import parse
    from mineru.parser.writer import FileBasedDataWriter

    start = perf_counter()
    result = parse(pdf, tier="standard", page_range=pages)
    destination.mkdir(parents=True, exist_ok=False)
    result.save(FileBasedDataWriter(str(destination)))
    for name in ("markdown.md", "middle_json.json", "structured_content.json"):
        if not (destination / name).is_file():
            raise RuntimeError(f"Missing output: {name}")
    with (destination / "structured_content.json").open(encoding="utf-8") as stream:
        content = json.load(stream)
    documents = content.get("pages") if isinstance(content, dict) else None
    if not isinstance(documents, list) or not documents:
        raise ValueError("Expected a nonempty pages list in structured_content.json")
    print(f"Saved {len(documents)} page(s) in {perf_counter()-start:.1f}s to {destination}")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Inspect local cache without inference")
    mode.add_argument("--input", type=Path, help="One local PDF")
    cli.add_argument("--output-dir", type=Path, help="New directory for this extraction")
    cli.add_argument("--pages", help="One-based selection, e.g. 1 or 1-3,5 (default all)")
    args = cli.parse_args()
    if args.check and (args.output_dir or args.pages is not None):
        cli.error("--check takes no extraction options")
    if args.input and not args.output_dir:
        cli.error("--input requires --output-dir")
    try:
        if args.input:
            validate_input(args.input, args.output_dir)
        check_cache()
        if args.input:
            extract(args.input.resolve(), args.output_dir.resolve(), args.pages or "all")
    except (OSError, ImportError, RuntimeError, ValueError) as exc:
        cli.exit(1, f"MinerUPipeline: {exc}\n")


if __name__ == "__main__":
    main()
