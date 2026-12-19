"""Measure package size honestly: physical lines, SLOC, lexical code tokens, code chars, max line length."""

from __future__ import annotations

import ast
import io
import sys
import tokenize
from pathlib import Path

_SKIP_TOK = {
    tokenize.COMMENT,
    tokenize.NL,
    tokenize.NEWLINE,
    tokenize.INDENT,
    tokenize.DEDENT,
    tokenize.ENDMARKER,
    tokenize.ENCODING,
}


def file_metrics(path: Path) -> dict:
    src = path.read_text(encoding="utf-8")
    raw_lines = src.splitlines()
    doc_lines: set[int] = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if (
                isinstance(first, ast.Expr)
                and isinstance(getattr(first, "value", None), ast.Constant)
                and isinstance(first.value.value, str)
            ):
                doc_lines.update(range(first.lineno, first.end_lineno + 1))
    code_lines: set[int] = set()
    tokens = 0
    chars = 0
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type in _SKIP_TOK:
            continue
        if tok.start[0] in doc_lines and tok.end[0] in doc_lines and tok.type == tokenize.STRING:
            continue
        code_lines.update(range(tok.start[0], tok.end[0] + 1))
        tokens += 1
        chars += len(tok.string)
    return {
        "lines": len(raw_lines),
        "sloc": len(code_lines - doc_lines),
        "tokens": tokens,
        "chars": chars,
        "raw_chars": len(src),
        "max_line_len": max((len(ln) for ln in raw_lines), default=0),
        "lines_over_110": sum(1 for ln in raw_lines if len(ln) > 110),
    }


def count(pkg: Path) -> dict:
    files = sorted(pkg.glob("*.py"))
    per_file = {f.name: file_metrics(f) for f in files}
    return {
        "modules": len(files),
        "lines": sum(v["lines"] for v in per_file.values()),
        "sloc": sum(v["sloc"] for v in per_file.values()),
        "tokens": sum(v["tokens"] for v in per_file.values()),
        "chars": sum(v["chars"] for v in per_file.values()),
        "raw_chars": sum(v["raw_chars"] for v in per_file.values()),
        "max_line_len": max((v["max_line_len"] for v in per_file.values()), default=0),
        "lines_over_110": sum(v["lines_over_110"] for v in per_file.values()),
        "files": per_file,
    }


if __name__ == "__main__":
    for p in sys.argv[1:]:
        print(p, count(Path(p)))
