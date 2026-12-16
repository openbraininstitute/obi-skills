# Simulating point-neuron circuits

> Part of [obi-circuit-simulation](../SKILL.md). Read before configuring a NEST or Brian2 simulation.

## Machine, cost and memory

**NEST and Brian2 simulations run as a single-node job on one machine, whatever the circuit size.** There is no cluster variant, so they never need offline consent, and each simulation is charged one flat price rather than by neuron count (an 8-neuron NEST or Brian2 simulation was estimated at 20 credits on staging, 2026-12-11). The NEST machine has 8 GB of memory, which is why NEST recordings are capped (see the recordings rules below).

#### Point-neuron circuits (NEST, Brian2)

A simplified circuit (see the circuit simplification workflow) has `nest_point` or `brian2_point` populations plus `virtual` populations for its projections, and no morphologies. Its scan config has the same blocks as the [NEURON template](../SKILL.md#config-shape), with these differences:

- `type` is `NestCircuitSimulationScanConfig` (or `Brian2CircuitSimulationScanConfig`), and `initialize.type` is `"<that type>.Initialize"`.
- Neuron sets are point-neuron sets: reference them with `PointNeuronSetReference` (`VirtualNeuronSetReference` for spike sources), and define them as `AllPointNeurons`, `PointPopulationIDNeuronSet`, `PointPopulationNeuronSet`, `PointPopulationPropertyNeuronSet` or `PointPopulationPredefinedNeuronSet`. A `Biophysical...` set is rejected.
- NEST stimuli: `ConstantCurrentClampSomaticStimulus`, `LinearCurrentClampSomaticStimulus`, `MultiPulseCurrentClampSomaticStimulus`, `SimulationDtSinusoidalCurrentClampSomaticStimulus`, and the spike stimuli (e.g. `SinusoidalPoissonSpikeStimulus`, `FullySynchronousSpikeStimulus`), which replay spikes from the virtual populations. Amplitudes are in nA, as for NEURON. Brian2 adds `Brian2DirectPoissonStimulus`.
- NEST recordings: `SomaVoltageRecording` or `TimeWindowSomaVoltageRecording`, with `dt` a multiple of 0.025 ms. **Without a `neuron_set`, a recording covers every point neuron**, and a NEST job can hold at most 40 million samples (neurons × frames); generate-grid refuses more. Record a small neuron set or use a coarse `dt`.
- Brian2 recordings: `SimulationDtSomaVoltageRecording` or `SimulationDtTimeWindowSomaVoltageRecording`. They have no `dt` field and record every simulation step; `SomaVoltageRecording` is rejected.
- Point-neuron nodes have no `threshold_current`, so the "1.5–2× threshold" rule for [paired neurons](targeting-and-pairs.md#example-paired-neuron-stimulate-pre-record-both) does not apply. Their model parameters (`C_m`, `g_L`, `E_L`, `V_th`, …) are node attributes in the circuit. On staging, 0.5 nA for 600 ms made L5/L6 cells fire repeatedly in both a LIF (`iaf_psc_alpha`) and an AdEx (`aeif_cond_alpha`) circuit; check the spike counts and adjust.
- Voltage traces from NEST show no spike peaks: a point neuron resets at threshold, so the trace tops out near `V_th`. Brian2 AdEx traces rise towards `V_peak` before the reset. Use `spikes.h5` for spike times.

```python
def make_nest_config(circuit_id, campaign_name, amplitude=0.5):
    return {
        "type": "NestCircuitSimulationScanConfig",
        "info": {"campaign_name": campaign_name, "campaign_description": "..."},
        "initialize": {
            "type": "NestCircuitSimulationScanConfig.Initialize",
            "circuit": {"type": "CircuitFromID", "id_str": circuit_id},
            "simulation_length": 1000.0,
            "v_init": -70.0,
            "random_seed": 1,
        },
        "neuron_sets": {
            "recorded": {"type": "PointPopulationIDNeuronSet", "population": "<nest_point population>",
                         "neuron_ids": {"type": "NamedTuple", "name": "recorded", "elements": [0, 1, 2]}},
        },
        "stimuli": {
            "current_step": {"type": "ConstantCurrentClampSomaticStimulus",
                             "amplitude": amplitude, "duration": 600.0, "timestamp_offset": 200.0},
        },
        "recordings": {
            "soma_voltage": {"type": "SomaVoltageRecording", "dt": 0.1,
                             "neuron_set": {"type": "PointNeuronSetReference",
                                            "block_dict_name": "neuron_sets", "block_name": "recorded"}},
        },
    }
```

Generate with the endpoint from the [simulator table](../SKILL.md#configuring-and-running-a-simulation-obi-one) (`/generated/nest-circuit-simulation-scan-config-generate-grid`), then list, estimate and launch [as for any other simulation](../SKILL.md#list-simulations-in-a-campaign-estimate-and-launch).
