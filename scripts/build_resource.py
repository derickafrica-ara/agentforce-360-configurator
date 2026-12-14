"""Generate the BlueprintStudio static resource from catalog/*.

    python scripts/build_resource.py          # write it
    python scripts/build_resource.py --check  # fail if it is out of date (CI)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from configurator import catalog  # noqa: E402

OUT = catalog.ROOT / "force-app/main/default/staticresources/BlueprintStudio.json"

text = catalog.resource_json()
if "--check" in sys.argv:
    if not OUT.exists() or OUT.read_text() != text:
        sys.exit("BlueprintStudio.json is out of date: run make resource")
    print("BlueprintStudio.json matches catalog/*")
else:
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(catalog.ROOT)} ({len(text):,} bytes)")
