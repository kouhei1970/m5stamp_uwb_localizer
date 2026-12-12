import re
def extract_block(text, start_pat):
    i = text.find(start_pat)
    if i < 0: raise KeyError(start_pat)
    depth = 0
    for j in range(i, len(text)):
        c = text[j]
        if c == '(': depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return text[i:j+1]
    raise ValueError
def pins(block):
    out = {}
    for m in re.finditer(r'\(pin (\w+) \w+ \(at ([-\d.]+) ([-\d.]+) (\d+)\) \(length ([\d.]+)\)[\s\S]*?\(number "([^"]+)"', block):
        out[m.group(6)] = (float(m.group(2)), float(m.group(3)), int(m.group(4)), m.group(1))
    return out
