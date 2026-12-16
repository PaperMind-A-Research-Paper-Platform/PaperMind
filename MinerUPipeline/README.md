# MinerUPipeline

Extract one local PDF at a time with MinerU 4.4.6. This folder can be moved
independently. It uses the existing MinerU environment and cache without
PaperMind, database services, or a web server. No weights are bundled.

From PowerShell in this folder, inspect the cache without inference.

```powershell
.\run.cmd --check
```

The launcher uses C:\Projects\PaperMind-Environments\mineru\Scripts\python.exe.
To select another installed interpreter, set $env:MINERU_PYTHON to its full path.
The check uses MinerU's local manifests and file sizes. It does not rehash weights.

## Extraction after Phase 5D approval

Check available memory first. Start with a single page on this 8 GB machine.

```powershell
.\run.cmd --input "C:\Papers\example.pdf" --pages 1 --output-dir ".\output\example-page1"
```

Replace the example path with a real PDF. Omit --pages for all pages, or use
--pages "1-3,5". Paths are relative to the calling directory. Choose a new
output folder for each run. Failed writes can leave partial output.

The standard tier uses ONNX and llama.cpp on CPU with one-page processing
windows. Full-document results can still consume additional RAM. Settings
apply to the launched process only. Missing cache entries stop the run.

Successful runs produce structured_content.json, middle_json.json, markdown.md
and any extracted assets. Keep the assets beside the exports. The launcher
reports page count and elapsed extraction time. Exit code zero indicates success.

## Offline tests

Run the following from this folder. Tests substitute a simulated parser.

```powershell
& 'C:\Projects\PaperMind-Environments\mineru\Scripts\python.exe' -B -m unittest -v test_pipeline
```
