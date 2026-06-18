"""Command-line browser probe tool."""

import argparse

from core.browser_session import BrowserSession


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--top", type=int, default=180)
    args = parser.parse_args()

    session = BrowserSession(args.port)
    state = session.state()
    print(f"[OK] port={state['port']}")
    print(f"[OK] url={state['url']}")
    print(f"[OK] title={state['title']}")

    items = session.scan_top_elements(max_top=args.top)
    print(f"[OK] candidate_count={len(items)}")
    for index, item in enumerate(items[:50], start=1):
        label = item.get("aria") or item.get("text") or item.get("testid") or item.get("testtag") or ""
        print(f"[{index}] {item.get('tag')} | {label} | {item.get('href') or ''}")


if __name__ == "__main__":
    main()
