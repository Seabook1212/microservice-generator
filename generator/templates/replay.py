"""Open-loop replay of a generated or supplied JSONL business request sequence."""

import argparse
import asyncio
import json
import time
import uuid
from collections import Counter
from pathlib import Path

import httpx


async def main(args):
    source = args.file or Path(__file__).with_name("requests.jsonl")
    cases = [
        json.loads(line) for line in source.read_text().splitlines() if line.strip()
    ]
    if not cases or min(args.rate, args.count, args.concurrency) <= 0:
        raise SystemExit("Supply a nonempty workload and positive limits")
    async with httpx.AsyncClient(
        base_url=args.url, trust_env=False, timeout=60
    ) as client:
        pending = set()
        start = time.monotonic()
        counts = Counter()
        run = args.run_id or uuid.uuid4().hex[:8]

        async def send(c, i):
            body = c["body"]
            if not args.file and body and c["path"] == "/api/orders":
                body = dict(body)
                for field in ("id", "orderId"):
                    if field in body:
                        body[field] = f"{run}-{i}"
            try:
                response = await client.request(c["method"], c["path"], json=body)
                counts[str(response.status_code)] += 1
            except httpx.HTTPError:
                counts["failed"] += 1

        for i in range(args.count):
            await asyncio.sleep(max(0, start + i / args.rate - time.monotonic()))
            if len(pending) >= args.concurrency:
                counts["dropped"] += 1
            else:
                task = asyncio.create_task(send(cases[i % len(cases)], i))
                pending.add(task)
                task.add_done_callback(pending.discard)
        await asyncio.gather(*pending)
        print(
            json.dumps(
                {
                    "run_id": run,
                    "scheduled": args.count,
                    "seconds": time.monotonic() - start,
                    "results": counts,
                }
            )
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    parser.add_argument(
        "--file", type=Path, help="Replay an existing JSONL file verbatim"
    )
    parser.add_argument(
        "--run-id", help="Prefix for generated order IDs, random by default"
    )
    parser.add_argument("--rate", type=float, default=10)
    parser.add_argument("--count", type=int, default=100)
    parser.add_argument("--concurrency", type=int, default=50)
    asyncio.run(main(parser.parse_args()))
