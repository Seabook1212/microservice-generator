import argparse
import json
from pathlib import Path

from .planner import plan
from .render import archive, render
from .spec import MAX_BYTES, Invalid, load


def main():
    parser = argparse.ArgumentParser(
        description="Generate a standalone microservice benchmark"
    )
    parser.add_argument("action", choices=["plan", "validate", "generate", "serve"])
    parser.add_argument("file", type=Path, nargs="?")
    parser.add_argument("-o", "--output", type=Path)
    parser.add_argument("--port", type=int, default=9000)
    args = parser.parse_args()
    if args.action == "serve":
        import uvicorn

        return uvicorn.run("generator.api:app", host="127.0.0.1", port=args.port)
    if not args.file:
        parser.error("Supply a YAML or JSON file")
    try:
        with args.file.open("rb") as f:
            model = plan(load(f.read(MAX_BYTES + 1)))
        if args.action == "generate":
            files = render(model)
            dest = args.output or Path("generated") / model.s.name
            if dest.suffix == ".zip":
                dest.parent.mkdir(parents=True, exist_ok=True)
                with dest.open("xb") as f:
                    f.write(archive(files))
            else:
                dest.mkdir(parents=True)
                for filename, body in files.items():
                    path = dest / filename
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(body, encoding="utf-8")
            print(f"Generated {len(files)} files in {dest}")
        else:
            print(
                json.dumps(
                    model.report if args.action == "plan" else model.report["stats"],
                    indent=2,
                )
            )
    except (Invalid, OSError) as exc:
        parser.exit(2, f"{exc}\n")
