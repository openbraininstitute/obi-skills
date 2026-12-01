"""Build the public plugin ZIP from the checked-out commit."""

import json
import stat
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "dist" / "open-brain-institute.zip"
# Include the shared guides and their references, even on a private checkout.
PUBLIC_FILES = (
    "plugin.json",
    "mcp.json",
    "LICENSE",
    "assets/logo.png",
    ":(glob)skills/*/SKILL.md",
    ":(glob)skills/*/references/*.md",
)


def main():
    OUTPUT.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUTPUT.parent) as temp:
        archive = Path(temp) / OUTPUT.name
        subprocess.run(
            ["git", "archive", "--format=zip", "-o", str(archive), "HEAD", "--", *PUBLIC_FILES],
            cwd=ROOT,
            check=True,
        )
        with ZipFile(archive) as package:
            for entry in package.infolist():
                if any(part.startswith(".") for part in Path(entry.filename).parts):
                    raise ValueError(f"Unexpected hidden file in public package: {entry.filename}")
                if stat.S_ISLNK(entry.external_attr >> 16):
                    raise ValueError(f"Unexpected symbolic link in public package: {entry.filename}")
            manifest = json.loads(package.read("plugin.json"))
            openai = manifest["extensions"]["com.openai"]
            if manifest.get("apps") is not None or openai.get("apps") is not None:
                raise ValueError("Public packages must use mcp.json for connections")
            for path in (
                openai["onboardingSkill"],
                openai["interface"]["logo"],
                openai["interface"]["composerIcon"],
            ):
                package.getinfo(Path(path).as_posix())
            if package.testzip() is not None:
                raise ValueError("ZIP integrity check failed")
        archive.replace(OUTPUT)
    print(OUTPUT)


if __name__ == "__main__":
    main()
