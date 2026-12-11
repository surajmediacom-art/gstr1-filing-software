#!/usr/bin/env python3
"""GSTR-1 Filing Software — offline, Python standard library only.
Run:  python server.py   ->  http://localhost:8765
Data is stored in gstr1.db (SQLite) next to this file. Nothing leaves your PC.
"""
import csv, hashlib, io, json, os, re, sqlite3, sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "gstr1.db")
PORT = 8765
UPDATE_FILES = ["server.py", "static/index.html", "static/app.js", "static/style.css"]
def update_base():
    try:
        u = open(os.path.join(BASE, "update_url.txt"), encoding="utf-8").read().strip()
        return (u if u.endswith("/") else u + "/") if u else None
    except Exception:
        return None
def do_update():
    import urllib.request
    base = update_base()
    if not base: return {"ok": False, "error": "Update server configured nahi hai."}
    try:
        bak = os.path.join(BASE, "update_backup"); os.makedirs(bak, exist_ok=True)
        done = []
        for f in UPDATE_FILES:
            with urllib.request.urlopen(base + f, timeout=30) as r: data = r.read()
            dest = os.path.join(BASE, f)
            if os.path.exists(dest): open(os.path.join(bak, f.replace("/", "_")), "wb").write(open(dest, "rb").read())
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            open(dest, "wb").write(data); done.append(f)
        return {"ok": True, "updated": done, "msg": "Update ho gaya! Software band karke dobara chalaiye taaki naya version lage. Aapka data safe hai."}
    except Exception as e:
        return {"ok": False, "error": str(e)}
def update_check():
    import urllib.request
    base = update_base()
    if not base: return {"configured": False, "msg": "Update server abhi set nahi hua."}
    try:
        with urllib.request.urlopen(base + "version.json", timeout=15) as r: info = json.loads(r.read().decode("utf-8"))
        info["configured"] = True
        info["local"] = {f: (hashlib.sha256(open(os.path.join(BASE, f), "rb").read()).hexdigest()[:12] if os.path.exists(os.path.join(BASE, f)) else "") for f in UPDATE_FILES}
        return info
    except Exception as e:
        return {"configured": True, "error": str(e)}

STATES = {"01":"Jammu & Kashmir","02":"Himachal Pradesh","03":"Punjab","04":"Chandigarh","05":"Uttarakhand","06":"Haryana","07":"Delhi","08":"Rajasthan","09":"Uttar Pradesh","10":"Bihar","11":"Sikkim","12":"Arunachal Pradesh","13":"Nagaland","14":"Manipur","15":"Mizoram","16":"Tripura","17":"Meghalaya","18":"Assam","19":"West Bengal","20":"Jharkhand","21":"Odisha","22":"Chhattisgarh","23":"Madhya Pradesh","24":"Gujarat","25":"Daman & Diu","26":"Dadra & Nagar Haveli","27":"Maharashtra","28":"Andhra Pradesh","29":"Karnataka","30":"Goa","33":"Tamil Nadu","34":"Puducherry","36":"Telangana","37":"Andhra Pradesh","38":"Ladakh"}

def db():
    con = sqlite3.connect(DB); con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    return con

def init():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS profile(id INTEGER PRIMARY KEY CHECK(id=1),
      gstin TEXT,name TEXT,state_code TEXT,fy TEXT,period TEXT);
    INSERT OR IGNORE INTO profile VALUES(1,'','','27','2025-26','122025');
    CREATE TABLE IF NOT EXISTS invoices(id INTEGER PRIMARY KEY AUTOINCREMENT,
      kind TEXT DEFAULT 'INV', -- INV | CN | DN
      inum TEXT, idate TEXT, buyer_gstin TEXT, buyer_name TEXT, pos TEXT,
      inv_typ TEXT DEFAULT 'R', exp_typ TEXT DEFAULT '', rchrg TEXT DEFAULT 'N',
      hsn TEXT, qty REAL DEFAULT 1, uqc TEXT DEFAULT 'NOS', txval REAL,
      rate REAL, iamt REAL DEFAULT 0, camt REAL DEFAULT 0, samt REAL DEFAULT 0, csamt REAL DEFAULT 0,
      nilamt REAL DEFAULT 0, exptamt REAL DEFAULT 0, ngsamt REAL DEFAULT 0, other TEXT DEFAULT '');
    CREATE TABLE IF NOT EXISTS advances(id INTEGER PRIMARY KEY AUTOINCREMENT,
      typ TEXT, pos TEXT, rate REAL, amount REAL, iamt REAL DEFAULT 0, camt REAL DEFAULT 0, samt REAL DEFAULT 0, csamt REAL DEFAULT 0);
    """)
    con.commit(); con.close()

def rows(sql, args=()):
    con = db(); out = [dict(r) for r in con.execute(sql, args)]; con.close(); return out

def one(sql, args=()):
    r = rows(sql, args); return r[0] if r else None

def r2(x): return round(float(x or 0) + 1e-9, 2)

def tax_split(txval, rate, inter):
    t = r2(txval * rate / 100)
    if inter: return t, 0.0, 0.0
    return 0.0, r2(t/2), r2(t - t/2)

GSTIN_RE = re.compile(r'^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$')

def validate():
    errs = []; p = one("SELECT * FROM profile")
    if not GSTIN_RE.match(p["gstin"] or ""): errs.append("Profile GSTIN sahi format mein nahi hai (15 char, eg 27ABCDE1234F1Z5)")
    if not p["state_code"]: errs.append("Profile mein seller state select karein")
    seen = set()
    for inv in rows("SELECT * FROM invoices ORDER BY id"):
        tag = f"Invoice#{inv['id']} ({inv['inum'] or '?'})"
        if not inv["inum"]: errs.append(f"{tag}: Invoice number missing")
        if inv["inum"] in seen and inv["kind"]=="INV": errs.append(f"{tag}: Duplicate invoice number")
        seen.add(inv["inum"])
        if not inv["idate"]: errs.append(f"{tag}: Date missing")
        if inv["kind"]=="INV" and inv["buyer_gstin"] and not GSTIN_RE.match(inv["buyer_gstin"]):
            errs.append(f"{tag}: Buyer GSTIN invalid")
        if (inv["pos"] or "")[:2] != (inv["pos"] or "")[:2] or len(inv["pos"] or "")!=2:
            errs.append(f"{tag}: Place of Supply (POS) 2-digit state code hona chahiye")
        if inv["kind"]=="INV" and (inv["txval"] is None or float(inv["txval"])<0):
            errs.append(f"{tag}: Taxable value (>=0) daalein")
    return errs

def table_of(inv, seller_state):
    """GSTR-1 table classification."""
    if inv.get("exp_typ") in ("B2B","B2CL","B2CS","CDNR","CDNUR","NIL"): return inv["exp_typ"]
    if inv.get("exp_typ") == "EXP": return "EXP"
    inter = (inv["pos"] or "") != seller_state
    if inv["kind"] in ("CN","DN"): return "CDNR" if inv["buyer_gstin"] else "CDNUR"
    if inv["inv_typ"] in ("EXP","SEZWP","SEZWOP"): return "EXP"
    if inv["buyer_gstin"]: return "B2B"
    if inter and r2(inv["val"] if "val" in inv else (inv["txval"]+inv["iamt"]+inv["camt"]+inv["samt"]+inv["csamt"])) > 100000: return "B2CL"
    return "B2CS"

def item_det(inv):
    return {"txval": r2(inv["txval"]), "rt": float(inv["rate"] or 0), "iamt": r2(inv["iamt"]), "camt": r2(inv["camt"]), "samt": r2(inv["samt"]), "csamt": r2(inv["csamt"])}

def fmt_date(iso):
    if not iso or len(iso)<10: return iso or ""
    return f"{iso[8:10]}-{iso[5:7]}-{iso[:4]}"

def build_gstr1():
    p = one("SELECT * FROM profile"); seller = p["state_code"]
    invs = rows("SELECT * FROM invoices ORDER BY idate, inum")
    out = {"gstin": p["gstin"], "fp": p["period"], "gt": 0, "cur_gt": 0}
    b2b, b2cl, exp = {}, {}, {}
    b2cs = {}; cdnr, cdnur = {}, []; nil = {"nilamt":0.0,"ngsamt":0.0,"exptamt":0.0}
    hsn_map = {}; total_tx = 0.0
    for inv in invs:
        val = r2((inv["txval"] or 0) + (inv["iamt"] or 0) + (inv["camt"] or 0) + (inv["samt"] or 0) + (inv["csamt"] or 0))
        inv = {**inv, "val": val}; t = table_of(inv, seller)
        note_typ = "C" if inv["kind"]=="CN" else "D"
        if inv["kind"] == "INV":
            total_tx += inv["txval"] or 0
            if t == "NIL" and not (inv["nilamt"] or inv["exptamt"] or inv["ngsamt"]):
                nil["ngsamt"] = r2(nil["ngsamt"] + (inv["txval"] or 0))
            elif inv["nilamt"] or inv["exptamt"] or inv["ngsamt"]:
                nil["nilamt"] = r2(nil["nilamt"] + (inv["nilamt"] or 0)); nil["ngsamt"] = r2(nil["ngsamt"] + (inv["ngsamt"] or 0)); nil["exptamt"] = r2(nil["exptamt"] + (inv["exptamt"] or 0))
            else:
                key = (inv["hsn"] or "9983", inv["rate"])
                h = hsn_map.setdefault(key, {"hsn_sc": inv["hsn"] or "9983","desc": inv["other"] or "Services","uqc": inv["uqc"] or "NOS","qty":0,"txval":0.0,"iamt":0.0,"camt":0.0,"samt":0.0,"csamt":0.0,"rt": float(inv["rate"] or 0)})
                h["qty"] += inv["qty"] or 1; h["txval"] = r2(h["txval"] + (inv["txval"] or 0))
                for f in ("iamt","camt","samt","csamt"): h[f] = r2(h[f] + (inv[f] or 0))
        itm = {"num": 1, "itm_det": [item_det(inv)]}
        if t == "B2B":
            e = b2b.setdefault(inv["buyer_gstin"], {"ctin": inv["buyer_gstin"], "inv": []})
            e["inv"].append({"inum": inv["inum"], "idt": fmt_date(inv["idate"]), "val": val, "pos": inv["pos"], "rchrg": inv["rchrg"] or "N", "inv_typ": inv["inv_typ"] or "R", "itms": [itm]})
        elif t == "B2CL":
            e = b2cl.setdefault(inv["pos"], {"pos": inv["pos"], "inv": []})
            e["inv"].append({"inum": inv["inum"], "idt": fmt_date(inv["idate"]), "val": val, "rchrg": inv["rchrg"] or "N", "inv_typ": "OE", "itms": [itm]})
        elif t == "B2CS":
            key = (inv["pos"], inv["rate"], inv["rchrg"] or "N")
            e = b2cs.setdefault(key, {"typ": "OE", "pos": inv["pos"], "svalue": 0.0, "qt": 0, "rt": float(inv["rate"] or 0), "iamt":0.0,"camt":0.0,"samt":0.0,"csamt":0.0})
            e["svalue"] = r2(e["svalue"] + (inv["txval"] or 0)); e["qt"] += 1
            for f in ("iamt","camt","samt","csamt"): e[f] = r2(e[f] + (inv[f] or 0))
        elif t == "EXP":
            et = inv["exp_typ"] if inv["exp_typ"] in ("WPAY","SEZWP","SEZWOP") else ("SEZWP" if (inv["inv_typ"] or "").startswith("SEZ") else "WPAY")
            e = exp.setdefault(et, {"exp_typ": et, "inv": []})
            e["inv"].append({"inum": inv["inum"], "idt": fmt_date(inv["idate"]), "val": val, "pos": inv["pos"], "port": inv["other"] or "INNSA6", "rchrg": "N", "inv_typ": inv["inv_typ"] or "EXP", "itms": [itm]})
        elif t == "CDNR":
            e = cdnr.setdefault(inv["buyer_gstin"], {"ctin": inv["buyer_gstin"], "nt": []})
            e["nt"].append({"nt_num": inv["inum"], "nt_dt": fmt_date(inv["idate"]), "val": val, "p_sup": inv["pos"], "rchrg": inv["rchrg"] or "N", "typ": note_typ, "itms": [itm]})
        elif t == "CDNUR":
            cdnur.append({"nt_num": inv["inum"], "nt_dt": fmt_date(inv["idate"]), "val": val, "pos": inv["pos"], "rchrg": inv["rchrg"] or "N", "typ": note_typ, "inv_typ": "R", "itms": [itm]})
    if b2b: out["b2b"] = list(b2b.values())
    if b2cl: out["b2cl"] = list(b2cl.values())
    if b2cs: out["b2cs"] = list(b2cs.values())
    if exp: out["exp"] = list(exp.values())
    if cdnr: out["cdnr"] = list(cdnr.values())
    if cdnur: out["cdnur"] = cdnur
    if nil["nilamt"] or nil["ngsamt"] or nil["exptamt"]: out["nil"] = {"nt": [nil]}
    advs = rows("SELECT * FROM advances")
    if advs:
        at = [{"typ": "AT" if a["typ"]=="REC" else "TXPD", "pos": a["pos"], "svalue": r2(a["amount"]), "rt": float(a["rate"] or 0), "iamt": r2(a["iamt"]), "camt": r2(a["camt"]), "samt": r2(a["samt"]), "csamt": r2(a["csamt"])} for a in advs]
        out["at"] = at
    if hsn_map: out["hsn"] = {"data": [{**h, "num": i+1} for i, h in enumerate(hsn_map.values())]}
    out["gt"] = r2(total_tx); out["cur_gt"] = r2(total_tx)
    return out

def summary():
    p = one("SELECT * FROM profile"); seller = p["state_code"]
    s = {"count":0,"txval":0.0,"iamt":0.0,"camt":0.0,"samt":0.0,"csamt":0.0,"total":0.0,"by_table":{}}
    for inv in rows("SELECT * FROM invoices"):
        val = r2((inv["txval"] or 0)+(inv["iamt"] or 0)+(inv["camt"] or 0)+(inv["samt"] or 0)+(inv["csamt"] or 0))
        t = table_of({**inv,"val":val}, seller); sign = -1 if inv["kind"]=="CN" else 1
        s["count"] += 1
        for f in ("txval","iamt","camt","samt","csamt"): s[f] = r2(s[f] + sign*(inv[f] or 0))
        s["total"] = r2(s["total"] + sign*val)
        b = s["by_table"].setdefault(t, {"count":0,"txval":0.0,"tax":0.0})
        b["count"] += 1; b["txval"] = r2(b["txval"] + sign*(inv["txval"] or 0)); b["tax"] = r2(b["tax"] + sign*((inv["iamt"] or 0)+(inv["camt"] or 0)+(inv["samt"] or 0)+(inv["csamt"] or 0)))
    s["tax_total"] = r2(s["iamt"]+s["camt"]+s["samt"]+s["csamt"])
    return s

COLS = ["kind","inum","idate","buyer_gstin","buyer_name","pos","inv_typ","exp_typ","rchrg","hsn","qty","uqc","txval","rate","csamt","nilamt","ngsamt","exptamt","other"]

def import_csv(text):
    con = db(); n = 0; p = one("SELECT * FROM profile")
    for row in csv.DictReader(io.StringIO(text)):
        row = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
        def g(*keys, default=""):
            for k in keys:
                if row.get(k): return row[k]
            return default
        txv = float(g("txval","taxable_value","taxable","value", default="0") or 0)
        rate = float(g("rate","tax_rate","gst_rate", default="0") or 0)
        pos = g("pos","place_of_supply","pos_code", default=p["state_code"])
        inter = pos != p["state_code"]
        iamt, camt, samt = tax_split(txv, rate, inter)
        con.execute(f"INSERT INTO invoices({','.join(COLS)}) VALUES({','.join('?'*len(COLS))})",
            [g("kind","type",default="INV").upper() or "INV", g("inum","invoice_no","invoice_number"), g("idate","date","invoice_date"),
             g("buyer_gstin","gstin","buyerGSTIN").upper(), g("buyer_name","buyer","party_name"), pos,
             g("inv_typ","invoice_type",default="R") or "R", g("exp_typ","export_type"), g("rchrg","reverse_charge",default="N") or "N",
             g("hsn","hsn_sc","hsn_code"), float(g("qty","quantity",default="1") or 1), g("uqc",default="NOS") or "NOS",
             txv, rate, float(g("cess","csamt",default="0") or 0), float(g("nilamt",default="0") or 0), float(g("ngsamt",default="0") or 0),
             float(g("exptamt",default="0") or 0), g("other","desc","description")])
        # tax columns filled below via update
        rid = con.execute("SELECT last_insert_rowid()").fetchone()[0]
        con.execute("UPDATE invoices SET iamt=?,camt=?,samt=? WHERE id=?", (iamt,camt,samt,rid)); n += 1
    con.commit(); con.close(); return n

class H(SimpleHTTPRequestHandler):
    def end_headers(self):
        if self.path.endswith((".js",".html",".css")): self.send_header("Cache-Control","no-store")
        super().end_headers()
    def __init__(self, *a, **kw): super().__init__(*a, directory=os.path.join(BASE,"static"), **kw)
    def log_message(self, *a): pass
    def sendj(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def body(self):
        n = int(self.headers.get("Content-Length",0)); return json.loads(self.rfile.read(n) or b"{}") if n else {}
    def do_GET(self):
        u = urlparse(self.path); q = parse_qs(u.query)
        if u.path == "/api/state": return self.sendj({"profile": one("SELECT * FROM profile"), "states": STATES})
        if u.path == "/api/invoices": return self.sendj(rows("SELECT * FROM invoices ORDER BY idate DESC, id DESC"))
        if u.path == "/api/advances": return self.sendj(rows("SELECT * FROM advances"))
        if u.path == "/api/summary": return self.sendj(summary())
        if u.path == "/api/validate": return self.sendj({"errors": validate()})
        if u.path == "/api/gstr1": return self.sendj(build_gstr1())
        if u.path == "/api/update-check": return self.sendj(update_check())
        if u.path == "/api/export.csv":
            con = db(); cur = con.execute("SELECT * FROM invoices ORDER BY id"); cols = [d[0] for d in cur.description]
            buf = io.StringIO(); w = csv.writer(buf); w.writerow(cols)
            for r in cur: w.writerow([r[c] for c in cols])
            con.close(); b = buf.getvalue().encode()
            self.send_response(200); self.send_header("Content-Type","text/csv"); self.send_header("Content-Disposition","attachment; filename=invoices.csv"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b); return
        return super().do_GET()
    def do_POST(self):
        if self.path == "/api/update": return self.sendj(do_update())
        u = urlparse(self.path)
        try:
            if u.path == "/api/profile":
                d = self.body(); con = db()
                con.execute("UPDATE profile SET gstin=?,name=?,state_code=?,fy=?,period=? WHERE id=1", (d.get("gstin","").upper(), d.get("name",""), d.get("state_code",""), d.get("fy",""), d.get("period",""))); con.commit(); con.close(); return self.sendj({"ok":True})
            if u.path == "/api/invoices":
                d = self.body(); con = db()
                p = one("SELECT * FROM profile")
                inter = (d.get("pos") or "") != p["state_code"]
                iamt, camt, samt = tax_split(d.get("txval",0), d.get("rate",0), inter)
                d["iamt"], d["camt"], d["samt"] = iamt, camt, samt
                cols2 = COLS + ["iamt","camt","samt"]
                vals = [d.get(c) for c in cols2]
                if d.get("id"):
                    con.execute(f"UPDATE invoices SET {','.join(c+'=?' for c in cols2)} WHERE id=?", vals+[d["id"]])
                else:
                    con.execute(f"INSERT INTO invoices({','.join(cols2)}) VALUES({','.join('?'*len(cols2))})", vals)
                con.commit(); con.close(); return self.sendj({"ok":True})
            if u.path == "/api/advances":
                d = self.body(); con = db()
                con.execute("INSERT INTO advances(typ,pos,rate,amount,iamt,camt,samt,csamt) VALUES(?,?,?,?,?,?,?,?)",
                    (d.get("typ"),d.get("pos"),d.get("rate"),d.get("amount"),d.get("iamt",0),d.get("camt",0),d.get("samt",0),d.get("csamt",0))); con.commit(); con.close(); return self.sendj({"ok":True})
            if u.path == "/api/import":
                n = import_csv(self.body().get("csv","")); return self.sendj({"ok":True,"imported":n})
            if u.path == "/api/delete":
                d = self.body(); table = "invoices" if d.get("table")!="advances" else "advances"
                con = db(); con.execute(f"DELETE FROM {table} WHERE id=?", (d.get("id"),)); con.commit(); con.close(); return self.sendj({"ok":True})
        except Exception as e: return self.sendj({"error": str(e)}, 400)
        return self.sendj({"error":"not found"}, 404)

if __name__ == "__main__":
    init()
    print(f"\n  GSTR-1 Filing Software chal raha hai:  http://localhost:{PORT}\n  Band karne ke liye Ctrl+C dabayein.\n")
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
