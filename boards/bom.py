#!/usr/bin/env python3
"""Build BOM CSVs and the simulator's boards.json from each board's circuit.json.

Run on the host (it only reads JSON; no tscircuit runtime needed):
    python3 -I boards/bom.py
after `tsci-box build` of hub/ and node/. Writes
    hub/dist/hub_bom.csv, node/dist/node_bom.csv
    ../sim/boards/boards.json  (+ copies the PCB/schematic SVGs there)

Value column: resistance/capacitance/inductance or MPN. LCSC = first supplier
part number (tscircuit's parts engine picks generic passives; ICs/connectors
carry the LCSC number from `tsci import`).
"""
import csv, json, os, shutil, sys
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
SIM = os.path.join(os.path.dirname(HERE), "sim", "boards")

# Human descriptions for the non-generic parts (keyed by MPN prefix).
DESC = {
    "SC1633": "Raspberry Pi Pico 2 W module (RP2350 + CYW43439), SMT by castellations",
    "E22-900M22S": "Ebyte SX1262 LoRa module 850-930 MHz, +22 dBm, IPEX on module",
    "TA1090EC": "Tai-Saw 1090 MHz SAW filter, 30 MHz BW, 3.8x3.8 mm",
    "QPL9547": "Qorvo QPL9547 ultra-low-noise LNA (0.38 dB NF @0.9 GHz), DFN-8 2x2",
    "AD8313": "ADI AD8313 0.1-2.5 GHz 70 dB log detector, MSOP-8",
    "TLV3501": "TI TLV3501 4.5 ns push-pull comparator, SOT-23-6",
    "TPS7A2033": "TI TPS7A20 3.3 V 300 mA low-noise LDO, SOT-23-5",
    "TPS7A2030": "TI TPS7A20 3.0 V low-noise LDO (mic/op-amp rail VA), SOT-23-5",
    "BWSMA-KE-P001": "Edge-launch SMA jack (offset pin)",
    "LQG18HN18N": "Murata 18 nH 0603 RF inductor (LNA bias choke)",
    "BLM18PG221": "Murata 220R@100MHz 1.4 A ferrite bead 0603",
    "RAK3172": "RAKwireless RAK3172-T (STM32WLE5CC + SX1262, TCXO), no-IPEX/RF-pad variant, US915",
    "IM73A135": "Infineon IM73A135 analog MEMS mic, 73 dB SNR, bottom port",
    "TLV9002": "TI TLV9002 dual 1 MHz RRIO op-amp, VSSOP-8",
    "TPS63802": "TI TPS63802 2 A buck-boost, 11 uA Iq, VSON-10",
    "BQ24650": "TI BQ24650 synchronous buck solar MPPT charger, VQFN-16",
    "AO3400A": "N-MOSFET 30 V SOT-23 (charger power stage)",
    "AO3401A": "P-MOSFET 30 V SOT-23 (load switches)",
    "SI2333CDS": "P-MOSFET 12 V, 59 mOhm @ -1.8 V (battery reverse-polarity)",
    "2N7002K": "N-MOSFET 60 V SOT-23",
    "SS14": "1 A 40 V Schottky (panel reverse/backfeed)",
    "BAT54W": "Schottky, BQ24650 bootstrap",
    "TMP102": "TI TMP102 I2C temperature sensor, SOT-563",
    "U.FL-R-SMT": "Hirose U.FL receptacle",
    "WPN201612HR47": "0.47 uH 3.4 A power inductor 0806 (TPS63802)",
    "CKCS5040-10uH": "10 uH 2.1 A shielded inductor 5x5 (BQ24650)",
    "B2B-PH-K-S": "JST PH 2-pin vertical header",
    "ATGM336H": "ZHONGKEWEI ATGM336H-5N31 GPS+BDS GNSS module (AT6558), 10.1x9.7 mm, UART + 1PPS",
    "AT2659": "ZHONGKEWEI AT2659S GNSS L1 LNA, 20 dB / NF 0.8 dB, SOT-23-6",
    "LQG15HS": "Murata 0402 RF inductor (GNSS LNA input match)",
    "GRM1555C1H": "Murata 0402 C0G capacitor (GNSS RF path / LNA bypass)",
}


def describe(mpn):
    for k, v in DESC.items():
        if mpn and mpn.upper().startswith(k.upper()):
            return v
    return ""


def bom_rows(board):
    cj = os.path.join(HERE, board, "dist", "index", "circuit.json")
    d = json.load(open(cj))
    dnp = {e["source_component_id"] for e in d
           if e["type"] == "pcb_component" and e.get("do_not_place")}
    fp = {}
    for e in d:
        if e["type"] == "cad_component" and e.get("footprinter_string"):
            fp[e["source_component_id"]] = e["footprinter_string"]
    groups = OrderedDict()
    for e in d:
        if e["type"] != "source_component":
            continue
        ft = e.get("ftype", "")
        if ft == "simple_resistor":
            val = e.get("display_resistance") or str(e.get("resistance"))
        elif ft == "simple_capacitor":
            val = e.get("display_capacitance") or str(e.get("capacitance"))
        elif ft == "simple_inductor":
            val = e.get("display_inductance") or str(e.get("inductance"))
        elif ft == "simple_pin_header":
            val = f"pin header 1x{e.get('pin_count')} 2.54 mm"
        elif e["name"].startswith("SH") and ft == "simple_chip":
            val = "shield land strip (copper only, not a part)"
        else:
            val = ""
        mpn = e.get("manufacturer_part_number") or ""
        spn = (e.get("supplier_part_numbers") or {}).get("jlcpcb") or []
        lcsc = spn[0] if spn else ""
        is_dnp = e["source_component_id"] in dnp or val == "DNP"
        key = (ft, val, mpn, lcsc, is_dnp)
        g = groups.setdefault(key, {"refs": [], "ftype": ft, "value": val,
                                    "mpn": mpn, "lcsc": lcsc, "dnp": is_dnp,
                                    "description": describe(mpn)})
        g["refs"].append(e["name"])
    rows = []
    for g in groups.values():
        rows.append({
            "board": board,
            "refs": " ".join(sorted(g["refs"], key=lambda r: (r.rstrip("0123456789"), int("0" + "".join(c for c in r if c.isdigit()))))),
            "qty": len(g["refs"]),
            "value": g["value"],
            "mpn": g["mpn"],
            "lcsc": g["lcsc"],
            "dnp": g["dnp"],
            "type": g["ftype"].replace("simple_", ""),
            "description": g["description"],
        })
    rows.sort(key=lambda r: (r["dnp"], r["refs"]))
    return rows


def main():
    os.makedirs(SIM, exist_ok=True)
    out = {"generated_from": "tscircuit circuit.json via boards/bom.py", "boards": {}}
    for board in ("hub", "node"):
        rows = bom_rows(board)
        path = os.path.join(HERE, board, "dist", f"{board}_bom.csv")
        with open(path, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
        out["boards"][board] = rows
        for kind in ("pcb", "schematic"):
            src = os.path.join(HERE, board, "dist", f"{board}-{kind}.svg")
            if os.path.exists(src):
                shutil.copyfile(src, os.path.join(SIM, f"{board}-{kind}.svg"))
        print(f"{board}: {len(rows)} BOM lines, {sum(r['qty'] for r in rows)} parts -> {path}")
    with open(os.path.join(SIM, "boards.json"), "w") as f:
        json.dump(out, f, indent=1)
    print("wrote", os.path.join(SIM, "boards.json"))


if __name__ == "__main__":
    sys.exit(main())
