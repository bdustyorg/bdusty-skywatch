"""Mesh-convergence slope chart (lambda/30 vs lambda/45) for the LoRa configurations + GNSS ref."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import postproc as p
import matplotlib.pyplot as plt
import numpy as np
pairs = [("pole per CAD (into PML)", "L_base", "L_conv_fine", "k"), ("finite pole", "L_polefinite", "Lc_polefinite_fine", "tab:gray"),
         ("no pole", "L_nopole", "Lc_nopole_fine", "tab:cyan"), ("pole flush (proposal 1)", "L_poletop160", "L_poletop160_fine", "tab:green"),
         ("end-fed 1/2-wave", "L_efhw", "L_efhw_fine", "tab:red")]
fig, axs = plt.subplots(1, 3, figsize=(15, 4.8))
rows = []
for lab, a, b, c in pairs:
    ma, mb = p.lora_metrics(a)[0], p.lora_metrics(b)[0]
    axs[0].plot([0, 1], [ma["horizon_mean_dbi"], mb["horizon_mean_dbi"]], "o-", color=c, label=lab)
    axs[1].plot([0, 1], [ma["horizon_min_dbi"], mb["horizon_min_dbi"]], "v--", color=c, label=lab)
    for m, mesh in ((ma, "lambda/30"), (mb, "lambda/45+lambda/2 air")):
        rows.append(dict(config=lab, case=m["name"], mesh=mesh, ncells_M=m["ncells_M"], horizon_mean_dbi=m["horizon_mean_dbi"],
                         horizon_min_dbi=m["horizon_min_dbi"], s11_915_db=m["s11_915_db"], s21_915_db=m.get("whip_to_gnss_s21_915_db")))
for ax, t in ((axs[0], "Horizon gain, azimuth mean (dBi)"), (axs[1], "Horizon gain, worst azimuth (dBi)")):
    ax.set_xticks([0, 1]); ax.set_xticklabels(["lambda/30 max cell\n(1.2-1.7 M cells)", "lambda/45 + lambda/2 air\n(2.8-5.8 M cells)"])
    ax.set_xlim(-0.3, 1.3); ax.set_ylabel("realized gain (dBi), 902-928 MHz avg"); ax.set_title(t)
axs[0].legend(fontsize=7)
g = [p.gnss_metrics(n)[0] for n in ("g_ref", "g_ref_fine")]
x = [0.5, 0.4]
axs[2].plot(x, [m["f_rhcp_peak_MHz"] for m in g], "ko-", label="zenith RHCP peak (resonance)")
axs[2].plot(x, [m["f_ar_min_MHz"] for m in g], "bs-", label="AR minimum")
axs[2].axhline(1575.42, color="k", ls=":", lw=0.7)
axs[2].invert_xaxis(); axs[2].set_xlabel("cell size in the patch (mm)"); axs[2].set_ylabel("frequency (MHz)")
axs[2].set_title("GNSS reference patch mesh check"); axs[2].legend(fontsize=8)
for m, xx in zip(g, x):
    rows.append(dict(config="GNSS reference patch", case=m["name"], mesh=f"{xx} mm", ncells_M=m["ncells_M"], f_rhcp_peak_MHz=m["f_rhcp_peak_MHz"],
                     f_ar_min_MHz=m["f_ar_min_MHz"], zen_rhcp_1575_dbic=m["zen_rhcp_1575_dbic"]))
fig.suptitle("Mesh convergence: relative effects (pole, flush pole) hold; absolute mean moves +0.5..0.9 dB; end-fed is not converged")
fig.tight_layout(); fig.savefig(os.path.join(p.PLOTS, "convergence.png"))
keys = sorted({k for r in rows for k in r}, key=lambda k: list(rows[0].keys()).index(k) if k in rows[0] else 99)
import csv
with open(os.path.join(p.DATA, "convergence.csv"), "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=keys); w.writeheader(); w.writerows(rows)
