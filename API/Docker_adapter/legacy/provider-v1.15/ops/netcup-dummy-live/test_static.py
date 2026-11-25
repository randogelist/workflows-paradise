"""Static and synthetic audit-output parser checks; no host or compiler call."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ast,subprocess
from compile_qfb import parse_axioms, QFB_NAME, AUDIT, TYPE_RECORD, AXIOMS, Blocked
from common import ROOT

def rejected(raw):
    try:parse_axioms(raw)
    except (Blocked,UnicodeError):return
    raise AssertionError("invalid audit output was accepted")
def main():
    p=Path(__file__).resolve().parent
    for file in sorted(p.glob("*.py")):ast.parse(file.read_text(encoding="utf-8"),filename=str(file))
    subprocess.run(["bash","-n",str(p/"install-stage.sh")],check=True)
    marker="Audit.lean:1:0: info: SPINAL_DUMMY_EXACT_TYPE_MATCH\n"
    prefix="'"+QFB_NAME+"'"
    assert parse_axioms((marker+prefix+" does not depend on any axioms\n").encode())==[]
    assert parse_axioms((marker+prefix+" depends on axioms: [propext, Classical.choice, Quot.sound]\n").encode())==sorted(AXIOMS)
    rejected((marker+prefix+" depends on axioms: [sorryAx]\n").encode())
    rejected((prefix+" does not depend on any axioms\n").encode())
    rejected((marker+marker+prefix+" does not depend on any axioms\n").encode())
    rejected((marker+prefix+" does not depend on any axioms\n"+prefix+" depends on axioms: [propext]\n").encode())
    assert TYPE_RECORD["domain"]==TYPE_RECORD["codomain"]
    assert "forallE" in AUDIT and "thmInfo" in AUDIT
    print("DUMMY_LIVE_STATIC_AND_PARSER_FIXTURE_PASS; no host Docker, Lean, audit, deployment or delivery executed")
if __name__=="__main__":main()
