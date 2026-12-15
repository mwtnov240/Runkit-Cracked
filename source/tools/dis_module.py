import sys, marshal, types, dis, os
def load(path):
    data=open(path,"rb").read()
    if data[:4] == b"\x2b\x0e\x0d\x0a" or path.endswith(".pyc"):
        data=data[16:]
    return marshal.loads(data)
def show(co, indent=0):
    args = list(co.co_varnames[:co.co_argcount]) + list(co.co_varnames[co.co_argcount:co.co_argcount+co.co_kwonlyargcount])
    print("  "*indent + f"=== {co.co_qualname} | line {co.co_firstlineno} | args={tuple(co.co_varnames[:co.co_argcount+co.co_kwonlyargcount])} | flags={co.co_flags:#x} argc={co.co_argcount}")
    print("  "*indent + "  CONSTS: " + " | ".join(f"{i}:{v!r}"[:160] for i,v in enumerate(co.co_consts) if not isinstance(v, types.CodeType)))
    print("  "*indent + "  NAMES: " + ", ".join(f"{i}:{n}" for i,n in enumerate(co.co_names)))
    for i in dis.get_instructions(co, show_caches=False):
        extra = ""
        if i.arg is not None:
            extra = f" arg={i.arg} val={i.argval!r}"
            if i.argrepr: extra += f" ({i.argrepr})"
        print("  "*indent + f"  {i.offset:4d} {i.opname:28s}{extra}")
    print()
    for c in co.co_consts:
        if isinstance(c, types.CodeType):
            show(c, indent+1)
if __name__ == "__main__":
    co = load(sys.argv[1])
    show(co)
