"""
signals/test_fetch.py — Smoke test for joe-intel signal sources.

Run before deploying to verify all feeds are reachable:
    python signals/test_fetch.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from signals.adapters.rss import fetch_feed
from signals.sources import get_primary_feeds, get_secondary_feeds


async def main() -> None:
    primary   = get_primary_feeds()
    secondary = get_secondary_feeds()

    if not primary:
        print("ERROR: No primary feeds configured. Fill in config/brand_config.json first.")
        sys.exit(1)

    all_rss = [("PRIMARY",   name, url) for name, url in primary] + \
              [("SECONDARY", name, url) for name, url in secondary]

    print(f"Testing {len(all_rss)} RSS feed(s) (no Reddit for joe-intel)...\n")

    any_primary_failed = False

    for priority, name, url in all_rss:
        articles = await fetch_feed(url, name, timeout=15.0)
        if articles:
            print(f"  [{priority}] {name}: OK — {len(articles)} articles")
            print(f"    Latest: {articles[0]['title'][:80]}")
        else:
            print(f"  [{priority}] {name}: FAILED — no articles returned")
            if priority == "PRIMARY":
                any_primary_failed = True

    print()
    if any_primary_failed:
        print("FAIL: One or more PRIMARY RSS feeds returned no articles.")
        sys.exit(1)
    else:
        print("PASS: All primary feeds reachable.")


if __name__ == "__main__":
    asyncio.run(main())
