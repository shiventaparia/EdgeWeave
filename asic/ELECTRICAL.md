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

Retain build ten as the reference. Promotion requires comparing extracted electrical results, timing, DRC, LVS, antenna, official precheck, gate simulation and routed pin tests. Branch-only workflows are for the experiment and must stay off main. A separate architectural option would divide each 16-latch write bus into two locally buffered eight-load segments and keep feedback on the register side. That changes the synthesized cells and requires regenerating the placement map and rechecking write timing.
