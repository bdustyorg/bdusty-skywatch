"""Sim 4: hour-by-hour winter energy balance, 40.0 N (example site), vertical south-facing 2 W / 6 V panel.

Sources: DESIGN.md s3.6 (PSH assumptions), BQ24650 datasheet (I_AC = 25 mA typ while charging at
Qg_total 10 nC; 15 uA sleep drain), README s3 power budget, TPS63802 Fig 10-8 (PWM efficiency).
Everything else is marked [assumed] in ASSUMPTIONS below.
"""
import numpy as np, json
from common import *

LAT_DEG = 40.0                     # example site latitude [assumed]; set your own
LAT = np.radians(LAT_DEG)
ALT_KM = 1.9                       # example mountain-valley floor [assumed]
RHO_SNOW = 0.8                     # snow albedo [assumed]
HORIZON_DEG = 10.0                 # valley-wall horizon for the beam [assumed]
P_STC = 2.0
TEMP_GAIN = 1.10                   # cold cell (-10 C) power gain vs 25 C, -0.4 %/K [assumed]
FIXED_V = 0.92                     # BQ24650 fixed MPPSET 5.58 V vs true MPP of a cold 6 V panel [assumed]
LOWLIGHT = lambda g: np.clip(0.80 + 0.2 * np.log10(np.maximum(g, 1) / 10) / 2, 0.8, 1.0)  # rel. eff. at low G [assumed]
ETA_BUCK = 0.93                    # BQ24650 conduction/switching efficiency excluding I_AC [assumed]
I_AC = 25e-3                       # BQ24650 VCC supply current while charging (datasheet typ)
V_PV = 5.58
ETA_CHG_BAT = 0.95                 # LTO round-trip energy efficiency [assumed]
CELL_AH, CELL_VAVG = 1.3, 2.3      # LTO 18650 (DESIGN.md: ~1.3 Ah, 2.4 V nom); 2.3 V mean over 2.0-2.694 V [assumed]
WINDOW = 0.90                      # usable fraction between 2.0 V cutoff and 2.694 V CV [assumed]
COLD = {"-20C (typ LTO data, 80 %)": 0.80, "DESIGN.md 60 % derating": 0.60}

GNSS = {"no GNSS": 0.0, "4 fixes/day x 30 s": 3.8e-3, "4 fixes/day x 60 s": 7.6e-3, "hourly x 60 s": 45.6e-3}  # Wh/day at battery (README s3)
LOADS = {"6 mW": 6e-3, "8 mW": 8e-3}
EXTRA = {"as built": 0.0, "+ LDO for RAK (P1)": 0.7e-3, "forced PWM (MODE high)": 25e-3}


def clear_sky(doy, hours):
    I0 = 1361 * (1 + 0.033 * np.cos(2 * np.pi * doy / 365))
    dec = np.radians(23.45) * np.sin(2 * np.pi * (284 + doy) / 365)
    h = np.radians(15 * (hours - 12))
    cz = np.sin(LAT) * np.sin(dec) + np.cos(LAT) * np.cos(dec) * np.cos(h)
    cz = np.clip(cz, 0, 1)
    z = np.arccos(np.maximum(cz, 1e-6))
    am = 1 / (np.cos(z) + 0.50572 * (96.07995 - np.degrees(z)) ** -1.6364)
    a = 0.14
    dni = np.where(cz > 0.01, I0 * ((1 - a * ALT_KM) * 0.7 ** (am ** 0.678) + a * ALT_KM), 0)
    tb = dni / I0
    dhi = np.where(cz > 0.01, I0 * cz * np.clip(0.271 - 0.294 * tb, 0.02, None), 0)
    ghi = dni * cz + dhi
    cth = -np.sin(dec) * np.cos(LAT) + np.cos(dec) * np.sin(LAT) * np.cos(h)   # vertical, facing south
    elev = 90 - np.degrees(z)
    beam = np.where((elev > HORIZON_DEG) & (cth > 0), dni * cth, 0)
    poa = beam + dhi / 2 + RHO_SNOW * ghi / 2
    return poa, ghi, cz


def overcast(doy, hours, psh_on_panel):
    """All-diffuse day with the clear-day time shape, scaled to a daily PSH on the panel."""
    _, _, cz = clear_sky(doy, hours)
    shape = cz / max(cz.sum(), 1e-9)
    return shape * psh_on_panel * 1000            # hourly W/m^2 (1 h steps -> Wh/m^2)


def harvest_w(poa):
    p_panel = P_STC * poa / 1000 * TEMP_GAIN * FIXED_V * LOWLIGHT(poa)
    p_ac = I_AC * V_PV
    return np.maximum(0, p_panel * ETA_BUCK - p_ac), p_panel


def week(kind, start_doy=349):
    """Hourly POA for 7 days. kind: clear | poor | storm | mixed."""
    days = {"clear": ["c"] * 7, "poor": ["p"] * 7, "storm": ["s"] * 7, "mixed": ["c", "c", "s", "s", "s", "s", "p"],
            "dark_fortnight": ["s"] * 14}[kind]
    out = []
    for i, d in enumerate(days):
        hrs = np.arange(24) + 0.5
        if d == "c": poa = clear_sky(start_doy + i, hrs)[0]
        elif d == "p": poa = overcast(start_doy + i, hrs, 1.0)
        else: poa = overcast(start_doy + i, hrs, 0.3)
        out.append(poa)
    return np.concatenate(out)


def run(poa, cells, load_w, cold, soc0=1.0):
    cap = cells * CELL_AH * CELL_VAVG * WINDOW * cold
    e = soc0 * cap; soc = []; hv, _ = harvest_w(poa)
    deficit_h = 0
    for p in hv:
        e = min(cap, e + p * ETA_CHG_BAT - load_w)
        if e <= 0: e = 0; deficit_h += 1
        soc.append(e / cap)
    return np.array(soc), hv, cap, deficit_h


if __name__ == "__main__":
    plt = plot_style()
    hrs = np.arange(24) + 0.5
    poa_c = clear_sky(355, hrs)[0]
    res = dict(assumptions=dict(lat=LAT_DEG, alt_km=ALT_KM, rho=RHO_SNOW, horizon_deg=HORIZON_DEG, I_AC_mA=I_AC * 1e3,
                                cell_Wh_usable_minus20=CELL_AH * CELL_VAVG * WINDOW * 0.8),
               clear_day_psh_on_panel=float(poa_c.sum() / 1000),
               clear_day_harvest_Wh=float(harvest_w(poa_c)[0].sum()),
               poor_day_harvest_Wh=float(harvest_w(overcast(355, hrs, 1.0))[0].sum()),
               storm_day_harvest_Wh=float(harvest_w(overcast(355, hrs, 0.3))[0].sum()),
               storm_day_panel_Wh=float(harvest_w(overcast(355, hrs, 0.3))[1].sum()))
    # sensitivity: charger overhead
    for iac in (0.0, 5e-3, 15e-3, 25e-3):
        p = np.maximum(0, harvest_w(overcast(355, hrs, 0.3))[1] * ETA_BUCK - iac * V_PV)
        res[f"storm_day_harvest_Wh_IAC_{iac*1e3:.0f}mA"] = float(p.sum())
        p = np.maximum(0, harvest_w(overcast(355, hrs, 1.0))[1] * ETA_BUCK - iac * V_PV)
        res[f"poor_day_harvest_Wh_IAC_{iac*1e3:.0f}mA"] = float(p.sum())
    # autonomy (no sun, from full) per configuration
    aut = {}
    for cl, cf in COLD.items():
        for cells in (1, 2):
            for ln, lw in LOADS.items():
                for gn, gw in GNSS.items():
                    for xn, xw in EXTRA.items():
                        if xn != "as built" and gn not in ("4 fixes/day x 30 s", "hourly x 60 s"): continue
                        day = lw * 24 + gw + xw * 24
                        cap = cells * CELL_AH * CELL_VAVG * WINDOW * cf
                        aut[f"{cells} cell | {ln} | {gn} | {xn} | {cl}"] = dict(cells=cells, load=ln, gnss=gn, extra=xn, cold=cl,
                                                                               Wh_per_day=day, usable_Wh=cap, autonomy_days=cap / day)
    res["autonomy"] = aut
    # week simulations
    weeks = {}
    for wk in ("clear", "poor", "storm", "mixed", "dark_fortnight"):
        poa = week(wk)
        for cells in (1, 2):
            for gn in ("4 fixes/day x 30 s", "hourly x 60 s"):
                lw = 8e-3 + GNSS[gn] / 24
                soc, hv, cap, dh = run(poa, cells, lw, 0.8)
                weeks[f"{wk} | {cells} cell | 8 mW + {gn}"] = dict(min_soc=float(soc.min()), end_soc=float(soc[-1]), hours_dead=dh,
                                                                   harvest_Wh=float(hv.sum()), load_Wh=float(lw * len(poa)))
    res["weeks"] = weeks
    save_json("energy_results.json", res)
    # timeline data + plot (mixed week + dark fortnight)
    poa = np.concatenate([week("mixed"), week("dark_fortnight", 356)])
    tl = dict(hour=np.arange(len(poa)), poa_Wm2=poa, harvest_W=harvest_w(poa)[0], panel_W=harvest_w(poa)[1])
    fig, ax = plt.subplots(2, 1, figsize=(12, 6.5), sharex=True)
    ax[0].fill_between(tl["hour"] / 24, tl["panel_W"], color="#ffbb78", label="panel output at MPPSET (W)")
    ax[0].fill_between(tl["hour"] / 24, tl["harvest_W"], color="#ff7f0e", label="into battery after BQ24650 (25 mA I_AC overhead)")
    ax[0].set_ylabel("power (W)"); ax[0].legend(fontsize=8); ax[0].set_title(f"Winter: 2 clear, 4 storm, 1 poor day, then 14 storm days (vertical 2 W panel, {LAT_DEG:.1f}°N, snow ρ=0.8)")
    for cells, c in ((1, "#d62728"), (2, "#1f77b4")):
        for gn, ls in (("4 fixes/day x 30 s", "-"), ("hourly x 60 s", "--")):
            lw = 8e-3 + GNSS[gn] / 24
            soc, _, _, _ = run(poa, cells, lw, 0.8)
            tl[f"soc_{cells}cell_{gn}"] = soc
            ax[1].plot(tl["hour"] / 24, soc * 100, ls, color=c, label=f"{cells} LTO cell, 8 mW + GNSS {gn}")
    ax[1].set_ylabel("state of charge (%), −20 °C"); ax[1].set_xlabel("day"); ax[1].legend(fontsize=8); ax[1].set_ylim(0, 102)
    fig.tight_layout(); fig.savefig("fig_energy_timeline.png")
    save_json("energy_timeline.json", tl)
    # autonomy bar chart
    fig, ax = plt.subplots(figsize=(10, 4.6))
    keys = [k for k in aut if aut[k]["cold"].startswith("-20") and aut[k]["load"] == "8 mW" and aut[k]["gnss"] in ("4 fixes/day x 30 s", "hourly x 60 s")]
    lab = [f"{aut[k]['cells']}c, {aut[k]['gnss'].replace(' x ', '×')}, {aut[k]['extra']}" for k in keys]
    ax.barh(lab, [aut[k]["autonomy_days"] for k in keys], color=["#d62728" if aut[k]["cells"] == 1 else "#1f77b4" for k in keys])
    ax.set_xlabel("days of autonomy with no harvest (from full, −20 °C, 8 mW base)"); ax.set_title("Autonomy by configuration")
    for i, k in enumerate(keys): ax.text(aut[k]["autonomy_days"] + 0.2, i, f"{aut[k]['autonomy_days']:.1f}", va="center", fontsize=8)
    fig.tight_layout(); fig.savefig("fig_energy_autonomy.png")
    print(json.dumps({k: v for k, v in res.items() if k not in ("autonomy",)}, indent=1))
    for k, v in aut.items():
        if v["load"] == "8 mW" and v["cold"].startswith("-20"): print(k, round(v["autonomy_days"], 1))
