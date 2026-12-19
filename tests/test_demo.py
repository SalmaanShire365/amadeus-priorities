"""_demo_setup(argv): the --demo larkspur path in engine.py."""
import os
import pathlib
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))

from engine import _demo_setup  # noqa: E402

_SAMPLED = HERE / "samples" / "larkspur-home-care" / "watched"


def _expected(root):
    root = pathlib.Path(root)
    demo = root / "demo-larkspur"
    return {
        "AMADEUS_WATCHED": str(demo / "watched"),
        "AMADEUS_STATE": str(demo / "state.json"),
        "SPIKE_TODAY": "2026-12-14",
        "SPIKE_BUSINESS": "Larkspur Home Care, a home care agency",
    }


_KEYS = ("AMADEUS_WATCHED", "AMADEUS_STATE", "SPIKE_TODAY", "SPIKE_BUSINESS")


@pytest.fixture(autouse=True)
def _clear_keys(monkeypatch):
    """Unset the four keys; monkeypatch restores the originals after each test."""
    for k in _KEYS:
        monkeypatch.delenv(k, raising=False)


def _relative_files(root):
    """Return sorted set of relative file paths (files only) under root."""
    return sorted(str(p.relative_to(root)) for p in sorted(root.rglob("*")) if p.is_file())


class TestSetupReturnsEnvAndCopies:
    def test_setup_returns_env_and_copies(self, tmp_path, monkeypatch):
        argv = ["engine.py", "--demo", "larkspur"]
        env = _demo_setup(argv, root=tmp_path)

        assert env == _expected(tmp_path)
        assert "--fresh" in argv
        for k, v in _expected(tmp_path).items():
            assert os.environ.get(k) == v

        demo_watched = pathlib.Path(env["AMADEUS_WATCHED"])
        demo_files = _relative_files(demo_watched)
        sample_files = _relative_files(_SAMPLED)
        assert demo_files == sample_files
        assert len(demo_files) > 0


class TestSecondCallIsClean:
    def test_second_call_is_clean(self, tmp_path):
        argv = ["engine.py", "--demo", "larkspur"]
        _demo_setup(argv, root=tmp_path)

        demo_watched = pathlib.Path(_expected(tmp_path)["AMADEUS_WATCHED"])
        demo_state = pathlib.Path(_expected(tmp_path)["AMADEUS_STATE"])

        (demo_watched / "stray.txt").write_text("junk")
        demo_state.write_text("{}")
        assert (demo_watched / "stray.txt").exists()
        assert demo_state.exists()

        _demo_setup(argv, root=tmp_path)

        assert not (demo_watched / "stray.txt").exists()
        assert not demo_state.exists()
        demo_files = _relative_files(demo_watched)
        sample_files = _relative_files(_SAMPLED)
        assert demo_files == sample_files


class TestUnknownDemoExits2:
    def test_unknown_demo_exits_2(self, tmp_path):
        with pytest.raises(SystemExit) as exc_info:
            _demo_setup(["engine.py", "--demo", "nope"], root=tmp_path)
        assert exc_info.value.code == 2

    def test_missing_name_exits_2(self, tmp_path):
        with pytest.raises(SystemExit) as exc_info:
            _demo_setup(["engine.py", "--demo"], root=tmp_path)
        assert exc_info.value.code == 2


class TestRepoWatchedUntouched:
    def test_repo_watched_untouched(self, tmp_path):
        repo_watched = HERE / "watched"
        if repo_watched.exists():
            before = sorted(
                (str(p.relative_to(repo_watched)), p.stat().st_size, p.stat().st_mtime_ns)
                for p in repo_watched.rglob("*") if p.is_file()
            )
        else:
            before = []

        _demo_setup(["engine.py", "--demo", "larkspur"], root=tmp_path)

        if repo_watched.exists():
            after = sorted(
                (str(p.relative_to(repo_watched)), p.stat().st_size, p.stat().st_mtime_ns)
                for p in repo_watched.rglob("*") if p.is_file()
            )
        else:
            after = []

        assert before == after


class TestNoDemoFlagReturnsNone:
    def test_no_demo_flag_returns_none(self, tmp_path):
        argv = ["engine.py"]
        result = _demo_setup(argv, root=tmp_path)
        assert result is None
        assert argv == ["engine.py"]
        for k in _KEYS:
            assert k not in os.environ
        assert list(tmp_path.iterdir()) == []


class TestIgnoresExistingEnv:
    def test_ignores_existing_env(self, tmp_path, monkeypatch, capsys):
        monkeypatch.setenv("AMADEUS_STATE", "/elsewhere/state.json")

        argv = ["engine.py", "--demo", "larkspur"]
        result = _demo_setup(argv, root=tmp_path)

        assert result == _expected(tmp_path)
        assert os.environ["AMADEUS_STATE"] == str(tmp_path / "demo-larkspur" / "state.json")
        captured = capsys.readouterr()
        assert "AMADEUS_STATE" in captured.err


class TestFreshNotDuplicated:
    def test_fresh_not_duplicated(self, tmp_path):
        argv = ["engine.py", "--demo", "larkspur", "--fresh"]
        _demo_setup(argv, root=tmp_path)

        assert argv.count("--fresh") == 1
