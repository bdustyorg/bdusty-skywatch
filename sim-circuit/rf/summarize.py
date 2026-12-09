"""Collect per-study results into results.json and merge story.json."""
import os, json
import storylib
HERE = os.path.dirname(os.path.abspath(__file__))
ld = lambda p: json.load(open(os.path.join(HERE, p))) if os.path.exists(os.path.join(HERE, p)) else None
g, h, l, em, xsw = ld('out_gnss/gnss_results.json'), ld('out_hub/hub_results.json'), ld('out_lora/lora_results.json'), ld('out_em/em_summary.json'), ld('xsec_sweep.json')
xs = ld('xsec_results.json')
sc = 'B: noise opt at 6.8 nH'
res = {
    'gnss': {
        'scenario_shown': sc,
        'before': g['summary'][sc]['before'],
        'after_L3_7n5_LQW15AN': g['summary'][sc]['L3 7.5 nH LQW15AN wire-wound'],
        'after_L3_7n5_LQG15HS': g['summary'][sc]['L3 7.5 nH LQG15HS (zero cost)'],
        'all_scenarios': g['summary'], 'pigtail_sensitivity': g['pigtail'], 'patch_mismatch_loss_BDS_B1_dB': g['patch_mismatch_loss_B1_dB'],
        'stability': g['K'], 'units': 'NF dB referred to the patch terminals (patch source impedance), gain = transducer gain patch -> ATGM336H RF_IN, dCN0 dB',
    },
    'lora': {k: v for k, v in l.items() if k != 'assumptions'},
    'trace_Z0_ohm': {
        'hub_GCPW_0.36/0.20 (2-D, 35um Cu + mask)': xs['hub_gcpw_0.36_0.20|t=0.035|mask=0.015']['Z0'],
        'hub_GCPW_0.36/0.20 (2-D, t=0, no mask; = conformal-formula case)': xs['hub_gcpw_0.36_0.20|t=0.0|mask=0.0']['Z0'],
        'node_GNSS_microstrip_0.38 (2-D, Cu + mask)': xs['node_ms_0.38|t=0.035|mask=0.015']['Z0'],
        'node_LoRa_microstrip_0.50 (2-D, Cu + mask)': xs['node_lora_ms_0.50|t=0.035|mask=0.015']['Z0'],
        'openEMS': em,
        'width_gap_sweep_2D': xsw,
    },
    'hub': {
        'as_built': {k: h['topologies']['as built: SAW-LNA-SAW-LNA'][k] for k in ('NF', 'G', 'rej850', 'rej915', 'rej1900', 'rej1030', 'P_det_for_-85dBm', 'K_min_all_phases', 'NF_min_max', 'N_total_dBm', 'blocker_at_det_dBm')},
        'as_built_range_km_by_detector_floor': h['topologies']['as built: SAW-LNA-SAW-LNA']['by_det_floor'],
        'topologies': h['topologies'], 'horizon_km': h['horizon_km'], 'QPL9547_alone': h.get('QPL9547_alone'),
    },
}
json.dump(res, open(os.path.join(HERE, 'results.json'), 'w'), indent=1, default=float)
steps = storylib.merge_story()
print('results.json written;', len(steps), 'story steps')
