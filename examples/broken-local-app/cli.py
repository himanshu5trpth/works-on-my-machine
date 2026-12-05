"""Minimal runnable CLI for README testing in womm demo."""

import argparse


def main() -> int:
    parser = argparse.ArgumentParser(description="Broken Local App CLI")
    parser.add_argument("--greet", default="world", help="Name to greet")
    args = parser.parse_args()
    print(f"Hello, {args.greet}!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
