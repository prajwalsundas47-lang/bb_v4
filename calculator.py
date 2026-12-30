import ast
import operator as op

_OPS = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
        ast.FloorDiv: op.floordiv, ast.Mod: op.mod, ast.Pow: op.pow,
        ast.USub: op.neg, ast.UAdd: op.pos}


def _value(node):
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        result = node.value
    elif isinstance(node, ast.UnaryOp):
        result = _OPS[type(node.op)](_value(node.operand))
    elif isinstance(node, ast.BinOp):
        a, b = _value(node.left), _value(node.right)
        if isinstance(node.op, ast.Pow) and abs(b) > 1000:
            raise ValueError("power too large")
        result = _OPS[type(node.op)](a, b)
    else:
        raise ValueError("not arithmetic")
    if isinstance(result, int) and result.bit_length() > 4000:
        raise ValueError("number too large")
    return result


def calculate(text):
    """Basic arithmetic without eval, so huge powers can't freeze the app."""
    try:
        expression = text.replace("x", "*").replace("X", "*")
        if len(expression) > 200:
            return "Invalid calculation."
        return str(_value(ast.parse(expression.strip(), mode="eval").body))
    except Exception:
        return "Invalid calculation."
