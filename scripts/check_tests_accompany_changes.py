"""TDD-vakt för CI: en ändring av produktionskod (app/, static/lib/) måste också ändra ett test.

Användning: python scripts/check_tests_accompany_changes.py <bas-ref>
"""
import subprocess
import sys


def is_production(path: str) -> bool:
    if path.startswith("app/") and path.endswith(".py"):
        return True
    return path.startswith("static/lib/") and path.endswith(".js") and not path.endswith(".test.js")


def is_test(path: str) -> bool:
    return path.startswith("tests/") or path.endswith(".test.js")


def check(paths: list[str]) -> bool:
    return not any(is_production(p) for p in paths) or any(is_test(p) for p in paths)


def main() -> int:
    base = sys.argv[1] if len(sys.argv) > 1 else "origin/main"
    out = subprocess.run(["git", "diff", "--name-only", f"{base}...HEAD"], capture_output=True, text=True, check=True)
    paths = [p for p in out.stdout.splitlines() if p]
    if check(paths):
        print("TDD-vakt: OK")
        return 0
    print("TDD-vakt: produktionskod ändrades utan att något test ändrades.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
