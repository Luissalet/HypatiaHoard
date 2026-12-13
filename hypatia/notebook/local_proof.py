"""Check a complete polynomial identity over Q without evaluating external code."""

import ast
import re

import sympy as sp


def _polynomial(text: str) -> sp.Poly:
    # Parse a tiny arithmetic language. In particular, never simplify an
    # expression with an undefined denominator to a purported identity.
    if len(text) > 200 or "0x" in text or not re.fullmatch(r"[0-9x +*/^()\-]+", text):
        raise ValueError
    tree = ast.parse(text.strip().replace("^", "**"), mode="eval")
    x = sp.Symbol("x")

    def build(node):
        if isinstance(node, ast.Name) and node.id == "x":
            return sp.Poly(x, x, domain=sp.QQ)
        if isinstance(node, ast.Constant) and type(node.value) is int:
            return sp.Poly(node.value, x, domain=sp.QQ)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = build(node.operand)
            return -value if isinstance(node.op, ast.USub) else value
        if not isinstance(node, ast.BinOp):
            raise ValueError
        left = build(node.left)
        if isinstance(node.op, ast.Pow):
            if not isinstance(node.right, ast.Constant) or not 0 <= node.right.value <= 16:
                raise ValueError
            if not left.is_zero and left.degree() * node.right.value > 128:
                raise ValueError
            result = left ** node.right.value
        else:
            right = build(node.right)
            if isinstance(node.op, ast.Add):
                result = left + right
            elif isinstance(node.op, ast.Sub):
                result = left - right
            elif isinstance(node.op, ast.Mult):
                result = left * right
            elif isinstance(node.op, ast.Div) and right.degree() == 0:
                result = left.quo_ground(right.LC())
            else:
                raise ValueError
        if result.degree() > 128 or any(abs(c.p).bit_length() + c.q.bit_length() > 2048 for c in result.all_coeffs()):
            raise ValueError
        return result

    return build(tree.body)


def check_identity(claim: str) -> dict:
    try:
        lhs, rhs = claim.split("=")
        difference = _polynomial(lhs) - _polynomial(rhs)
    except (ValueError, SyntaxError):
        return {"status": "unsupported"}
    return {
        "status": "verified" if difference.is_zero else "refuted",
        "engine": f"SymPy {sp.__version__}", "domain": "Q[x]",
        "difference": str(difference.as_expr()),
    }
