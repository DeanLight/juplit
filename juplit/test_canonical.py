"""Tests for `juplit check --canonical`: a paired `.py` that a sync would rewrite fails."""

import pytest
from IPython.display import display

from juplit.tasks import check_canonical, first_rewrite

HEADER = """\
# ---
# jupyter:
#   jupytext:
#     formats: ipynb,py:percent
#     text_representation:
#       extension: .py
#       format_name: percent
#       format_version: '1.3'
# ---

"""
GOOD = "# %% [markdown]\n# Prose.\n\n# %%\ndef f():\n    return 1\n"

# Each form jupytext rewrites, with the first line that changes and what it becomes.
REWRITTEN = {
    "code after markdown with no # %%": (
        "# %% [markdown]\n# Prose.\n\ndef f():\n    return 1\n", 3, "", "#"),
    "a blank line inside markdown": (
        "# %% [markdown]\n# A.\n\n# B.\n\n# %%\nx = 1\n", 3, "", "#"),
    "a shell-like code line": (
        "# %%\nx = 1\n\necho\n", 4, "echo", "# echo"),
}


@pytest.mark.parametrize("text, line, old, new", REWRITTEN.values(), ids=REWRITTEN.keys())
def test_each_form_a_sync_rewrites_is_found_at_its_first_changed_line(text, line, old, new):
    found = first_rewrite(text)
    display(found)
    assert found == (line, old, new)


@pytest.mark.parametrize("text", [
    GOOD,
    HEADER + GOOD,
    HEADER.replace("# ---\n\n", "#       jupytext_version: 0.0.1\n# ---\n\n") + GOOD,
], ids=["no header", "header", "another jupytext's version"])
def test_text_in_jupytext_form_is_not_rewritten(text):
    assert first_rewrite(text) is None


PYPROJECT = """\
[tool.juplit]
notebook_src_dirs = "src"

[tool.jupytext]
formats = "ipynb,py:percent"
"""


def _project(tmp_path, monkeypatch, files: dict[str, str]) -> None:
    (tmp_path / "pyproject.toml").write_text(PYPROJECT)
    (tmp_path / "src").mkdir()
    for name, body in files.items():
        (tmp_path / "src" / name).write_text(HEADER + body)
    monkeypatch.chdir(tmp_path)


def test_check_canonical_passes_when_every_pair_is_in_jupytext_form(tmp_path, monkeypatch, capsys):
    _project(tmp_path, monkeypatch, {"a.py": GOOD, "b.py": GOOD})

    assert check_canonical() is True
    assert capsys.readouterr().out == "check: 2 paired notebook(s) in jupytext's percent form\n"


def test_check_canonical_names_the_file_and_the_first_change(tmp_path, monkeypatch, capsys):
    text, _, _, _ = REWRITTEN["a shell-like code line"]
    _project(tmp_path, monkeypatch, {"a.py": GOOD, "b.py": text})

    assert check_canonical() is False
    out = capsys.readouterr().out
    line = HEADER.count("\n") + 4
    assert out == (
        f'check FAIL src/b.py: not in jupytext\'s percent form, so `juplit sync` will rewrite it; '
        f'the first change is at line {line}: "echo" becomes "# echo". '
        "Run `juplit sync` and read the diff before you commit.\n"
    )


def test_check_canonical_with_no_paired_files_is_not_a_pass(tmp_path, monkeypatch, capsys):
    (tmp_path / "pyproject.toml").write_text(PYPROJECT)
    monkeypatch.chdir(tmp_path)

    assert check_canonical() is False
    assert capsys.readouterr().out == 'check FAIL no paired percent notebooks under notebook_src_dirs ["src"]\n'


def test_the_cli_runs_it_only_with_canonical(tmp_path, monkeypatch, capsys):
    from juplit.cli import app

    text, _, _, _ = REWRITTEN["a shell-like code line"]
    _project(tmp_path, monkeypatch, {"b.py": text})

    with pytest.raises(SystemExit) as exc:                    # cyclopts exits on every command
        app(["check"])
    assert exc.value.code in (0, None)                        # no artifacts: passes as before
    assert capsys.readouterr().out == "check: no artifact notebooks configured\n"

    with pytest.raises(SystemExit) as exc:
        app(["check", "--canonical"])
    assert exc.value.code == 1
    out = capsys.readouterr().out
    assert "check FAIL src/b.py: not in jupytext's percent form" in out
    assert "check: no artifact notebooks configured" in out   # the artifact check still ran
