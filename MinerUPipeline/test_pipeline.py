import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import pipeline


class PipelineTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.pdf = root / "example file.pdf"
        self.pdf.write_bytes(b"%PDF-1.7")
        self.out = root / "out"

    def test_invalid_header(self):
        self.pdf.write_bytes(b"invalid")
        with self.assertRaises(ValueError):
            pipeline.validate_input(self.pdf, self.out)

    def test_no_overwrite(self):
        self.out.mkdir()
        with self.assertRaises(FileExistsError):
            pipeline.validate_input(self.pdf, self.out)

    def test_check_skips_extraction(self):
        with patch.object(sys, "argv", ["pipeline", "--check"]), patch.object(
            pipeline, "check_cache"
        ) as check, patch.object(pipeline, "extract") as extract:
            pipeline.main()
            check.assert_called_once()
            extract.assert_not_called()

    def simulate(self, content):
        def save(writer):
            (self.out / "structured_content.json").write_text(content)
            (self.out / "middle_json.json").write_text("{}")
            (self.out / "markdown.md").write_text("example")

        parser = MagicMock()
        parser.parse.return_value.save.side_effect = save
        modules = {"mineru.parser": parser, "mineru.parser.writer": MagicMock()}
        with patch.dict(sys.modules, modules):
            pipeline.extract(self.pdf, self.out, "1")
        parser.parse.assert_called_once_with(self.pdf, tier="standard", page_range="1")

    def test_export(self):
        self.simulate('{"pages":[{}]}')

    def test_empty_export(self):
        with self.assertRaises(ValueError):
            self.simulate('{"pages":[]}')
