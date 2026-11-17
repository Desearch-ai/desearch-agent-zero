"""Build the installable plugin, excluding tests, index draft and local files."""
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
FILES = ["plugin.yaml", "README.md", "LICENSE"]
FILES += [str(p.relative_to(ROOT)) for folder in ("helpers", "tools", "prompts")
          for p in (ROOT / folder).rglob("*") if p.is_file() and "__pycache__" not in p.parts]
output = ROOT / "build" / "desearch.zip"
output.parent.mkdir(exist_ok=True)
with ZipFile(output, "w", ZIP_DEFLATED) as archive:
    for name in sorted(FILES):
        archive.write(ROOT / name, f"desearch/{name}")
print(f"Built {output.name}: {len(FILES)} files")
