"""CLI end-to-end tests, all five renderers, and parser/auditor edge cases."""

from __future__ import annotations

import io
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from expdiff import diff_tables, read_path, read_text
from expdiff.cli import EXIT_FAIL, EXIT_OK, EXIT_USAGE, main
from expdiff.render import render_json, render_latex, render_markdown, render_svg, render_terminal, use_color

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class _AsciiStream(io.StringIO):
    @property
    def encoding(self):
        return "ascii"


def test_cli_exit_codes_and_outputs(tmp_path, capsys):
    ex_broken = EXAMPLES / "broken/01_scale_mismatch"
    ex_healthy = EXAMPLES / "healthy"

    # Broken without --fail-on-regression -> 0
    assert main([str(ex_broken / "v1.csv"), str(ex_broken / "v2.csv"), "--no-color"]) == EXIT_OK
    out = capsys.readouterr().out
    assert "SCALE_MISMATCH" in out and "0.8942" in out and "89.10" in out

    # Broken with --fail-on-regression -> 1
    assert (
        main([str(ex_broken / "v1.csv"), str(ex_broken / "v2.csv"), "--fail-on-regression", "--no-color"])
        == EXIT_FAIL
    )
    capsys.readouterr()

    # Healthy with --fail-on-regression -> 0
    assert (
        main([str(ex_healthy / "v1.tex"), str(ex_healthy / "v2.tex"), "--fail-on-regression", "--no-color"])
        == EXIT_OK
    )
    capsys.readouterr()

    # Write all four file outputs + stdout JSON
    j, md, tex, svg = tmp_path / "r.json", tmp_path / "r.md", tmp_path / "r.tex", tmp_path / "r.svg"
    rc = main(
        [
            str(ex_healthy / "v1.tex"),
            str(ex_healthy / "v2.tex"),
            "--json",
            str(j),
            "--md",
            str(md),
            "--latex",
            str(tex),
            "--svg",
            str(svg),
            "--color",
            "always",
        ]
    )
    assert rc == EXIT_OK
    term = capsys.readouterr().out
    assert "\x1b[" in term
    data = json.loads(j.read_text(encoding="utf-8"))
    assert data["schema"] == "expdiff/1" and not data["failing"]
    assert "## expdiff summary" in md.read_text(encoding="utf-8")
    tex_s = tex.read_text(encoding="utf-8")
    assert "\\toprule" in tex_s and "\\mathbf{" in tex_s and "\\underline{" in tex_s
    root = ET.fromstring(svg.read_text(encoding="utf-8"))
    assert root.tag.endswith("svg")

    # --json (stdout) suppresses terminal table
    assert main([str(ex_healthy / "v1.tex"), str(ex_healthy / "v2.tex"), "--json"]) == EXIT_OK
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["schema"] == "expdiff/1"


def test_cli_stdin_and_errors(tmp_path, monkeypatch, capsys):
    csv_a = "method,OA\nOurs,80.0\n"
    p_b = tmp_path / "b.csv"
    p_b.write_text("method,OA\nOurs,85.0\n", encoding="utf-8")
    monkeypatch.setattr("sys.stdin", io.StringIO(csv_a))
    assert main(["-", str(p_b), "--format", "csv", "--no-color"]) == EXIT_OK
    assert "+5.0" in capsys.readouterr().out

    # Missing file -> EXIT_USAGE (2)
    assert main([str(tmp_path / "nope.csv"), str(p_b)]) == EXIT_USAGE
    assert "expdiff: error:" in capsys.readouterr().err

    # Bad key -> EXIT_USAGE (2)
    assert main([str(p_b), str(p_b), "--key", "nonexistent"]) == EXIT_USAGE
    assert "not found" in capsys.readouterr().err

    # Empty CSV -> EXIT_USAGE (2)
    empty = tmp_path / "empty.csv"
    empty.write_text("   \n", encoding="utf-8")
    assert main([str(empty), str(p_b)]) == EXIT_USAGE
    capsys.readouterr()


def test_cli_output_safety(tmp_path, capsys):
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    text = "method,OA\nM,10.0\n"
    a.write_text(text, encoding="utf-8")
    b.write_text(text, encoding="utf-8")
    args = [str(a), str(b)]
    assert main([*args, "--json", str(a)]) == EXIT_USAGE
    assert a.read_text(encoding="utf-8") == text
    out = tmp_path / "report"
    assert main([*args, "--json", str(out), "--md", str(out)]) == EXIT_USAGE
    assert not out.exists()
    assert main([*args, "--json", str(tmp_path / "missing" / "out.json")]) == EXIT_USAGE
    assert main([*args, "--json", "--md", "-"]) == EXIT_USAGE
    for flag, v in (("--noise-k", "nan"), ("--noise-k", "-1"), ("--min-delta", "inf")):
        assert main([*args, flag, v]) == EXIT_USAGE
    capsys.readouterr()
    assert main([*args, "--md", "-"]) == EXIT_OK
    report = capsys.readouterr().out
    assert report.startswith("## expdiff summary")
    assert "paired," not in report
    assert main(["-", "-", "--format", "csv"]) == EXIT_USAGE


def test_cli_non_utf8_unicode_data(tmp_path, monkeypatch):
    a, b = tmp_path / "旧.csv", tmp_path / "新.csv"
    a.write_text("method,OA\n模型🚀,10.0\n", encoding="utf-8")
    b.write_text("method,OA\n模型🚀,12.0\n", encoding="utf-8")
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding="ascii")
    monkeypatch.setattr("sys.stdout", stream)
    assert main([str(a), str(b), "--no-color"]) == EXIT_OK
    stream.flush()
    assert "\\u6a21" in raw.getvalue().decode("ascii")
    stream.seek(0)
    stream.truncate()
    assert main([str(a), str(b), "--json"]) == EXIT_OK
    stream.flush()
    assert json.loads(raw.getvalue().decode("ascii"))["cells"][0]["key"] == ["模型🚀"]


def test_cli_overrides_and_only_filter(tmp_path, capsys):
    a = tmp_path / "a.csv"
    b = tmp_path / "b.csv"
    a.write_text("model,ScoreX,ScoreY\nM1,10.0,10.0\nM2,20.0,20.0\n", encoding="utf-8")
    b.write_text("model,ScoreX,ScoreY\nM1,12.0,12.0\nM2,20.0,20.0\n", encoding="utf-8")
    rc = main(
        [
            str(a),
            str(b),
            "--higher",
            "ScoreX",
            "--lower",
            "ScoreY",
            "--only",
            "regressed",
            "--fail-on-regression",
            "--no-color",
        ]
    )
    assert rc == EXIT_FAIL
    out = capsys.readouterr().out
    assert "scorey" in out and "scorex" not in out and "M2" not in out


def test_no_color_env_and_ascii_fallback(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    assert not use_color()
    assert use_color(force=True)
    assert not use_color(force=False)
    ex = EXAMPLES / "broken/04_seed_noise"
    rep = diff_tables(read_path(str(ex / "v1.md")), read_path(str(ex / "v2.md")))
    txt = render_terminal(rep, color=False, stream=_AsciiStream())
    txt.encode("ascii")  # must be pure ASCII
    assert "->" in txt and "+-" in txt


def test_all_renderers_on_every_example():
    cases = sorted([p for p in (EXAMPLES / "broken").iterdir() if p.is_dir()] + [EXAMPLES / "healthy"])
    for case in cases:
        v1, v2 = next(case.glob("v1.*")), next(case.glob("v2.*"))
        rep = diff_tables(read_path(str(v1)), read_path(str(v2)))
        assert render_terminal(rep, color=False)
        assert render_terminal(rep, color=True, only="changed")
        assert render_markdown(rep).startswith("## expdiff summary")
        assert "\\begin{tabular}" in render_latex(rep)
        ET.fromstring(render_svg(rep, case.name))
        assert json.loads(render_json(rep))["schema"] == "expdiff/1"


def test_parser_and_auditor_edge_cases():
    # UTF-8 BOM + duplicate columns + ignored notes column
    t1 = read_text("\ufeffmethod,OA,OA,OA.1,notes\nOurs,80.0,1.0,2.0,baseline\n", "csv")
    t2 = read_text("method,OA,OA,OA.1,notes\nOurs,82.0,1.0,2.0,v2 run\n", "csv")
    rep = diff_tables(t1, t2).to_dict()
    assert "notes" not in rep["metrics"] and "notes" not in rep["key"]
    assert len(set(t1.names)) == len(t1.names)  # no duplicate column collision

    # Escaped Markdown pipe & LaTeX comments + multicolumn + escaped &
    md_a = "| Method | Acc |\n|---|---:|\n| A\\|B | 80.0 |\n"
    md_b = "| Method | Acc |\n|---|---:|\n| A\\|B | 85.0 |\n"
    assert diff_tables(read_text(md_a, "markdown"), read_text(md_b, "markdown")).summary()["IMPROVED"] == 1

    tex_a = (
        "% comment\n\\begin{tabular}{ll}\n\\toprule\n"
        "Method & \\multicolumn{1}{c}{OA (\\%) $\\uparrow$} \\\\\n\\midrule\n"
        "A \\& B & 80.0 \\\\\n\\bottomrule\n\\end{tabular}\n"
    )
    tex_b = (
        "\\begin{tabular}{ll}\n\\toprule\n"
        "Method & OA (\\%) $\\uparrow$ \\\\\n\\midrule\n"
        "A \\& B & 84.0 \\\\\n\\bottomrule\n\\end{tabular}\n"
    )
    assert diff_tables(read_text(tex_a, "latex"), read_text(tex_b, "latex")).summary()["IMPROVED"] == 1

    # Conflicting ↑ vs ↓ marks across A and B -> neutral (CHANGED, polarity 0)
    ca = read_text("method,Foo ↑\nM,1.0\n", "csv")
    cb = read_text("method,Foo ↓\nM,2.0\n", "csv")
    rc = diff_tables(ca, cb).to_dict()
    assert rc["cells"][0]["polarity"] == 0 and rc["cells"][0]["verdict"] == "CHANGED"

    # Duplicate keys flagged and excluded from pairing
    da = read_text("method,OA\nM,80\nM,81\nK,90\n", "csv")
    db = read_text("method,OA\nM,85\nK,90\n", "csv")
    rd = diff_tables(da, db).to_dict()
    assert rd["failing"] and rd["rows"]["duplicate_a"] == [["M"]]
    assert any(a["code"] == "DUPLICATE_KEY" for a in rd["audits"])

    # Numeric hardware column (batch_size / bs) in multi-seed JSONL must NOT crash or average bs
    ja = (
        '{"method":"M","seed":0,"bs":32,"acc":80.0,"latency":10.0}\n'
        '{"method":"M","seed":1,"bs":32,"acc":81.0,"latency":10.2}\n'
    )
    jb = (
        '{"method":"M","seed":0,"bs":64,"acc":84.0,"latency":6.0}\n'
        '{"method":"M","seed":1,"bs":64,"acc":85.0,"latency":6.2}\n'
    )
    rj = diff_tables(read_text(ja, "jsonl"), read_text(jb, "jsonl")).to_dict()
    assert any(a["code"] == "HARDWARE_CHANGED" and a["column"] == "bs" for a in rj["audits"])
    lat_cell = [c for c in rj["cells"] if c["metric"] == "latency"][0]
    assert lat_cell["verdict"] == "ANOMALY" and lat_cell["code"] == "HARDWARE_CHANGED"

    # Error handling for malformed inputs
    with pytest.raises(ValueError):
        read_text("not json\n", "jsonl")
    with pytest.raises(ValueError):
        read_text("[1, 2, 3]\n", "jsonl")
    with pytest.raises(ValueError):
        read_text("no pipes here\n", "markdown")
    with pytest.raises(ValueError):
        read_text("   ", "latex")
    with pytest.raises(ValueError):
        read_text("a,b\n1,2\n", "xml")


def test_require_baseline_prevents_partial_outputs(tmp_path, capsys):
    case = EXAMPLES / "broken/09_incomplete_run"
    args = [str(case / "v1.csv"), str(case / "v2.csv"), "--key", "dataset", "--fail-on-regression"]
    assert main(args) == EXIT_OK
    capsys.readouterr()
    path = tmp_path / "report.md"
    path.write_text("previous", encoding="utf-8")
    assert main([*args, "--require-baseline", "--md", str(path), "--json"]) == EXIT_USAGE
    captured = capsys.readouterr()
    assert not captured.out
    expected = 'incomplete baseline: 1 row(s) [["Test"]], 1 column(s) ["rmse"]'
    assert captured.err.strip() == "expdiff: error: " + expected
    assert path.read_text(encoding="utf-8") == "previous"


@pytest.mark.parametrize(
    "new,code",
    [
        ("x,OA,RMSE\nA,80,2\n", EXIT_USAGE),
        ("x,OA\nB,70\nA,80\n", EXIT_USAGE),
        ("x,OA,RMSE\nB,70,3\nA,80,2\nC,81,1\n", EXIT_OK),
        ("x,OA,RMSE\nB,70,3\nA,79,2\n", EXIT_FAIL),
    ],
)
def test_baseline_is_directional_and_orthogonal_to_regression(new, code, tmp_path, capsys):
    old, candidate = tmp_path / "base.csv", tmp_path / "new.csv"
    old.write_text("x,OA,RMSE\nA,80,2\nB,70,3\n", encoding="utf-8")
    candidate.write_text(new, encoding="utf-8")
    args = [str(old), str(candidate), "--key", "x", "--require-baseline", "--fail-on-regression"]
    assert main(args) == code
    assert ("incomplete baseline" in capsys.readouterr().err) == (code == EXIT_USAGE)
