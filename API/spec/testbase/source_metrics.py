"""Static Lean source metrics, never invokes Lean or imports proof code."""
import hashlib
import re


def uncomment(text):
    out = []
    i = 0
    depth = 0
    string = False
    while i < len(text):
        c = text[i]
        if depth:
            if text.startswith('/-', i):
                depth += 1; out.extend('  '); i += 2
            elif text.startswith('-/', i):
                depth -= 1; out.extend('  '); i += 2
            else:
                out.append('\n' if c == '\n' else ' '); i += 1
        elif string:
            out.append(c); i += 1
            if c == '\\' and i < len(text):
                out.append(text[i]); i += 1
            elif c == '"':
                string = False
        elif text.startswith('/-', i):
            depth = 1; out.extend('  '); i += 2
        elif text.startswith('--', i):
            while i < len(text) and text[i] != '\n':
                out.append(' '); i += 1
        else:
            out.append(c); i += 1
            if c == '"':
                string = True
    if depth:
        raise ValueError('Unterminated block comment')
    return ''.join(out)


def analyze(data):
    text = data.decode('utf-8')
    code = uncomment(text)
    declarations = re.findall(r'(?m)^\s*(?:(?:private|protected|noncomputable)\s+)*(?:theorem|lemma)\s+([^\s(:{\[]+)', code)
    imports = re.findall(r'(?m)^\s*(?:public\s+|private\s+|meta\s+)*import\s+([^\n]+)', code)
    forbidden = sorted(set(re.findall(r'\b(?:sorry|sorryAx|admit|axiom|unsafe)\b', code)))
    return {
        'physical_lines': len(text.splitlines()),
        'code_lines': sum(bool(line.strip()) for line in code.splitlines()),
        'declaration_count': len(declarations),
        'declaration_names': declarations,
        'direct_imports': [item for line in imports for item in line.split()],
        'forbidden_tokens': forbidden,
        'sha256': hashlib.sha256(data).hexdigest(),
        'git_blob_sha': hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest(),
        'bytes': len(data),
    }
