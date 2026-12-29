"""Numbers as they are written in India."""


def indian(n: int) -> str:
    """12,34,567: the last three digits, then pairs."""
    text = str(abs(n))
    head, tail = text[:-3], text[-3:]
    pairs = [head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1]
    return ("-" if n < 0 else "") + ",".join([*pairs, tail])
