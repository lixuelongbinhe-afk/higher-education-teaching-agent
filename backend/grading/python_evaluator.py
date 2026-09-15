"""Python 课程题受限评测器。

这是可信教学作业评测，不是系统级安全沙箱。代码先经过 AST 规则检查，
再在独立子进程、临时目录、超时和输出限制下运行固定测试用例。
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


FORBIDDEN_NODES = (
    ast.Import,
    ast.ImportFrom,
    ast.With,
    ast.AsyncWith,
    ast.Try,
    ast.Raise,
    ast.Delete,
)
FORBIDDEN_CALLS = {
    "__import__", "open", "eval", "exec", "compile", "input", "breakpoint",
    "getattr", "setattr", "delattr", "globals", "locals", "vars", "dir",
}
MAX_OUTPUT = 32 * 1024
MAX_SOURCE = 2 * 1024 * 1024


class AstSafetyChecker:
    def check(self, source: str) -> list[str]:
        if len(source.encode("utf-8")) > MAX_SOURCE:
            return ["源代码超过 2 MB 限制。"]
        try:
            tree = ast.parse(source)
        except SyntaxError as exc:
            return [f"语法错误：第 {exc.lineno or 0} 行。"]
        violations: list[str] = []
        for node in ast.walk(tree):
            if isinstance(node, FORBIDDEN_NODES):
                violations.append(f"不允许的语法节点：{type(node).__name__}。")
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:
                    violations.append(f"不允许调用：{node.func.id}。")
                if isinstance(node.func, ast.Attribute) and node.func.attr in FORBIDDEN_CALLS:
                    violations.append(f"不允许调用：{node.func.attr}。")
            if isinstance(node, ast.Attribute) and node.attr.startswith("__"):
                violations.append("不允许访问双下划线属性。")
            if isinstance(node, ast.Name) and node.id in {"__builtins__", "__loader__", "__spec__"}:
                violations.append(f"不允许访问运行时对象：{node.id}。")
        return list(dict.fromkeys(violations))


@dataclass(slots=True)
class EvaluationResult:
    score: float
    max_score: float
    test_cases: list[dict[str, Any]] = field(default_factory=list)
    violations: list[str] = field(default_factory=list)
    timed_out: bool = False
    runtime_error: str | None = None
    function_name: str | None = None
    structure_score: float = 0.0
    readability_score: float = 0.0

    @property
    def passed_count(self) -> int:
        return sum(1 for item in self.test_cases if item.get("passed"))

    def model_dump(self) -> dict[str, Any]:
        return {
            "score": self.score,
            "max_score": self.max_score,
            "test_cases": self.test_cases,
            "violations": self.violations,
            "timed_out": self.timed_out,
            "runtime_error": self.runtime_error,
            "function_name": self.function_name,
            "structure_score": self.structure_score,
            "readability_score": self.readability_score,
        }


_HARNESS = r'''
import contextlib, json

class LimitedWriter:
    def __init__(self, limit):
        self.limit = limit
        self.parts = []
        self.size = 0

    def write(self, value):
        self.size += len(value.encode("utf-8"))
        if self.size > self.limit:
            raise RuntimeError("输出超过限制")
        self.parts.append(value)
        return len(value)

    def flush(self):
        return None

    def getvalue(self):
        return "".join(self.parts)

with open("submission.py", "r", encoding="utf-8") as source_file:
    source = source_file.read()
with open("tests.json", "r", encoding="utf-8") as tests_file:
    tests = json.load(tests_file)
namespace = {{"__name__": "student_submission"}}
result = {{"tests": [], "error": None}}
try:
    module_output = LimitedWriter({max_output})
    with contextlib.redirect_stdout(module_output):
        exec(compile(source, "submission.py", "exec"), namespace, namespace)
    name = {function_name!r}
    function = namespace.get(name)
    if not callable(function):
        raise NameError("函数不存在: " + str(name))
    for index, case in enumerate(tests):
        args = case.get("args", [])
        kwargs = case.get("kwargs", {{}})
        expected = case.get("expect")
        out = LimitedWriter({max_output})
        with contextlib.redirect_stdout(out):
            actual = function(*args, **kwargs)
        text = out.getvalue()
        result["tests"].append({{"index": index, "passed": actual == expected, "actual": repr(actual), "expected": repr(expected), "stdout": text}})
except Exception as exc:
    result["error"] = type(exc).__name__ + ": " + str(exc)
print(json.dumps(result, ensure_ascii=False))
'''


class PythonEvaluator:
    def __init__(self, *, timeout_seconds: float = 2.0, max_output: int = MAX_OUTPUT, checker: AstSafetyChecker | None = None) -> None:
        self.timeout_seconds = timeout_seconds
        self.max_output = max_output
        self.checker = checker or AstSafetyChecker()

    def evaluate(
        self,
        source: str,
        tests: list[dict[str, Any]],
        *,
        function_name: str | None = None,
        expected_parameters: list[str] | None = None,
    ) -> EvaluationResult:
        violations = self.checker.check(source)
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return EvaluationResult(score=0.0, max_score=10.0, violations=violations)
        definitions = [node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
        function_name = function_name or (definitions[0].name if definitions else None)
        if not function_name:
            violations.append("未找到函数定义。")
        structure_score = 0.0
        if definitions:
            target = next((node for node in definitions if node.name == function_name), definitions[0])
            actual_params = [arg.arg for arg in target.args.args]
            if expected_parameters is None or actual_params == expected_parameters:
                structure_score = 2.0
            if any(isinstance(node, ast.Return) for node in ast.walk(target)):
                structure_score += 2.0
            if function_name == target.name:
                structure_score += 1.0
        if violations:
            return EvaluationResult(score=0.0, max_score=10.0, violations=violations, function_name=function_name, structure_score=structure_score)
        command = _HARNESS.format(function_name=function_name, max_output=self.max_output)
        child_environment = {
            key: os.environ[key]
            for key in ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP")
            if key in os.environ
        }
        child_environment["PYTHONIOENCODING"] = "utf-8"
        try:
            with tempfile.TemporaryDirectory(prefix="teaching-eval-") as workdir:
                root = Path(workdir)
                (root / "submission.py").write_text(source, encoding="utf-8")
                (root / "tests.json").write_text(json.dumps(tests, ensure_ascii=False), encoding="utf-8")
                completed = subprocess.run(
                    [sys.executable, "-I", "-S", "-c", command],
                    cwd=root,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=self.timeout_seconds,
                    env=child_environment,
                    check=False,
                )
        except subprocess.TimeoutExpired:
            return EvaluationResult(score=0.0, max_score=10.0, violations=violations, timed_out=True, function_name=function_name, structure_score=structure_score)
        except (OSError, TypeError, ValueError) as exc:
            return EvaluationResult(score=0.0, max_score=10.0, runtime_error=f"评测进程启动失败：{type(exc).__name__}。", function_name=function_name, structure_score=structure_score)
        if len(completed.stdout.encode("utf-8")) > self.max_output:
            return EvaluationResult(score=0.0, max_score=10.0, violations=["评测输出超过限制。"], function_name=function_name, structure_score=structure_score)
        try:
            result = json.loads(completed.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return EvaluationResult(score=0.0, max_score=10.0, runtime_error="评测进程没有返回有效结果。", function_name=function_name, structure_score=structure_score)
        cases = result.get("tests", [])
        runtime_error = result.get("error")
        test_score = 7.0 * (sum(1 for case in cases if case.get("passed")) / len(tests)) if tests else 0.0
        readability = 1.0 if any(isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str) for node in ast.walk(tree)) else 0.5
        total = round(min(10.0, test_score + structure_score * 0.4 + readability), 2)
        return EvaluationResult(score=total, max_score=10.0, test_cases=cases, violations=violations, runtime_error=runtime_error, function_name=function_name, structure_score=structure_score, readability_score=readability)

    def evaluate_file(self, path: Path, tests: list[dict[str, Any]], **kwargs: Any) -> EvaluationResult:
        if path.suffix.lower() != ".py":
            return EvaluationResult(score=0.0, max_score=10.0, violations=["只接受 .py 文件。"])
        try:
            return self.evaluate(path.read_text(encoding="utf-8"), tests, **kwargs)
        except (OSError, UnicodeError) as exc:
            return EvaluationResult(score=0.0, max_score=10.0, runtime_error=f"无法读取提交：{type(exc).__name__}。")
