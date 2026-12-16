# Electrical limits on the routed EdgeWeave store

[Reference build](https://github.com/shiventaparia/EdgeWeave/actions/runs/49723182697) at `65bade4c2d44f172ef5e872c829d83af14af1af5` passed the official layout, precheck, reset and reload simulation, and the separate routed pin comparison. [The audit](https://github.com/shiventaparia/EdgeWeave/actions/runs/49745679980/job/153244632460) joins step 55 reports in GDS_logs artifact 16970745549 to the routed DEF. Every violating pin resolved to a net and driver. Net classes reflect the connected store pins. Counts for different corners overlap.

## Constraints and margins

The resolved SDC specifies an 83.33 ns period, 0.25 ns clock uncertainty and design fanout limit of 10. The [pinned IHP libraries](https://github.com/IHP-GmbH/IHP-Open-PDK/tree/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib) specify default maximum fanout 8, capacitance 0.3 pF and transition 2.5074 ns. The extracted reports apply 8, 0.3 pF and 2.5074 ns to the flagged paths. These are real checks even when the flow allows warnings. Some stronger cells have different pin limits.

| Reference corner | Setup / hold worst slack (ns) | Fanout nets | Capacitance nets | Slew pins / nets |
| --- | --- | ---: | ---: | ---: |
| Fast | 0 / +0.1247 | 447 | 95 | 0 / 0 |
| Typical | 0 / +0.3310 | 447 | 93 | 41 / 2 |
| Slow | 0 / +0.6886 | 447 | 92 | 1,289 / 85 |

Setup slack reaches zero with latch borrowing. There is no demonstrated positive setup margin. Both setup and hold TNS are zero. Analysis used nominal extracted parasitics at the three process, voltage and temperature corners.

## Where the loads come from

* In each corner 384 staging register Q pins each drive 16 latches and a feedback selector. That gives 17 loads against 8. These wires are protected during repair to preserve bank locality. Another 50 violations reach write inputs, two reach read selectors, one reaches a write enable, one reaches a bank selector and nine are other controls.
* The largest fanout is 44 on net241, driven by fanout241/X. Its loads include 36 antenna diodes, seven write selectors and another buffer. The 36 diodes count toward the reported limit. Removing antenna protection is not an acceptable fix.
* The worst slow-corner capacitance and slew share net229, driven by a minimum-size buffer at fanout229/X. Its 27 loads include 19 antenna diodes and seven write selectors. It carries 0.642776 pF against 0.300000 pF. At bank 15 lane 23 the transition is 4.037895 ns against 2.507400 ns. The write inputs account for 58 of 92 capacitance nets and 1,172 of 1,289 slew pins on 46 nets. Another 73 affected pins are on 32 word-enable nets.
* At typical conditions all 41 slew violations come from two write-input nets. Fast-corner slew meets the limit. Each corner has 58 overloaded write-input nets.

## Bounded comparison

[Candidate 4aec9d0](https://github.com/shiventaparia/EdgeWeave/actions/runs/49745843026) enables LibreLane's post-global-route design repair on the same placement. This uses global routing estimates for sizing and buffering before antenna repair. Antenna repair can add loads later. The protected bank nets remain a known limitation. The clock, electrical constraints, antenna checks, RTL, FPGA and pin tests are unchanged.

## Candidate results and decision

**Keep build #10.** The experiment introduced an antenna violation and raised the worst fanout. It reduced the peak transition time and capacitance, but increased the number of slow-corner pins over the transition limit. Neither build meets all electrical limits.

The [candidate run](https://github.com/shiventaparia/EdgeWeave/actions/runs/49745843026) used `4aec9d00996c0c7b1040b64b9d8376625b3c84fe`. The [report inspector](https://github.com/shiventaparia/EdgeWeave/actions/runs/49766396113/job/153340135243) read GDS_logs artifact 16983660271. At step 41, OpenROAD reported one fanout and 31 capacitance violations and inserted one buffer. This was before port diode insertion, antenna repair, detailed routing and extraction. Those counts cannot substitute for the [extracted checks](https://github.com/shiventaparia/EdgeWeave/actions/runs/49745843026/job/153311588090) from step 56.

| Candidate corner | Setup / hold worst slack (ns) | Fanout nets | Capacitance nets | Slew pins / nets |
| --- | --- | ---: | ---: | ---: |
| Fast | 0 / +0.1263 | 442 | 91 | 0 / 0 |
| Typical | 0 / +0.3334 | 442 | 88 | 16 / 1 |
| Slow | 0 / +0.6752 | 442 | 88 | 1,308 / 84 |

The period and uncertainty are unchanged. Setup and hold TNS remain zero. Worst setup slack is still zero. The minimum hold slack improved by about 0.0016 ns while slow-corner hold slack decreased by about 0.0134 ns.

* All 384 overloaded staging outputs remain. The largest fanout rose from 44 to 45 on the candidate's `fanout243/X`, including 37 diode loads.
* Worst slow-corner capacitance dropped to 0.589212 pF on `fanout233/X` with 25 diode loads. Worst transition dropped to 3.828747 ns on the net driven by `fanout240/X` with 18 diode loads. All three extreme cases are minimum-size write-input buffers. Write inputs account for 1,168 slow-corner slew pins on 45 nets.
* [Layout](https://github.com/shiventaparia/EdgeWeave/actions/runs/49745843026/job/153245167570) passed with zero router DRC, Magic DRC and LVS errors. Step 47 reports one antenna violation on Metal3, net `core.bank_read[10][4]`, pin `_3293_/B`, partial area ratio 246.31 against 200.00. The reference had zero. A passing layout job does not clear this finding.
* [Official gate simulation](https://github.com/shiventaparia/EdgeWeave/actions/runs/49745843026/job/153311588102) passed 1/1. The [routed pin regression](https://github.com/shiventaparia/EdgeWeave/actions/runs/49745843026/job/153311587980) matched RTL for 22,218 I²C cycles and passed the simulated board fault and recovery cases. Both consumed `tt_submission` artifact 16983500564. GDS SHA-256 was `7b46bbd4e52386864daa039ce49705c974494bb7de31af1ef6d5cda81648daba`.
* [Official precheck](https://github.com/shiventaparia/EdgeWeave/actions/runs/49745843026/job/153311587917) passed 10/10 on the same artifact. The [XML inspection](https://github.com/shiventaparia/EdgeWeave/actions/runs/49766396113/job/153340135243) of precheck_reports 16987315073 found zero errors, failures or skipped cases and zero items in all three KLayout reports. The separate OpenROAD antenna check remains unresolved.

## Next design decision

Do not merge this experimental branch. Test one bank first with two local buffer branches per staging output, eight latch inputs per branch and feedback kept at the register. This trades area and routing space for lower fanout. Eight loads leave no spare capacity for diodes, so measure actual post-antenna loads before scaling up. Separately test shorter write-input distribution paths with explicit diode headroom. Regenerate placement constraints if cell identities change. Require equivalence, extracted timing, electrical and antenna checks, physical verification and both simulation suites before replacing the reference.
