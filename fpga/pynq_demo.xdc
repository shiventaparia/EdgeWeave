# PYNQ-Z2 board's 125 MHz PL reference clock, only external pin in this design.
set_property -dict {PACKAGE_PIN H16 IOSTANDARD LVCMOS33} [get_ports sysclk]
create_clock -name pynq_sysclk -period 8.000 [get_ports sysclk]
