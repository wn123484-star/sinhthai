"""Static AST & architectural compliance auditor for A-Life Ecosystem. # [ALIFE-T018]"""

from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass
from pathlib import Path


MAX_FUNC_LINES = 120
MAX_ELIF_BRANCHES = 15
ALLOWED_ROOTS = ("core", "entities", "environment", "visualizer", "tools", "main.py", "dashboard.py")


@dataclass
class AuditIssue:
    file: str
    line: int
    code: str
    message: str


def _count_elif_chain(if_node: ast.If) -> int:
    count = 1
    cur = if_node
    while len(cur.orelse) == 1 and isinstance(cur.orelse[0], ast.If):
        count += 1
        cur = cur.orelse[0]
    return count


def _is_blind_except_pass(handler: ast.ExceptHandler) -> bool:
    if len(handler.body) != 1 or not isinstance(handler.body[0], ast.Pass):
        return False
    if handler.type is None:
        return True
    if isinstance(handler.type, ast.Name) and handler.type.id == "Exception":
        return True
    return False


def audit_python_file(path: Path, rel_name: str) -> list[AuditIssue]:
    issues: list[AuditIssue] = []
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=rel_name)

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_lineno = getattr(node, "end_lineno", node.lineno)
            length = end_lineno - node.lineno + 1
            if length > MAX_FUNC_LINES:
                issues.append(AuditIssue(rel_name, node.lineno, "AST_FUNC_LEN", f"{node.name} has {length} lines (> {MAX_FUNC_LINES})"))
        elif isinstance(node, ast.If):
            chain = _count_elif_chain(node)
            if chain > MAX_ELIF_BRANCHES:
                issues.append(AuditIssue(rel_name, node.lineno, "AST_ELIF_CHAIN", f"elif chain of {chain} (> {MAX_ELIF_BRANCHES})"))
        elif isinstance(node, ast.ExceptHandler):
            if _is_blind_except_pass(node):
                issues.append(AuditIssue(rel_name, node.lineno, "AST_BLIND_EXCEPT", "Blind except Exception: pass forbidden"))
        elif rel_name.endswith("energy_ledger.py"):
            if isinstance(node, ast.Constant) and isinstance(node.value, float):
                issues.append(AuditIssue(rel_name, node.lineno, "ENERGY_FLOAT", f"Float constant {node.value!r} forbidden in energy_ledger"))
            elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
                issues.append(AuditIssue(rel_name, node.lineno, "ENERGY_DIV", "True division / forbidden in energy_ledger; use //"))
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "float":
                issues.append(AuditIssue(rel_name, node.lineno, "ENERGY_FLOAT_CALL", "float() forbidden in energy_ledger"))

    # Lock-Free Observer check: visualizer & dashboard must NEVER import TheWarden or touch entity files
    if rel_name.startswith("visualizer") or rel_name == "dashboard.py":
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "core.warden":
                issues.append(AuditIssue(rel_name, node.lineno, "OBSERVER_WARDEN", "Observer UI cannot import core.warden"))
            elif isinstance(node, ast.Import) and any(alias.name == "core.warden" for alias in node.names):
                issues.append(AuditIssue(rel_name, node.lineno, "OBSERVER_WARDEN", "Observer UI cannot import core.warden"))
        if rel_name.endswith("queries.py"):
            if "?mode=ro" not in source or "PRAGMA query_only=ON" not in source:
                issues.append(AuditIssue(rel_name, 1, "OBSERVER_NOT_RO", "queries.py must enforce ?mode=ro and PRAGMA query_only=ON"))
    return issues


def collect_target_files(root: Path) -> list[tuple[Path, str]]:
    files: list[tuple[Path, str]] = []
    for entry in ALLOWED_ROOTS:
        p = root / entry
        if not p.exists():
            continue
        if p.is_file() and p.suffix == ".py":
            files.append((p, entry))
        elif p.is_dir():
            for py in sorted(p.rglob("*.py")):
                rel = str(py.relative_to(root)).replace("\\", "/")
                files.append((py, rel))
    return files


def run_audit(root: Path) -> tuple[int, list[AuditIssue]]:
    targets = collect_target_files(root)
    all_issues: list[AuditIssue] = []
    for path, rel in targets:
        all_issues.extend(audit_python_file(path, rel))
    return len(targets), all_issues


def main() -> int:
    parser = argparse.ArgumentParser(description="Strict AST and architectural rules auditor")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero on any audit finding")
    parser.add_argument("--root", default=".", help="Project root path")
    args = parser.parse_args()

    file_count, issues = run_audit(Path(args.root).resolve())
    if not issues:
        print(f"PASS audit_alife_core: {file_count} files scanned, 0 violations.")
        return 0

    for issue in issues:
        print(f"FAIL [{issue.code}] {issue.file}:{issue.line} -> {issue.message}")
    print(f"SUMMARY: {file_count} files scanned, {len(issues)} violations.")
    return 1 if args.strict else 0


if __name__ == "__main__":
    raise SystemExit(main())
