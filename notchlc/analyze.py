import lief, sys, re
path = sys.argv[1]
fat = lief.MachO.parse(path)
bins = list(fat)
print("arches:", [str(b.header.cpu_type) for b in bins])
b = [x for x in bins if "ARM64" in str(x.header.cpu_type)][0]
print("\n== exported symbols ==")
for s in b.exported_symbols:
    print(" ", s.name)
print("\n== symbols mentioning NotchLC / encode / Codec (non-exported, from symtab) ==")
names = sorted({s.name for s in b.symbols})
pat = re.compile(r"NotchLC(Frame|Processor|Metal|Encoder|Codec)|encodeNotchLC|CodecRegistry|createCodec|Codec4|Encoder|Decoder", re.I)
hits = [n for n in names if pat.search(n) and "nlohmann" not in n and "function6" not in n and "__ZTI" not in n and "__ZTS" not in n]
print(len(hits), "hits")
for n in hits[:200]:
    print(" ", n)
# ObjC metadata
print("\n== ObjC classes & methods ==")
try:
    md = b.objc_metadata
    for c in md.classes:
        print("class", c.name, "super:", c.super_class.name if c.super_class else None)
        for m in c.methods:
            print("   ", "-" if not m.is_instance else "-", m.name, "   |", m.mangled_type)
        for iv in c.ivars:
            print("    ivar", iv.name, iv.mangled_type)
except Exception as e:
    print("objc metadata error:", e)
