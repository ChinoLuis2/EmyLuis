"""A safe arithmetic capability.

Evaluates a math expression by walking a parsed AST — never ``eval`` — so only
numbers, arithmetic operators, parentheses and a small whitelist of math
functions/constants are allowed. Anything else raises.
"""

from __future__ import annotations

import ast
import math
import operator as op

from ..core.capability import Capability

_BIN = {
    ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
    ast.FloorDiv: op.floordiv, ast.Mod: op.mod, ast.Pow: op.pow,
}
_UNARY = {ast.UAdd: op.pos, ast.USub: op.neg}
_FUNCS = {k: getattr(math, k) for k in (
    "sqrt", "sin", "cos", "tan", "log", "log10", "log2", "exp",
    "floor", "ceil", "fabs", "factorial", "radians", "degrees")}
_FUNCS.update(abs=abs, round=round, min=min, max=max)
_CONSTS = {"pi": math.pi, "e": math.e, "tau": math.tau}


def _eval(node: ast.AST) -> float:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, (int, float)):
            return node.value
        raise ValueError("only numeric constants are allowed")
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        return _BIN[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY:
        return _UNARY[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Name) and node.id in _CONSTS:
        return _CONSTS[node.id]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
            and node.func.id in _FUNCS and not node.keywords:
        return _FUNCS[node.func.id](*[_eval(a) for a in node.args])
    raise ValueError(f"unsupported expression element: {ast.dump(node)}")


def calc(params: dict) -> dict:
    expr = str(params.get("expression") or params.get("expr") or "").strip()
    if not expr:
        raise ValueError("no expression given")
    tree = ast.parse(expr, mode="eval")
    value = _eval(tree.body)
    return {"expression": expr, "value": value}


def register_compute(orch) -> list[str]:
    cap = Capability(
        "calc", "Safely evaluate an arithmetic/math expression.",
        calc, intents=("calc", "calculate", "math", "compute", "cuanto es", "calcular"))
    orch.register(cap)
    return [cap.name]
