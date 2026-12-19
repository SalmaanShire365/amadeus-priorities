"""_demo_setup(argv): the --demo larkspur path in engine.py."""
import os
import pathlib
import shutil
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from engine import _demo_setup  # noqa: E402


_EXPECTED = {
    "AMADEUS_WATCHED": str(HERE / "runs" / "demo-larkspur" / "watched"),
    "AMADEUS_STATE": str(HERE / "runs" / "demo-larkspur" / "state.json"),
    "SPIKE_TODAY": "2026-12-14",
    "SPIKE_BUSINESS": "Larkspur Home Care, a home care agency",
}

_SAMPLES = HERE / "samples" / "larkspur-home-care" / "watched"


def _relative_files(root):
    """Return sorted set of relative file paths (files only) under root."""
    return sorted(str(p.relative_to(root)) for p in sorted(root.rglob("*")) if p.is_file())


class TestSetupReturnsEnvAndCopies:
    def test_setup_returns_env_and_copies(self, monkeypatch):
        monkeypatch.delenv("AMADEUS_WATCHED", raising=False)
        monkeypatch.delenv("AMADEUS_STATE", raising=False)
        monkeypatch.delenv("SPIKE_TODAY", raising=False)
        monkeypatch.delenv("SPIKE_BUSINESS", raising=False)

        argv = ["engine.py", "--demo", "larkspur"]
        env = _demo_setup(argv)

        assert env == _EXPECTED
        assert "--fresh" in argv
        for k, v in _EXPECTED.items():
            assert os.environ.get(k) == v

        demo_watched = pathlib.Path(env["AMADEUS_WATCHED"])
        sample_watched = _SAMPLES
        demo_files = _relative_files(demo_watched)
        sample_files = _relative_files(sample_watched)
        assert demo_files == sample_files
        assert len(demo_files) > 0


class TestSecondCallIsClean:
    def test_second_call_is_clean(self, monkeypatch):
        monkeypatch.delenv("AMADEUS_WATCHED", raising=False)
        monkeypatch.delenv("AMADEUS_STATE", raising=False)
        monkeypatch.delenv("SPIKE_TODAY", raising=False)
        monkeypatch.delenv("SPIKE_BUSINESS", raising=False)

        argv = ["engine.py", "--demo", "larkspur"]
        _demo_setup(argv)

        demo_watched = pathlib.Path(_EXPECTED["AMADEUS_WATCHED"])
        demo_state = pathlib.Path(_EXPECTED["AMADEUS_STATE"])

        (demo_watched / "stray.txt").write_text("junk")
        demo_state.write_text("{}")
        assert (demo_watched / "stray.txt").exists()
        assert demo_state.exists()

        _demo_setup(argv)

        assert not (demo_watched / "stray.txt").exists()
        assert not demo_state.exists()
        demo_files = _relative_files(demo_watched)
        sample_files = _relative_files(_SAMPLES)
        assert demo_files == sample_files


class TestUnknownDemoExits2:
    def test_unknown_demo_exits_2(self):
        with pytest.raises(SystemExit) as exc_info:
            _demo_setup(["engine.py", "--demo", "nope"])
        assert exc_info.value.code == 2

    def test_missing_name_exits_2(self):
        with pytest.raises(SystemExit) as exc_info:
            _demo_setup(["engine.py", "--demo"])
        assert exc_info.value.code == 2


class TestRepoWatchedUntouched:
    def test_repo_watched_untouched(self, monkeypatch):
        monkeypatch.delenv("AMADEUS_WATCHED", raising=False)
        monkeypatch.delenv("AMADEUS_STATE", raising=False)
        monkeypatch.delenv("SPIKE_TODAY", raising=False)
        monkeypatch.delenv("SPIKE_BUSINESS", raising=False)

        repo_watched = HERE / "watched"
        if repo_watched.exists():
            before = sorted(
                (str(p.relative_to(repo_watched)), p.stat().st_size, p.stat().st_mtime_ns)
                for p in repo_watched.rglob("*") if p.is_file()
            )
        else:
            before = []

        _demo_setup(["engine.py", "--demo", "larkspur"])

        if repo_watched.exists():
            after = sorted(
                (str(p.relative_to(repo_watched)), p.stat().st_size, p.stat().st_mtime_ns)
                for p in repo_watched.rglob("*") if p.is_file()
            )
        else:
            after = []

        assert before == after


class TestNoDemoFlagReturnsNone:
    def test_no_demo_flag_returns_none(self, monkeypatch):
        monkeypatch.delenv("AMADEUS_WATCHED", raising=False)
        monkeypatch.delenv("AMADEUS_STATE", raising=False)
        monkeypatch.delenv("SPIKE_TODAY", raising=False)
        monkeypatch.delenv("SPIKE_BUSINESS", raising=False)

        argv = ["engine.py"]
        result = _demo_setup(argv)
        assert result is None
        assert argv == ["engine.py"]
