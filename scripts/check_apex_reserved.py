"""Fail if an Apex variable is named with a reserved word (prettier's parser accepts these; the org compiler doesn't).

Found on the first real deploy: `Object blob = ...` -> "Identifier name is reserved: blob".
"""
import glob, re, sys

RESERVED = set("""abstract activate and any array as asc autonomous begin bigdecimal blob break bulk by byte case cast
catch char class collect commit const continue convertcurrency decimal default delete desc do else end enum exception
exit export extends final finally float for from future global goto group having hint if implements import in inner
insert instanceof interface into int join like limit list long loop map merge new not nulls number object of on or
outer override package parallel pragma private protected public retrieve return returning rollback savepoint search
select set short sort stat static super switch synchronized system testmethod then this throw tolabel transaction
trigger try type undelete update upsert using virtual webservice when where while""".split())
DECL = re.compile(r"\b[A-Z][\w<>,\.\s]*?\s+([A-Za-z_]\w*)\s*(=|;|,|\)|:)")

bad = []
for path in glob.glob("force-app/**/*.cls", recursive=True):
    for n, line in enumerate(open(path), 1):
        code = re.sub(r"'(?:\\.|[^'])*'", "''", line.split("//")[0])
        for m in DECL.finditer(code):
            if m.group(1).lower() in RESERVED:
                bad.append(f"{path}:{n}: reserved identifier '{m.group(1)}'")
print("\n".join(bad) or "apex identifiers: ok")
sys.exit(1 if bad else 0)
