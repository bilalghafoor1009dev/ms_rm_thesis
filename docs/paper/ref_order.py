"""Reference numbers in order of first appearance in the finished document.

build.js numbers citations in the order its code builds the text, which differs from the reading
order where tables and figures were moved to fix the column layout. This reads the first-pass
.docx, finds each citation in reading order (ranges such as [9]-[11] count every number inside),
and writes the cited keys in that order for a second pass (REF_ORDER=...).

    python docs/paper/ref_order.py first.docx cited_keys.json ref_order.json
    python docs/paper/ref_order.py --check final.docx      # numbers first appear as 1, 2, 3, ...
"""
import json
import re
import sys
import zipfile

CITE = re.compile(r"\[(\d+)\](?:\s*[–-]\s*\[(\d+)\])?")


def body_text(docx):
    xml = zipfile.ZipFile(docx).read("word/document.xml").decode("utf-8")
    paras = [re.sub(r"<[^>]+>", "", "".join(re.findall(r"<w:t[^>]*>[^<]*</w:t>", p)))
             for p in re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S)]
    end = max(i for i, t in enumerate(paras) if t.strip().lower().endswith("references"))
    return "\n".join(paras[:end])   # the text before the reference list


def first_appearance(docx):
    seen = []
    for m in CITE.finditer(body_text(docx)):
        a = int(m.group(1))
        b = int(m.group(2)) if m.group(2) else a
        for n in range(a, b + 1):
            if n not in seen:
                seen.append(n)
    return seen


def main():
    if sys.argv[1] == "--check":
        seen = first_appearance(sys.argv[2])
        ok = seen == list(range(1, len(seen) + 1))
        print(f"{len(seen)} references, first cited in order: {ok}")
        sys.exit(0 if ok else 1)
    docx, dump, out = sys.argv[1:4]
    keys = json.load(open(dump))
    seen = first_appearance(docx)
    order = [keys[n - 1] for n in seen if 0 < n <= len(keys)]
    missing = [k for k in keys if k not in order]
    if missing:
        sys.exit(f"cited keys not found in the text: {missing}")
    json.dump(order, open(out, "w"))
    moved = sum(1 for i, k in enumerate(order) if keys[i] != k)
    print(f"{len(order)} references; {moved} change number")


if __name__ == "__main__":
    main()
