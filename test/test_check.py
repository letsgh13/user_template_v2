"""Proste testy dla scripts/check.py (uruchom: pytest)."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "check.py"

spec = importlib.util.spec_from_file_location("scripts.check", SCRIPT)
check = importlib.util.module_from_spec(spec)
sys.modules["scripts.check"] = check
spec.loader.exec_module(check)


def test_build_steps_check_mode():
    steps = {s.name: s.cmd for s in check.build_steps(fix=False)}
    assert "--check" in steps["ruff format"]
    assert "--fix" not in steps["ruff check"]
    assert "-check" in steps["terraform fmt"]


def test_build_steps_fix_mode():
    steps = {s.name: s.cmd for s in check.build_steps(fix=True)}
    assert "--fix" in steps["ruff check"]
    assert "--check" not in steps["ruff format"]
    assert "-check" not in steps["terraform fmt"]


def test_run_skips_missing_tool(capsys):
    step = check.Step("fake", "ruff", ["x"], "narzedzie-ktorego-nie-ma-xyz")
    assert check.run(step) is True
    assert "SKIP" in capsys.readouterr().out


def test_help_exits_zero():
    result = subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "--fix" in result.stdout


def test_build_steps_exact_commands(monkeypatch, tmp_path):
    (tmp_path / ".terraform").mkdir()
    monkeypatch.setattr(check, "ROOT", tmp_path)
    steps = [(s.name, s.group, s.cmd, s.tool) for s in check.build_steps(fix=False)]
    assert steps == [
        ("ruff check", "ruff", ["ruff", "check", "scripts"], "ruff"),
        ("ruff format", "ruff", ["ruff", "format", "scripts", "--check"], "ruff"),
        (
            "terraform fmt",
            "terraform",
            ["terraform", "fmt", "-recursive", "-check", "-diff"],
            "terraform",
        ),
        ("terraform validate", "terraform", ["terraform", "validate"], "terraform"),
    ]


def test_build_steps_without_init_has_no_validate(monkeypatch, tmp_path):
    monkeypatch.setattr(check, "ROOT", tmp_path)
    assert "terraform validate" not in [s.name for s in check.build_steps(fix=False)]


@pytest.mark.parametrize(("returncode", "ok"), [(0, True), (1, False)])
def test_run_reports_result(monkeypatch, capsys, returncode, ok):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        return subprocess.CompletedProcess(cmd, returncode, stdout="out\n", stderr="err\n")

    monkeypatch.setattr(check.shutil, "which", lambda tool: f"/bin/{tool}")
    monkeypatch.setattr(check.subprocess, "run", fake_run)

    assert check.run(check.Step("krok", "ruff", ["ruff", "x"], "ruff")) is ok
    assert calls == [(["ruff", "x"], {"cwd": check.ROOT, "capture_output": True, "text": True})]
    expected = "OK    krok\n" if ok else "FAIL  krok\nout\nerr\n"
    assert capsys.readouterr().out == expected


@pytest.mark.parametrize(
    ("argv", "failing", "code", "ran", "message"),
    [
        ([], [], 0, ["ruff", "terraform"], "\nWszystko OK.\n"),
        ([], ["ruff", "terraform"], 1, ["ruff", "terraform"], "\nNiepowodzenia: ruff, terraform\n"),
        (["--skip", "terraform"], ["terraform"], 0, ["ruff"], "\nWszystko OK.\n"),
        (["--skip", "ruff", "--skip", "terraform"], [], 0, [], "\nWszystko OK.\n"),
    ],
)
def test_main(monkeypatch, capsys, argv, failing, code, ran, message):
    steps = [check.Step(n, n, [n], n) for n in ("ruff", "terraform")]
    executed = []

    def fake_run(step):
        executed.append(step.name)
        return step.name not in failing

    monkeypatch.setattr(check, "build_steps", lambda fix: steps)
    monkeypatch.setattr(check, "run", fake_run)
    monkeypatch.setattr(sys, "argv", ["check.py", *argv])

    assert check.main() == code
    assert executed == ran
    assert capsys.readouterr().out == message


@pytest.mark.parametrize(("argv", "fix"), [([], False), (["--fix"], True)])
def test_main_passes_fix_flag(monkeypatch, argv, fix):
    seen = []
    monkeypatch.setattr(check, "build_steps", lambda value: seen.append(value) or [])
    monkeypatch.setattr(sys, "argv", ["check.py", *argv])
    assert check.main() == 0
    assert seen == [fix]
