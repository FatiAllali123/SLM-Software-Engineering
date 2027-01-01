import json

import pytest

from agents.maintainability import main, measure_code, measure_paths


def test_simple_code_is_rank_a_without_debt():
    result = measure_code("def add(a, b):\n    return a + b\n")
    assert result["rank"] == "A"
    assert result["functions"] == 1
    assert result["signals"] == []


def test_complex_function_is_reported():
    body = "".join(f"    if x == {i}:\n        return {i}\n" for i in range(12))
    result = measure_code("def f(x):\n" + body + "    return -1\n")
    assert result["max_complexity"] == 13
    assert any("complexité 13" in s["signal"] for s in result["signals"])


def test_long_function_is_reported():
    result = measure_code("def f():\n" + "    x = 1\n" * 61)
    assert any("lignes 62" in s["signal"] for s in result["signals"])


def test_todo_counts_in_comments_only():
    result = measure_code('x = "# TODO dans une chaîne"\n# TODO: vrai marqueur\n')
    assert [s["line"] for s in result["signals"]] == [2]


def test_invalid_code_raises():
    with pytest.raises(SyntaxError):
        measure_code("def (:\n")


def test_paths_skip_blocked_folders_and_list_bad_files(tmp_path):
    (tmp_path / "ok.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "bad.py").write_text("def (:\n", encoding="utf-8")
    (tmp_path / ".venv").mkdir()
    (tmp_path / ".venv" / "lib.py").write_text("x = 1\n", encoding="utf-8")
    report = measure_paths([str(tmp_path)])
    assert report["summary"]["files"] == 1
    assert len(report["summary"]["skipped"]) == 1


def test_cli_writes_reports(tmp_path, capsys):
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    out_json, out_md = tmp_path / "r.json", tmp_path / "r.md"
    assert main([str(tmp_path), "--json", str(out_json), "--markdown", str(out_md)]) == 0
    assert json.loads(out_json.read_text(encoding="utf-8"))["summary"]["files"] == 1
    assert "Maintenabilité" in out_md.read_text(encoding="utf-8")
    assert main([str(tmp_path / "absent")]) == 2
