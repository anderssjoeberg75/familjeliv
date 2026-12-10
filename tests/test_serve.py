"""The app runs on its own port (8765), not uvicorn's default 8000 which is often taken."""
import runpy

import pytest

from app.main import DEFAULT_PORT, server_options


def test_default_port_is_not_8000():
    assert DEFAULT_PORT == 8765
    assert server_options({})["port"] == 8765
    assert server_options({})["host"] == "127.0.0.1"


def test_port_and_host_from_environment():
    opts = server_options({"FAMILJELIV_PORT": "9123", "FAMILJELIV_HOST": "0.0.0.0"})
    assert opts["port"] == 9123 and opts["host"] == "0.0.0.0"


@pytest.mark.parametrize("bad", ["abc", "0", "70000"])
def test_invalid_port_is_an_error(bad):
    with pytest.raises(SystemExit):
        server_options({"FAMILJELIV_PORT": bad})


def test_python_m_app_starts_uvicorn_on_the_port(monkeypatch):
    import uvicorn
    calls = []
    monkeypatch.setattr(uvicorn, "run", lambda *a, **k: calls.append((a, k)))
    monkeypatch.setenv("FAMILJELIV_PORT", "9200")
    runpy.run_module("app", run_name="__main__")
    (args, kwargs), = calls
    assert args == ("app.main:create_app",)
    assert kwargs["factory"] is True and kwargs["port"] == 9200 and kwargs["host"] == "127.0.0.1"
