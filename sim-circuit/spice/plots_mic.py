"""Plots for the mic chain (reads micchain_curves.json / micchain_results.json / ripple_*.json)."""
import numpy as np, json
from common import *
import ripple as R

plt = plot_style()
C = json.load(open("micchain_curves.json")); M = json.load(open("micchain_results.json"))
fig, ax = plt.subplots(1, 2, figsize=(12, 4.3))
for k, c, lab in [("baseline", "#d62728", "as built (820 pF / 47 nF)"), ("drone_band", "#2ca02c", "P6 drone band (150 pF / 15 nF)"),
                  ("mic_load_27k", "#1f77b4", "P4 27k/270k/1 µF (mic load ≥ 25 kΩ)")]:
    f = np.array(C[k]["f"]); ax[0].semilogx(f, np.array(C[k]["gain_db"]) + 38, color=c, label=lab)
    ax[1].semilogx(f, C[k]["group_delay_us"], color=c, label=lab)
ax[0].set_xlim(5, 20000); ax[0].set_ylim(0, 45); ax[0].set_xlabel("frequency (Hz)"); ax[0].set_ylabel("gain mic-output → ADC (dB), incl. mic 20 Hz roll-off")
ax[0].axvspan(30, 500, color="#2ca02c", alpha=0.06); ax[0].axvspan(150, 4000, color="#9467bd", alpha=0.05, label="drone tones + harmonics")
ax[0].set_title("Mic chain AC response (ngspice, TI TLV9002 model)"); ax[0].legend(fontsize=8)
ax[1].set_xlim(20, 10000); ax[1].set_ylim(0, 2000); ax[1].set_xlabel("frequency (Hz)"); ax[1].set_ylabel("group delay (µs)")
ax[1].set_title("Group delay, mic + chain"); ax[1].legend(fontsize=8)
fig.tight_layout(); fig.savefig("fig_mic_ac.png")

# noise budget, 1 Hz bins, input referred (dB SPL)
k = "baseline"; nf = np.array(C[k]["nf"])
mic = pa_to_dbspl(np.array(C[k]["mic_noise_pa"])); circ = pa_to_dbspl(np.array(C[k]["inoise_circuit_pa"]))
circ_ds = circ + 20 * np.log10(opa_en(nf) / np.interp(nf, [10, 100, 1000, 10000], [100e-9, 45e-9, 29e-9, 27e-9]))
tot = 10 * np.log10(10 ** (mic / 10) + 10 ** (circ / 10))
k2 = "mic_load_27k"; circ27 = pa_to_dbspl(np.array(C[k2]["inoise_circuit_pa"]))
adc_os = R.adc_noise_1hz_dbspl(nf, R.FOS, R.NOS); adc_dir = R.adc_noise_1hz_dbspl(nf, 4000, 1)
fig, ax = plt.subplots(figsize=(10, 5))
ax.semilogx(nf, mic, "k", lw=2, label="IM73A135 self-noise (datasheet Fig 5, scaled to −111 dBV(A))")
ax.semilogx(nf, circ, color="#1f77b4", label="op-amps + resistors, as built (ngspice TLV9002 model)")
ax.semilogx(nf, circ_ds, ":", color="#1f77b4", label="same, op-amp en from datasheet Fig 7-18 (more 1/f)")
ax.semilogx(nf, circ27, color="#9467bd", label="op-amps + resistors, P4 27k/270k")
ax.semilogx(nf, adc_os, "--", color="grey", label="ADC, 64× oversampled to 4 kS/s [ENOB 10.5 assumed]")
ax.semilogx(nf, adc_dir, "-.", color="#ff7f0e", label="ADC, plain 4 kS/s sampling")
ax.semilogx(nf, tot, color="#d62728", lw=1.2, label="total mic + circuit, as built")
ax.axvspan(30, 500, color="#2ca02c", alpha=0.06, label="30–500 Hz band of interest")
ax.set_xlim(10, 20000); ax.set_ylim(-35, 15); ax.set_xlabel("frequency (Hz)"); ax.set_ylabel("input-referred noise, dB SPL in a 1 Hz bin")
ax.set_title("Noise budget, referred to the acoustic input"); ax.legend(fontsize=7.5, loc="lower left")
fig.tight_layout(); fig.savefig("fig_noise_budget.png")
save_json("noise_budget.json", dict(f=nf, mic=mic, circuit_model=circ, circuit_datasheet_en=circ_ds, circuit_27k=circ27,
                                    adc_oversampled=adc_os, adc_direct_4k=adc_dir, total=tot))

# drone band ripple spectrum
D = json.load(open("ripple_spectra_drone.json")); f = np.array(D["f"])
fig, ax = plt.subplots(figsize=(10, 4.5))
ax.semilogx(f[1:], np.array(D["drone band, as built"])[1:], color="#d62728", lw=0.8, label="drone band, as built supply")
ax.semilogx(f[1:], np.array(D["drone band + LDO for RAK"])[1:], color="#2ca02c", lw=0.8, label="drone band + P1 (LDO for RAK3172 VDD)")
ax.semilogx(f[1:], pa_to_dbspl(mic_noise_v(f[1:]) / SENS), "k--", label="mic self-noise (1 Hz bin)")
ax.axvspan(150, 4000, color="#9467bd", alpha=0.06, label="drone blade tones + harmonics")
ax.set_xlim(20, 8000); ax.set_ylim(-110, 40); ax.set_xlabel("frequency (Hz)"); ax.set_ylabel("dB SPL equivalent per 1 Hz bin")
ax.set_title("Supply ripple at the ADC with the 6.7 kHz drone-band front end (16 kS/s output)"); ax.legend(fontsize=8)
fig.tight_layout(); fig.savefig("fig_ripple_drone_band.png")

# VA 3.0 vs 2.8 V: clip and mic abs-max
fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
ax[0].bar(["TPS7A2030 (as built)", "TPS7A20285 (P3)"], [3.0 * 1.015, 2.85 * 1.015], color=["#d62728", "#2ca02c"], label="max VA (±1.5 %)")
ax[0].bar(["TPS7A2030 (as built)", "TPS7A20285 (P3)"], [3.0 * 0.985, 2.85 * 0.985], color="#f0f0f0")
ax[0].axhline(3.0, color="k", ls="--", label="IM73A135 abs. max VDD 3.0 V"); ax[0].set_ylim(2.6, 3.1); ax[0].set_ylabel("VA (V)")
ax[0].set_title("Mic supply vs absolute maximum"); ax[0].legend(fontsize=8)
ax[1].bar(["as built", "P3"], [M["baseline"]["clip_dbspl_200"], M["VA_2V85"]["clip_dbspl_200"]], color=["#d62728", "#2ca02c"])
for i, v in enumerate([M["baseline"]["clip_dbspl_200"], M["VA_2V85"]["clip_dbspl_200"]]): ax[1].text(i, v + 0.1, f"{v:.1f}", ha="center")
ax[1].set_ylim(88, 95); ax[1].set_ylabel("clip SPL at 200 Hz (dB)"); ax[1].set_title("Clipping point (TLV9002 model)")
fig.tight_layout(); fig.savefig("fig_va_2v8.png")
print("ok")
