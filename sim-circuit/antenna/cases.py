"""Simulation cases for antsim.py (overrides of antsim.DEFAULT). Lengths in mm."""
CASES = {}
FREE = dict(case=False, pole=None, gnss=False)
SLEEVE = dict(ant="sleeve", Lh=20.0, Ls=72.0, Lr=72.0)   # tuned free-standing (see story)

# --- tuning / reference (free space, antenna + SMA only)
for L in (70.0, 72.0):
    CASES[f"tune_sleeve_{L:.0f}"] = dict(FREE, ant="sleeve", Ls=L, Lr=L)

# --- LoRa 915 MHz in the case (pole per CAD: axis y = 100, top z = 280, runs into bottom PML)
CASES["L_base"] = dict(SLEEVE, dump_plane=("y", 28.0), dump_plane2=("z", 230.0))        # current design: 1/2-wave sleeve, top x=+70

# --- diagnostics for the non-decaying energy in the first L_base attempt
CASES["d_nognss"] = dict(SLEEVE, gnss=False, nrts=20000)
CASES["d_nopole"] = dict(SLEEVE, pole=None, nrts=20000)
CASES["d_poleonly"] = dict(SLEEVE, case=False, gnss=False, nrts=20000)
CASES["d_polefinite"] = dict(SLEEVE, case=False, gnss=False, pole_bottom=-600.0, nrts=20000)

# --- GNSS patch (1575.42 MHz). Reference = vendor condition: 70 x 70 mm ground, no cover.
GREF = dict(band="gnss", gnss_alone=True, gnss_gnd=70.0, gnss_wall=False, case=False, pole=None, ant="none")
def P(**kw):
    p = dict(L=19.0, c=2.0, d=2.0, eps=20.0, tand=0.0005, h=4.0, cer=25.0, diag=1)
    p.update(kw)
    return p
CASES["g_t0"] = dict(GREF, patch=P())

# --- LoRa sweep (all in the full case, GNSS patch present with its port terminated in 50 ohm).
# Sweeps stop at -30 dB energy (endcrit 1e-3); L_base runs to -40 dB as the truncation check.
E3 = dict(endcrit=1e-3)
CASES["L_base"] = dict(SLEEVE, dump_plane=("y", 28.0), dump_plane2=("z", 230.0))                    # current design, to -40 dB
CASES["L_base_e3"] = dict(SLEEVE, dump_plane2=("z", 230.0), **E3)                                   # same, to -30 dB
CASES["L_nopole"] = dict(SLEEVE, pole=None, dump_plane2=("z", 230.0), **E3)
CASES["L_quarter"] = dict(ant="quarter", Lq=78.0, dump_plane=("y", 28.0), **E3)  # 1/4-wave, case/PCB/pigtail as ground
CASES["L_efhw"] = dict(ant="efhw", Le=152.0, **E3)                          # end-fed 1/2-wave (matched in post)
CASES["L_x95"] = dict(SLEEVE, ant_x=95.0, **E3)                             # same whip, SMA moved to the east corner
CASES["L_side"] = dict(SLEEVE, mount="side", **E3)                          # SMA through the east wall, hinged up
for yp in (150.0, 200.0, 300.0):                                            # longer bracket standoff
    CASES[f"L_pole{yp:.0f}"] = dict(SLEEVE, pole=dict(y=yp, x=0.0, ztop=280.0), **E3)
CASES["L_poletop160"] = dict(SLEEVE, pole=dict(y=100.0, x=0.0, ztop=160.0), **E3)  # pole cut flush with case top
CASES["L_poletop400"] = dict(SLEEVE, pole=dict(y=100.0, x=0.0, ztop=400.0), **E3)  # pole above the whip tip
CASES["L_x95_poletop160"] = dict(SLEEVE, ant_x=95.0, pole=dict(y=100.0, x=0.0, ztop=160.0),
                                 dump_plane=("y", 28.0), dump_plane2=("z", 230.0), **E3)
# method checks
CASES["L_polefinite"] = dict(SLEEVE, pole_bottom=-900.0, **E3)              # finite pole inside the nf2ff box
CASES["d_polefinite2"] = dict(SLEEVE, case=False, gnss=False, pole_bottom=-900.0, nrts=40000)
CASES["L_conv_coarse"] = dict(SLEEVE, maxres=327.6 / 20, fine=2.0, **E3)    # coarser mesh
CASES["L_conv_fine"] = dict(SLEEVE, maxres=327.6 / 45, margin=327.6 / 2, **E3)  # finer far mesh + bigger air box
CASES["g_t1"] = dict(GREF, endcrit=1e-4, patch=P(L=19.7, c=1.5, d=2.5, diag=-1))
CASES["g_t2"] = dict(GREF, endcrit=1e-4, patch=P(L=19.9, c=1.3, d=2.5, diag=-1))

# Tuned reference patch (vendor condition): L scaled from g_t1 (AR min 1565 MHz) by 1565/1575.4.
PT = P(L=19.57, c=1.5, d=2.5, diag=-1)
GE = dict(endcrit=1e-3)   # patch runs stop at -30 dB energy (a slow ceramic mode; see story)
CASES["g_ref"] = dict(GREF, patch=PT, **GE)
CASES["g_ref_e4"] = dict(GREF, patch=PT, endcrit=1e-4)                     # truncation check
CASES["g_ref_fine"] = dict(GREF, patch=PT, fine=0.4, **GE)                  # mesh check (0.5 -> 0.4 mm)                 # mesh check
CASES["g_gnd25"] = dict(GREF, patch=PT, gnss_gnd=25.0, **GE)                # CAD ground plate only
for g in (0.0, 1.0, 2.0):
    CASES[f"g_gnd25_wall{g:.0f}"] = dict(GREF, patch=PT, gnss_gnd=25.0, gnss_wall=True, gnss_gap=g, **GE)
CASES["g_gnd50_wall0"] = dict(GREF, patch=PT, gnss_gnd=50.0, gnss_wall=True, **GE)
# full case at 1575 MHz: whip (sleeve, port 50-ohm terminated), pole, panel, cells, PCB
GFULL = dict(band="gnss", ant="sleeve", Lh=20.0, Ls=72.0, Lr=72.0, gnss_port="term", **GE)
CASES["g_full"] = dict(GFULL, patch=PT)
CASES["g_full_nowhip"] = dict(GFULL, patch=PT, ant="none")

# --- round 2: separate mesh effects from the pole/NF2FF-surface crossing
CASES["Lc_nopole_coarse"] = dict(SLEEVE, pole=None, maxres=327.6 / 20, fine=2.0, **E3)
CASES["Lc_nopole_fine"] = dict(SLEEVE, pole=None, maxres=327.6 / 45, margin=327.6 / 2, **E3)
CASES["Lc_polefinite_fine"] = dict(SLEEVE, pole_bottom=-900.0, maxres=327.6 / 45, margin=327.6 / 2, **E3)
CASES["Lc_polefinite_coarse"] = dict(SLEEVE, pole_bottom=-900.0, maxres=327.6 / 20, fine=2.0, **E3)
# --- GNSS mitigations: pre-detuned element (L scaled by the measured CP-centre shift)
CASES["g_gnd50_wall0_pt"] = dict(GREF, patch=P(L=19.29, c=1.5, d=2.5, diag=-1), gnss_gnd=50.0, gnss_wall=True, **GE)
CASES["g_gnd25_wall0_pt"] = dict(GREF, patch=P(L=19.13, c=1.5, d=2.5, diag=-1), gnss_gnd=25.0, gnss_wall=True, **GE)

# --- round 3: fine-mesh confirmation of the proposals; full-case GNSS proposal
FINE = dict(maxres=327.6 / 45, margin=327.6 / 2)
CASES["L_poletop160_fine"] = dict(SLEEVE, pole=dict(y=100.0, x=0.0, ztop=160.0), **FINE, **E3)
CASES["L_efhw_fine"] = dict(ant="efhw", Le=152.0, **FINE, **E3)
# sensitivity 146 MHz/mm from g_gnd50_wall0 (L 19.57 -> 1553) vs g_gnd50_wall0_pt (L 19.29 -> 1594);
# target ~1575 in the full case (full case read ~+10 MHz above the isolated lid model for the 25 mm ground)
CASES["g_full_best"] = dict(GFULL, patch=P(L=19.45, c=1.5, d=2.5, diag=-1), gnss_gnd=50.0)

# --- round 4: the full proposed state at 915 MHz, and the vendor ordering spec
CASES["L_final"] = dict(SLEEVE, pole=dict(y=100.0, x=0.0, ztop=160.0), gnss_gnd=50.0,
                        patch=P(L=19.45, c=1.5, d=2.5, diag=-1), **E3)
CASES["g_ref_L1945"] = dict(GREF, patch=P(L=19.45, c=1.5, d=2.5, diag=-1), **GE)   # what to ask the vendor for
