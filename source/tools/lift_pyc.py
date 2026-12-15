#!/usr/bin/env python3
"""lift_pyc.py - convert CPython 3.14 marshal code objects into readable pseudo-source.

This is NOT a full decompiler: it folds the evaluation stack into expressions, keeps source
line numbers, labels jump targets and prints loops/branches as `if`/`goto`. The result is a
readable, source-shaped listing (not intended to compile) for modules that were not
hand-reconstructed yet.

Usage: python lift_pyc.py <input-file-or-dir> <output-dir> [--ext .py]
Inputs may be .pyc files (16-byte header) or raw marshal code objects (RUNKIT build code/*).
"""
import dis
import marshal
import os
import sys
import types

PYC_MAGIC = b"\x2b\x0e\x0d\x0a"


def _short(v, n=140):
    r = repr(v)
    return r if len(r) <= n else r[:n] + "...<trunc>"


def _const(c):
    if isinstance(c, types.CodeType):
        return "<code %s L%s>" % (c.co_name, c.co_firstlineno)
    return _short(c)


class Lifter:
    def __init__(self, out):
        self.out = out

    def w(self, indent, s):
        self.out.write("    " * indent + s + "\n")

    def lift(self, co, indent=0, header=True):
        if header:
            args = list(co.co_varnames[:co.co_argcount])
            kw = list(co.co_varnames[co.co_argcount:co.co_argcount + co.co_kwonlyargcount])
            if kw:
                args.append("*")
                args.extend(kw)
            if co.co_flags & 0x04:
                args.append("*args")
            if co.co_flags & 0x08:
                args.append("**kwargs")
            self.w(indent, "def %s(%s):  # line %s, %s:%s" % (
                getattr(co, "co_qualname", co.co_name), ", ".join(args), co.co_firstlineno,
                co.co_filename, co.co_firstlineno))
        else:
            self.w(indent, "# module %s  (%s)" % (co.co_name, co.co_filename))
        ins = list(dis.get_instructions(co, show_caches=False))
        # labels: jump targets + exception table starts
        targets = set()
        for i in ins:
            if i.opcode in dis.hasjabs or i.opcode in dis.hasjrel:
                if isinstance(i.argval, int):
                    targets.add(i.argval)
        # also label EH ranges if visible via dis._parse_exception_table
        try:
            for e in dis._parse_exception_table(co):
                targets.add(e.start)
                targets.add(e.target)
        except Exception:
            pass
        byoff = {i.offset: i for i in ins}
        stack = []
        seen_const_fns = set()
        last_line = None
        def lab(off):
            if off in targets:
                self.w(indent, "L%d:" % off)
        def push(e):
            stack.append(e)
        def pop(n=1):
            r = []
            for _ in range(n):
                r.append(stack.pop() if stack else "<?>")
            r.reverse()
            return r
        def top_pop():
            return stack.pop() if stack else "<?>"
        def fmt(e):
            return str(e)
        def assign(target, value, op=""):
            self.w(indent, "%s %s%s" % (target, op, value))
        for i in ins:
            lab(i.offset)
            op = i.opname
            ln = i.positions.lineno if i.positions and i.positions.lineno else None
            if ln and ln != last_line:
                self.w(indent, "# L%s" % ln)
                last_line = ln
            if op in ("RESUME", "NOP", "EXTENDED_ARG", "CACHE", "NOT_TAKEN", "MAKE_CELL", "COPY_FREE_VARS",
                      "KW_NAMES", "LOAD_LOCALS", "RETURN_GENERATOR", "POP_ITER", "END_FOR", "END_SEND",
                      "CLEANUP_THROW", "POP_EXCEPT", "POP_BLOCK", "RERAISE", "PUSH_EXC_INFO", "CHECK_EXC_MATCH"):
                if op == "CHECK_EXC_MATCH":
                    push("isinstance(%s)" % fmt(top_pop()) if stack else "exc")
                elif op == "POP_TOP":
                    top_pop()
                continue
            if op == "POP_TOP":
                top_pop()
            elif op in ("LOAD_CONST", "RETURN_CONST"):
                push(_const(i.argval))
                if op == "RETURN_CONST":
                    self.w(indent, "return %s" % top_pop())
            elif op == "LOAD_SMALL_INT":
                push(str(i.arg if i.argval is None else i.argval))
            elif op == "LOAD_COMMON_CONSTANT":
                push(str(i.argval))
            elif op in ("LOAD_FAST", "LOAD_FAST_BORROW", "LOAD_NAME", "LOAD_DEREF", "LOAD_CLASSDEREF",
                        "LOAD_FROM_DICT_OR_GLOBALS", "LOAD_FROM_DICT_OR_DEREF"):
                push(str(i.argval))
            elif op in ("LOAD_FAST_LOAD_FAST", "LOAD_FAST_BORROW_LOAD_FAST_BORROW"):
                vals = i.argval if isinstance(i.argval, tuple) else (i.argval,)
                if isinstance(vals, tuple) and len(vals) == 2:
                    push(str(vals[0])); push(str(vals[1]))
                else:
                    push(str(vals))
            elif op == "LOAD_GLOBAL":
                if "NULL" in (i.argrepr or ""):
                    push("<NULL>")
                push(str(i.argval))
            elif op == "PUSH_NULL":
                push("<NULL>")
            elif op in ("LOAD_ATTR", "LOAD_SUPER_ATTR", "LOAD_SPECIAL"):
                obj = top_pop()
                nm = str(i.argval)
                if "NULL" in (i.argrepr or "") or "self" in (i.argrepr or ""):
                    push("<NULL>")
                if op == "LOAD_SUPER_ATTR":
                    push("%s.%s" % (obj, nm))
                elif op == "LOAD_SPECIAL":
                    push("%s.%s" % (obj, nm))
                else:
                    push("%s.%s" % (obj, nm))
            elif op == "LOAD_METHOD":
                obj = top_pop()
                push("<NULL>"); push("%s.%s" % (obj, i.argval))
            elif op in ("LOAD_FAST_AND_CLEAR",):
                push(str(i.argval))
            elif op == "STORE_FAST_LOAD_FAST":
                a, b = i.argval
                v = top_pop()
                assign(a, v)
                push(b)
            elif op == "STORE_FAST_STORE_FAST":
                a, b = i.argval
                v1 = top_pop(); v2 = top_pop()
                assign(a, v2); assign(b, v1)
            elif op in ("STORE_FAST", "STORE_NAME", "STORE_GLOBAL", "STORE_DEREF", "STORE_SLICE"):
                v = top_pop()
                assign(str(i.argval), v, "=")
            elif op in ("DELETE_FAST", "DELETE_NAME", "DELETE_GLOBAL", "DELETE_DEREF"):
                self.w(indent, "del %s" % i.argval)
            elif op in ("STORE_ATTR", "DELETE_ATTR"):
                obj = top_pop(); v = top_pop()
                if op == "STORE_ATTR":
                    self.w(indent, "%s.%s = %s" % (obj, i.argval, v))
                else:
                    self.w(indent, "del %s.%s" % (obj, i.argval))
            elif op == "STORE_SUBSCR":
                key = top_pop(); obj = top_pop(); v = top_pop()
                self.w(indent, "%s[%s] = %s" % (obj, key, v))
            elif op == "DELETE_SUBSCR":
                key = top_pop(); obj = top_pop()
                self.w(indent, "del %s[%s]" % (obj, key))
            elif op in ("BINARY_OP", "COMPARE_OP", "CONTAINS_OP", "IS_OP"):
                b = top_pop(); a = top_pop()
                sym = i.argrepr if op in ("BINARY_OP", "COMPARE_OP") else i.argrepr
                if op == "BINARY_OP" and not sym:
                    sym = str(i.argval)
                push("(%s %s %s)" % (a, sym, b))
            elif op in ("BINARY_SUBSCR",):
                k = top_pop(); c = top_pop()
                push("%s[%s]" % (c, k))
            elif op in ("UNARY_NOT", "UNARY_NEGATIVE", "UNARY_INVERT", "TO_BOOL"):
                a = top_pop()
                push("%s(%s)" % (op.replace("UNARY_", "").lower(), a))
            elif op in ("BUILD_TUPLE", "BUILD_LIST", "BUILD_SET"):
                n = i.arg or 0
                items = pop(n)
                o, c = {"BUILD_TUPLE": ("(", ")"), "BUILD_LIST": ("[", "]"), "BUILD_SET": ("{", "}")}[op]
                push(o + ", ".join(fmt(x) for x in items) + c)
            elif op == "BUILD_MAP":
                n = i.arg or 0
                pairs = pop(n * 2)
                push("{" + ", ".join("%s: %s" % (fmt(pairs[k]), fmt(pairs[k + 1])) for k in range(0, len(pairs) - 1, 2)) + "}")
            elif op == "BUILD_CONST_KEY_MAP":
                n = i.arg or 0
                keys = top_pop()
                vals = pop(n)
                push("{" + ", ".join("%s: %s" % (fmt(k), fmt(v)) for k, v in zip(keys, vals)) + "}")
            elif op == "BUILD_SLICE":
                n = i.arg or 2
                items = pop(n)
                push("slice(%s)" % ", ".join(fmt(x) for x in items))
            elif op == "BUILD_STRING":
                items = pop(i.arg or 0)
                push("f'" + "".join("{%s}" % fmt(x) for x in items) + "'")
            elif op in ("FORMAT_SIMPLE", "FORMAT_WITH_SPEC"):
                spec = ""
                if op == "FORMAT_WITH_SPEC":
                    spec = top_pop()
                v = top_pop()
                push("format(%s%s)" % (fmt(v), (", " + fmt(spec)) if spec else ""))
            elif op == "CONVERT_VALUE":
                v = top_pop()
                push("convert(%s, %r)" % (fmt(v), i.argrepr))
            elif op == "BUILD_TEMPLATE":
                v = top_pop()
                push("tstring(%s)" % fmt(v))
            elif op == "LIST_APPEND":
                v = top_pop()
                self.w(indent, "list_append(depth=%s, %s)" % (i.arg, fmt(v)))
            elif op == "SET_ADD":
                v = top_pop()
                self.w(indent, "set_add(depth=%s, %s)" % (i.arg, fmt(v)))
            elif op == "MAP_ADD":
                v = top_pop(); k = top_pop()
                self.w(indent, "map_add(depth=%s, %s: %s)" % (i.arg, fmt(k), fmt(v)))
            elif op in ("LIST_EXTEND", "SET_UPDATE", "DICT_UPDATE", "DICT_MERGE"):
                v = top_pop()
                self.w(indent, "%s(depth=%s, %s)" % (op.lower(), i.arg, fmt(v)))
            elif op in ("CALL", "CALL_KW", "CALL_FUNCTION_EX"):
                if op == "CALL":
                    n = i.arg or 0
                    args = pop(n)
                    callable_ = top_pop()
                    if stack and stack[-1] == "<NULL>":
                        stack.pop()
                    push("%s(%s)" % (fmt(callable_), ", ".join(fmt(a) for a in args)))
                elif op == "CALL_KW":
                    kw = top_pop()
                    n = i.arg or 0
                    names = []
                    if isinstance(kw, str) and kw.startswith("("):
                        try:
                            names = list(eval(kw))
                        except Exception:
                            names = []
                    vals = pop(n)
                    kwn = len(names)
                    pos = vals[:len(vals) - kwn] if kwn else vals
                    kwvals = vals[len(vals) - kwn:] if kwn else []
                    callable_ = top_pop()
                    if stack and stack[-1] == "<NULL>":
                        stack.pop()
                    argstr = [fmt(a) for a in pos] + ["%s=%s" % (nm, fmt(v)) for nm, v in zip(names, kwvals)]
                    push("%s(%s)" % (fmt(callable_), ", ".join(argstr)))
                else:
                    kwargs = top_pop(); args = top_pop(); callable_ = top_pop()
                    push("%s(*%s, **%s)" % (fmt(callable_), fmt(args), fmt(kwargs)))
            elif op == "LOAD_BUILD_CLASS":
                push("__build_class__")
            elif op in ("MAKE_FUNCTION",):
                code = top_pop()
                push("lambda_or_function(%s)" % code)
            elif op == "SET_FUNCTION_ATTRIBUTE":
                fn = top_pop(); attr = top_pop()
                push("setattr_fn(%s, %s)" % (fn, i.argrepr))
            elif op in ("IMPORT_NAME",):
                fromlist = top_pop(); level = top_pop()
                push("__import__(%r)" % i.argval)
            elif op == "IMPORT_FROM":
                mod = stack[-1] if stack else "<mod>"
                push("%s.%s" % (fmt(mod), i.argval))
            elif op in ("JUMP_FORWARD", "JUMP_BACKWARD", "JUMP_BACKWARD_NO_INTERRUPT", "JUMP"):
                self.w(indent, "goto L%s" % i.argval)
            elif op in ("POP_JUMP_IF_FALSE", "POP_JUMP_IF_TRUE", "POP_JUMP_IF_NONE", "POP_JUMP_IF_NOT_NONE", "POP_JUMP_FORWARD_IF_FALSE"):
                c = top_pop()
                neg = "NOT " if op.endswith("FALSE") else ""
                if op == "POP_JUMP_IF_FALSE":
                    self.w(indent, "if not (%s): goto L%s" % (fmt(c), i.argval))
                elif op == "POP_JUMP_IF_TRUE":
                    self.w(indent, "if %s: goto L%s" % (fmt(c), i.argval))
                elif op == "POP_JUMP_IF_NONE":
                    self.w(indent, "if %s is None: goto L%s" % (fmt(c), i.argval))
                elif op == "POP_JUMP_IF_NOT_NONE":
                    self.w(indent, "if %s is not None: goto L%s" % (fmt(c), i.argval))
                else:
                    self.w(indent, "if %s(%s): goto L%s" % (op, fmt(c), i.argval))
            elif op in ("FOR_ITER",):
                it = top_pop()
                push("<loop_item>")
                self.w(indent, "for ... in %s:  # goto L%s when exhausted" % (fmt(it), i.argval))
            elif op in ("GET_ITER", "GET_YIELD_FROM_ITER"):
                v = top_pop(); push("iter(%s)" % fmt(v))
            elif op in ("SEND",):
                v = top_pop(); push("yield_from(%s)" % fmt(v))
            elif op in ("YIELD_VALUE", "YIELD_FROM"):
                v = top_pop()
                self.w(indent, "yield %s" % fmt(v))
            elif op == "RETURN_VALUE":
                self.w(indent, "return %s" % top_pop())
            elif op in ("COPY", "SWAP"):
                n = i.arg or 1
                if op == "COPY":
                    if len(stack) >= n:
                        push(stack[-n])
                else:
                    if len(stack) >= n and n >= 2:
                        idx = -n
                        stack[idx], stack[-1] = stack[-1], stack[idx]
            elif op in ("BUILD_STRING",):
                pass
            elif op in ("LOAD_ASSERTION_ERROR",):
                push("AssertionError")
            elif op in ("RAISE_VARARGS",):
                n = i.arg or 0
                exc = top_pop() if n else "None"
                self.w(indent, "raise %s" % (fmt(exc) if n else ""))
            elif op in ("PUSH_NULL", "BEFORE_WITH", "WITH_EXCEPT_START", "BEFORE_ASYNC_WITH"):
                if op == "BEFORE_WITH":
                    ctx = top_pop(); push("__enter__(%s)" % fmt(ctx))
                elif op == "BEFORE_ASYNC_WITH":
                    ctx = top_pop(); push("__aenter__(%s)" % fmt(ctx))
                elif op == "WITH_EXCEPT_START":
                    push("__exit__()")
            elif op in ("SETUP_FINALLY", "SETUP_WITH", "SETUP_EXCEPT"):
                self.w(indent, "# %s -> L%s" % (op, i.argval))
            else:
                # fall back: print as comment
                self.w(indent, "# %s %s" % (op, (i.argrepr or "").replace("\n", " ")[:100]))
        self.w(indent, "")
        # nested code objects
        for c in co.co_consts:
            if isinstance(c, types.CodeType):
                self.lift(c, indent + 1)
        if indent == 0:
            pass


def process_file(src, dst):
    data = open(src, "rb").read()
    if data[:4] == PYC_MAGIC:
        data = data[16:]
    co = marshal.loads(data)
    with open(dst, "w", encoding="utf-8") as out:
        out.write("# PSEUDO-SOURCE (auto-lifted from CPython 3.14 bytecode; not guaranteed to compile)\n")
        out.write("# origin: %s\n\n" % src)
        Lifter(out).lift(co, 0, header=False)


def main():
    if len(sys.argv) < 3:
        raise SystemExit("usage: lift_pyc.py <input-dir-or-file> <output-dir>")
    src, dst = sys.argv[1], sys.argv[2]
    pairs = []
    if os.path.isdir(src):
        for dp, dn, fn in os.walk(src):
            for f in sorted(fn):
                if f.endswith(".pyc"):
                    p = os.path.join(dp, f)
                    rel = os.path.relpath(p, src)[:-4] + ".py.txt"
                    pairs.append((p, os.path.join(dst, rel)))
    else:
        pairs.append((src, os.path.join(dst, os.path.basename(src) + ".py.txt")))
    for p, q in pairs:
        os.makedirs(os.path.dirname(q), exist_ok=True)
        try:
            process_file(p, q)
            print("lifted", p, "->", q)
        except Exception as e:
            print("FAIL", p, e)


if __name__ == "__main__":
    main()
