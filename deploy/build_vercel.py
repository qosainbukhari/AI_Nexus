"""Assemble the single Vercel project (React frontend + FastAPI function).

Usage:  python deploy/build_vercel.py
Output: .vercel-build/   then:  npx vercel deploy --prod --cwd .vercel-build
"""

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / ".vercel-build"


def main() -> None:
    # Keep the .vercel/ link folder so redeploys reuse the same project.
    if OUT.exists():
        for child in OUT.iterdir():
            if child.name != ".vercel":
                shutil.rmtree(child) if child.is_dir() else child.unlink()
    OUT.mkdir(exist_ok=True)

    # Frontend: same-origin API (/api/v1), so no VITE_API_BASE_URL.
    subprocess.run("npm run build", cwd=ROOT / "frontend", shell=True, check=True)
    shutil.copytree(ROOT / "frontend" / "dist", OUT / "public")

    # Backend
    shutil.copytree(ROOT / "deploy" / "vercel" / "api", OUT / "api")
    shutil.copytree(
        ROOT / "src",
        OUT / "src",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    for name in ("requirements.txt", "vercel.json", ".vercelignore"):
        shutil.copy2(ROOT / "deploy" / "vercel" / name, OUT / name)
    (OUT / ".python-version").write_text("3.12\n")

    print(f"Built {OUT}")


if __name__ == "__main__":
    main()
