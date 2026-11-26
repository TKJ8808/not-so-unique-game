# Elder Mind (c) 2026 Tarun Kumar Jain. All rights reserved.
# Original work of Tarun Kumar Jain. Signature: EM3-ac3bc3ea24e5195d0555
"""Safe evaluator for playbook conditions (replaces eval in rag_system/tactical_db.py).

Grammar accepted (after translating AND/OR/NOT to and/or/not):
    expr    := BoolOp | Compare | UnaryOp(not) | Name | Constant
    Compare := operand (<, <=, >, >=, ==, !=) operand ...
Names must be keys of the game_state dict; constants must be numbers, bools or
strings. Anything else (calls, attributes, subscripts, lambdas, dunders,
comprehensions) is rejected at parse time. Values are never interpolated into
source text, so untrusted telemetry cannot inject code.
"""
from __future__ import annotations

import ast
import operator
import re
from functools import lru_cache

_CMP = {ast.Lt: operator.lt, ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge,
        ast.Eq: operator.eq, ast.NotEq: operator.ne}
_WORDS = re.compile(r"\b(AND|OR|NOT)\b")
MAX_LEN = 300


class RuleError(ValueError):
    pass


def _translate(cond: str) -> str:
    return _WORDS.sub(lambda m: m.group(1).lower(), cond)


def _check(node: ast.AST) -> None:
    if isinstance(node, ast.Expression):
        _check(node.body)
    elif isinstance(node, ast.BoolOp):
        if not isinstance(node.op, (ast.And, ast.Or)):
            raise RuleError("unsupported boolean operator")
        for v in node.values:
            _check(v)
    elif isinstance(node, ast.UnaryOp):
        if not isinstance(node.op, (ast.Not, ast.USub)):
            raise RuleError("unsupported unary operator")
        _check(node.operand)
    elif isinstance(node, ast.Compare):
        if not all(type(op) in _CMP for op in node.ops):
            raise RuleError("unsupported comparison")
        _check(node.left)
        for c in node.comparators:
            _check(c)
    elif isinstance(node, ast.Name):
        if node.id.startswith("_"):
            raise RuleError("private names are not allowed")
    elif isinstance(node, ast.Constant):
        if not isinstance(node.value, (int, float, bool, str)) or (isinstance(node.value, str) and len(node.value) > 64):
            raise RuleError("unsupported constant")
    else:
        raise RuleError(f"unsupported syntax: {type(node).__name__}")


@lru_cache(maxsize=512)
def compile_condition(cond: str) -> ast.Expression:
    if len(cond) > MAX_LEN:
        raise RuleError("condition too long")
    try:
        tree = ast.parse(_translate(cond), mode="eval")
    except SyntaxError as exc:
        raise RuleError(f"syntax error: {exc.msg}") from None
    _check(tree)
    return tree


class _Missing(Exception):
    pass


def _eval(node: ast.AST, state: dict):
    if isinstance(node, ast.Expression):
        return _eval(node.body, state)
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            return all(bool(_eval(v, state)) for v in node.values)
        return any(bool(_eval(v, state)) for v in node.values)
    if isinstance(node, ast.UnaryOp):
        v = _eval(node.operand, state)
        return (not v) if isinstance(node.op, ast.Not) else -v
    if isinstance(node, ast.Compare):
        left = _eval(node.left, state)
        for op, comp in zip(node.ops, node.comparators):
            right = _eval(comp, state)
            if not _CMP[type(op)](left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.Name):
        if node.id in ("True", "False"):
            return node.id == "True"
        if node.id not in state:
            raise _Missing(node.id)
        v = state[node.id]
        if not isinstance(v, (int, float, bool, str)):
            raise _Missing(node.id)
        return v
    if isinstance(node, ast.Constant):
        return node.value
    raise RuleError("unsupported node")  # unreachable after _check


def evaluate(cond: str, state: dict) -> bool:
    """True if the condition holds. Missing variables, type errors or invalid rules give False."""
    if not cond:
        return True
    try:
        return bool(_eval(compile_condition(cond), state))
    except (_Missing, RuleError, TypeError):
        return False
