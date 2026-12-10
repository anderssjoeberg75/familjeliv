import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "guard", Path(__file__).resolve().parent.parent / "scripts" / "check_tests_accompany_changes.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def test_production_change_without_test_fails():
    assert guard.check(["app/routers/events.py"]) is False


def test_production_change_with_test_passes():
    assert guard.check(["app/routers/events.py", "tests/test_events.py"]) is True


def test_frontend_logic_counts_as_production():
    assert guard.check(["static/lib/dates.js"]) is False
    assert guard.check(["static/lib/dates.js", "static/lib/dates.test.js"]) is True


def test_docs_and_styles_need_no_test():
    assert guard.check(["README.md", "static/css/theme.css"]) is True
