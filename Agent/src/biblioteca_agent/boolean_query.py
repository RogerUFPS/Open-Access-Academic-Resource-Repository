"""Reconoce expresiones booleanas explícitas sin confundirlas con prosa."""
import re


BOOLEAN_OPERATORS = ('AND', 'OR', 'NOT')
QUOTED = r'(?:[\w.]+:)?"(?:[^"\\]|\\.)+"'
FIELD_CALL = r'(?!(?:AND|OR|NOT)\b)[A-Za-z][\w.]*\([\w-]+\)'
OPERATOR_TOKEN = re.compile(r'(' + QUOTED + '|' + FIELD_CALL
                            + r'|(?<![\w/:-])(?:AND|OR|NOT)(?![\w/:-])|[()])')


def format_boolean(parts):
    return ' '.join(parts).replace('( ', '(').replace(' )', ')')


def parse_boolean(text, *, require_operator=False):
    """Devuelve los operandos y operadores de una cadena bien formada."""
    parts = tuple(part.strip() for part in OPERATOR_TOKEN.split(text) if part.strip())
    if not parts or require_operator and not any(part in BOOLEAN_OPERATORS for part in parts):
        return ()
    depth, needs_term = 0, True
    for part in parts:
        if part in ('AND', 'OR'):
            if needs_term:
                return ()
            needs_term = True
        elif part == ')':
            if needs_term or depth == 0:
                return ()
            depth -= 1
        else:
            if not needs_term:
                return ()
            if part == '(':
                depth += 1
            elif part != 'NOT':
                if '"' in part and (not re.fullmatch(QUOTED, part) or not part.split('"', 1)[1][:-1].strip()):
                    return ()
                needs_term = False
    return parts if depth == 0 and not needs_term else ()


def explicit_boolean(text):
    """Reconoce la lógica escrita por el usuario sin confundirla con prosa."""
    return parse_boolean(text, require_operator=True)
