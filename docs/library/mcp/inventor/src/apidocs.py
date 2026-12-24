"""Search of the Inventor API object model with real signatures. Needs no running Inventor.

Inputs: RxInventor.tlb (signatures, enum values) and Autodesk.Inventor.Interop.xml (one-line summaries), both from
the installed Inventor. The index is built once (some seconds) and cached in the server's home folder.
"""

import difflib
import glob
import gzip
import json
import os
import re
from functools import lru_cache

from .safety import ToolError, home, load_blocklist

_VT = {0: "", 2: "short", 3: "long", 4: "float", 5: "double", 6: "currency", 7: "date", 8: "str", 9: "object", 10: "error",
       11: "bool", 12: "variant", 13: "unknown", 16: "byte", 17: "byte", 18: "ushort", 19: "ulong", 20: "int64",
       22: "int", 23: "uint", 24: "", 25: "hresult"}


def _bin() -> str:
    env = os.environ.get("INVENTOR_BIN")
    if env:
        return env
    found = sorted(glob.glob(r"C:\Program Files\Autodesk\Inventor 20*\Bin\RxInventor.tlb"))
    if not found:
        raise ToolError("not_found", "RxInventor.tlb not found. Set INVENTOR_BIN to Inventor's Bin folder.")
    return os.path.dirname(found[-1])


def _type(ti, t) -> str:
    if isinstance(t, tuple):
        if t[0] == 26:
            return _type(ti, t[1])
        if t[0] == 27:
            return _type(ti, t[1]) + "[]"
        if t[0] == 28:
            return _type(ti, t[1]) + "[]"
        if t[0] == 29:
            try:
                return ti.GetRefTypeInfo(t[1]).GetDocumentation(-1)[0].lstrip("_")
            except Exception:
                return "object"
        return _type(ti, t[0])
    return _VT.get(t, f"vt{t}")


def _summaries(path: str) -> dict:
    out = {}
    if not os.path.exists(path):
        return out
    pat = re.compile(r'<member name="[MPTF]:Inventor\.([\w.]+)[^"]*">\s*<summary>(.*?)</summary>', re.S)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    for name, s in pat.findall(text):
        s = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).strip()
        if s and name not in out:
            out[name] = s[:220]
    return out


def build(bin_dir: str) -> dict:
    import pythoncom

    lib = pythoncom.LoadTypeLib(os.path.join(bin_dir, "RxInventor.tlb"))
    docs = _summaries(os.path.join(bin_dir, "Autodesk.Inventor.Interop.xml"))
    types, enums = {}, {}
    for i in range(lib.GetTypeInfoCount()):
        ti = lib.GetTypeInfo(i)
        name = lib.GetDocumentation(i)[0]
        if name.startswith("IRx"):  # internal twins of the public types
            continue
        attr = ti.GetTypeAttr()
        if attr.typekind == pythoncom.TKIND_ENUM:
            vals = {}
            for v in range(attr.cVars):
                d = ti.GetVarDesc(v)
                vals[ti.GetNames(d.memid)[0]] = d.value
            enums[name] = vals
            continue
        if attr.typekind not in (pythoncom.TKIND_DISPATCH, pythoncom.TKIND_INTERFACE):
            continue
        mem = types.setdefault(name.lstrip("_"), {})
        for k in range(attr.cFuncs):
            try:
                fd = ti.GetFuncDesc(k)
                names = ti.GetNames(fd.memid)
            except Exception:
                continue
            m = names[0]
            if fd.wFuncFlags & 1 and m in ("QueryInterface", "AddRef", "Release", "GetTypeInfoCount", "GetTypeInfo", "GetIDsOfNames", "Invoke"):
                continue
            args, ret = [], _type(ti, fd.rettype)
            n_opt = 0
            for j, a in enumerate(fd.args):
                an = names[j + 1] if j + 1 < len(names) else f"a{j}"
                fl = a[1]
                t = _type(ti, a[0])
                if fl & 8:  # return value passed as last argument
                    ret = t
                    continue
                opt = bool(fl & 16)
                n_opt += opt
                args.append(("out " if fl & 2 and not fl & 1 else "") + f"{an}: {t}" + ("?" if opt else ""))
            kind = {1: "method", 2: "get", 4: "put", 8: "put"}.get(fd.invkind, "?")
            old = mem.get(m)
            if kind == "put":
                if old:
                    old["rw"] = True
                else:
                    mem[m] = {"k": "put", "a": args, "r": ""}
                continue
            e = {"k": kind, "a": args, "r": ret}
            if old and (old["k"] == "put" or old.get("rw")):
                e["rw"] = True
            d = docs.get(f"{name.lstrip('_')}.{m}") or docs.get(f"{name}.{m}")
            if d:
                e["d"] = d
            mem[m] = e
    return {"types": types, "enums": enums, "tdocs": {t: docs[t] for t in types if t in docs}}


@lru_cache(maxsize=1)
def index() -> dict:
    b = _bin()
    tlb = os.path.join(b, "RxInventor.tlb")
    cache = os.path.join(home(), f"api_{int(os.path.getmtime(tlb))}_{os.path.getsize(tlb)}_2.json.gz")
    if os.path.exists(cache):
        with gzip.open(cache, "rt", encoding="utf-8") as f:
            return json.load(f)
    ix = build(b)
    with gzip.open(cache, "wt", encoding="utf-8") as f:
        json.dump(ix, f)
    return ix


def sig(tname: str, m: str, e: dict, doc: bool = True) -> str:
    if e["k"] == "method":
        s = f"{tname}.{m}({', '.join(e['a'])})" + (f" -> {e['r']}" if e["r"] and e["r"] != "hresult" else "")
    else:
        idx = f"({', '.join(e['a'])})" if e["a"] else ""
        s = f"{tname}.{m}{idx}: {e['r']}" + (" [get/set]" if e.get("rw") else " [get]" if e["k"] == "get" else " [set]")
    return s + (f"  # {e['d']}" if doc and e.get("d") else "")


def _flag(line: str, m: str, bad: set) -> str:
    return f"BLOCKED {line}" if m.lower() in bad else line


def search(query: str, max_count: int = 15, doc: bool = True) -> str:
    """'Type.Member', 'Type' (all members, short), an enum name or value name, a number, or words."""
    ix = index()
    types, enums = ix["types"], ix["enums"]
    bad = {e["name"].lower() for e in load_blocklist()}
    q = query.strip()
    low = {t.lower(): t for t in types}
    elow = {t.lower(): t for t in enums}
    if "." in q and " " not in q:
        t, m = q.rsplit(".", 1)
        t = low.get(t.split(".")[-1].lower())
        if t:
            hit = [k for k in types[t] if k.lower() == m.lower()]
            if hit:
                e = types[t][hit[0]]
                out = [_flag(sig(t, hit[0], e, doc), hit[0], bad)]
                for en in sorted({w for w in re.findall(r"\w+Enum", " ".join(e["a"]) + e["r"])}):
                    if en in enums:
                        out.append(f"  {en}: " + ", ".join(f"{k}={v}" for k, v in list(enums[en].items())[:40]))
                return "\n".join(out)
            near = difflib.get_close_matches(m, types[t], 5, 0.5)
            return f"{t} has no member {m}. Near: {', '.join(near) or 'none'}"
    if q.lower() in low:
        t = low[q.lower()]
        head = f"{t}: {ix['tdocs'].get(t, '')}".rstrip(": ")
        props = [k + ("*" if e.get("rw") else "") for k, e in types[t].items() if e["k"] != "method"]
        meth = [sig(t, k, e, False)[len(t) + 1:] for k, e in types[t].items() if e["k"] == "method"]
        return f"{head}\nproperties (* = can be set): {', '.join(props)}\nmethods:\n  " + "\n  ".join(meth)
    if q.lower() in elow:
        t = elow[q.lower()]
        return f"{t}: " + ", ".join(f"{k}={v}" for k, v in enums[t].items())
    if re.fullmatch(r"-?\d+", q):
        hits = [f"{e}.{k}={v}" for e, vs in enums.items() for k, v in vs.items() if v == int(q)]
        return "\n".join(hits[:max_count]) or f"no enum value {q}"
    words = [w.lower() for w in re.findall(r"\w+", q)]
    scored = []
    for e, vs in enums.items():
        for k, v in vs.items():
            n = f"{e}.{k}".lower()
            if all(w in n for w in words):
                scored.append((len(n) - (60 if k.lower() == words[0] else 0), f"{e}.{k} = {v}"))
    for t, ms in types.items():
        for k, e in ms.items():
            n = f"{t}.{k}".lower()
            in_name = sum(w in n for w in words)
            if in_name == len(words):
                scored.append((len(n) - 20, _flag(sig(t, k, e, doc), k, bad)))
            elif in_name and all(w in n or w in e.get("d", "").lower() for w in words):
                scored.append((200 + len(n) - 40 * in_name, _flag(sig(t, k, e, doc), k, bad)))
    scored.sort(key=lambda s: s[0])
    if not scored:
        return f"nothing matches '{query}'"
    more = f"\n({len(scored) - max_count} more; narrow the words)" if len(scored) > max_count else ""
    return "\n".join(s for _, s in scored[:max_count]) + more


@lru_cache(maxsize=1)
def _members() -> dict:
    out: dict = {}
    for t, ms in index()["types"].items():
        for m in ms:
            out.setdefault(m, []).append(t)
    return out


def hints(code_line: str, limit: int = 4) -> list[str]:
    """Signatures for the API members named on a failing line, or near names for unknown members."""
    ix, mem = index(), _members()
    out = []
    for m in dict.fromkeys(re.findall(r"\.([A-Z]\w+)", code_line)):
        if m in ("Item", "Count"):
            continue
        ts = mem.get(m)
        if ts:
            meth = [t for t in ts if ix["types"][t][m]["k"] == "method"]
            if meth:
                # the type is unknown here: prefer collections named in the line
                meth.sort(key=lambda t: (t.lower() not in code_line.lower(), len(t)))
                out += [sig(t, m, ix["types"][t][m], False) for t in meth[:2]]
        else:
            near = difflib.get_close_matches(m, mem, 3, 0.7)
            out.append(f"no API member is called {m}" + (f"; near: {', '.join(f'{mem[n][0]}.{n}' for n in near)}" if near else ""))
    return out[:limit]
