import sys
sys.path.insert(0, __file__.rsplit("\\",1)[0])
from bt_common import *
key = sys.argv[1]; pages = sys.argv[2:]
def f(b):
    s = S(b, key)
    for p in pages:
        s.go(p); print("=====", p, s.page.url); print(s.text()[:1800]); print("BUTTONS:", s.buttons()); print("ERR:", s.drain())
run(f)
