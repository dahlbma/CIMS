"""List the duplicated-barcode pairs in full detail for manual verification."""
import collections

import openpyxl

PATH = r"D:\chemreg\CIMS\import\KLARA_2026-11-24_1023.xlsx"

wb = openpyxl.load_workbook(PATH, read_only=True, data_only=True)
ws = wb[wb.sheetnames[0]]
rows = list(ws.iter_rows(values_only=True))
wb.close()

header = [str(h).strip() for h in rows[0]]
idx = {n: i for i, n in enumerate(header)}
data = rows[1:]

def v(r, name):
    c = r[idx[name]]
    return None if c is None or str(c).strip() == "" else str(c).strip()

by_barcode = collections.defaultdict(list)
for n, r in enumerate(data, start=2):  # Excel row number (1-based, header=1)
    b = v(r, "Streckkod")
    if b:
        by_barcode[b].append(n)

dups = {b: ns for b, ns in by_barcode.items() if len(ns) > 1}
print(f"duplicated barcodes: {len(dups)}")
for b, ns in sorted(dups.items()):
    print("=" * 72)
    print(f"barcode {b}  ->  Excel rows {ns}")
    recs = [rows[n - 1] for n in ns]
    # full-row identity check
    same = all(r == recs[0] for r in recs[1:])
    print("all 22 columns identical between the rows:", same)
    if not same:
        for h in header:
            vals = [repr(r[idx[h]]) for r in recs]
            if len(set(vals)) > 1:
                print(f"   DIFF {h}: {vals}")
    for n, r in zip(ns, recs):
        print(f"  row {n}: Produkt={v(r,'Produkt')!r} KLARA={v(r,'KLARA id')} "
              f"Typ={v(r,'Typ')!r} Mangd={v(r,'Mängd')!r} "
              f"Enhet={v(r,'Enhet')!r} Byggnad={v(r,'Byggnad')!r} Vaning={v(r,'Våning')!r} "
              f"Rum={v(r,'Rum')!r} Lagring={v(r,'Lagring')!r} Avdelning={v(r,'Avdelning')!r} "
              f"Kommentar={v(r,'Kommentar')!r} BästeFöre={v(r,'Bäst före')!r}")