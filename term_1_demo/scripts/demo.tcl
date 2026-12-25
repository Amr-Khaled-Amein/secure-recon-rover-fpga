# ============================================================================
# demo.tcl : simulate the term-1 demo and/or build its bitstream (Cmod A7-35T).
#
#   vivado -mode batch -nojournal -source demo.tcl -tclargs sim
#   vivado -mode batch -nojournal -source demo.tcl -tclargs bit
#   vivado -mode batch -nojournal -source demo.tcl -tclargs program
#
# sim     : XSim run of tb/tb_demo_uart_aes.sv; fails unless TEST PASSED
# bit     : synthesis + implementation + bitstream for demo_top_cmod_a7;
#           fails if timing is not met. Output: term_1_demo/build/demo_cmod_a7.bit
# program : loads that bitstream into the Cmod over USB (lost at power-off)
#
# Uses the project's AES-GCM cores from rtl/common (not copies), so the demo
# runs exactly the code that the Phase 0 testbenches checked.
# Work files go to %ROVER_BUILD% or %LOCALAPPDATA%\rover_fpga_build\term_1_demo
# (outside OneDrive / synced folders; see docs/progress.md).
# ============================================================================
set what  [lindex $argv 0]
set demo  [file normalize [file join [file dirname [info script]] ..]]
set root  [file normalize [file join $demo ..]]
if {[info exists ::env(ROVER_BUILD)]} {
    set work [file normalize [file join $::env(ROVER_BUILD) term_1_demo]]
} else {
    set work [file normalize [file join $::env(LOCALAPPDATA) rover_fpga_build term_1_demo]]
}
set out [file join $demo build]
file mkdir $work $out

set common [list aes_sbox.v aes128_core.v ghash.v aes_gcm.v]
set rtl {}
foreach f $common { lappend rtl [file join $root rtl common $f] }
foreach f {uart_rx.v uart_tx.v led_stretch.v demo_ctrl.v demo_uart_aes.v demo_top_cmod_a7.v} {
    lappend rtl [file join $demo rtl $f]
}
set part xc7a35tcpg236-1
set bitfile [file join $out demo_cmod_a7.bit]

proc fail {msg} { puts "*** FAILED: $msg ***"; exit 1 }

proc run_tool {args} {
    puts ">> $args"
    if {[catch {exec -ignorestderr {*}$args 2>@1} o]} { puts $o; fail [lindex $args 0] }
    puts $o
    return $o
}

if {$what eq "sim"} {
    set sd [file join $work sim]
    file delete -force $sd
    file mkdir $sd
    cd $sd
    set vec [file join $demo tb demo_vectors.txt]
    if {![file exists $vec]} { fail "missing $vec: run host/gen_tb_vectors.py first" }
    run_tool xvlog --nolog {*}$rtl
    run_tool xvlog --nolog -sv [file join $demo tb tb_demo_uart_aes.sv]
    run_tool xelab --nolog -debug off -timescale 1ns/1ps tb_demo_uart_aes -s tb_demo
    set log [run_tool xsim tb_demo -R -log xsim.log -testplusarg VEC=$vec]
    file copy -force xsim.log [file join $out sim.log]
    if {[regexp {Fatal|FATAL|ERROR:} $log] || ![regexp {TEST PASSED} $log]} { fail "simulation (see build/sim.log)" }
    puts "SIM OK"
    exit 0
}

if {$what eq "bit"} {
    cd $work
    create_project -in_memory -part $part
    read_verilog $rtl
    read_xdc [file join $demo constraints cmod_a7_demo.xdc]
    synth_design -top demo_top_cmod_a7 -part $part
    opt_design
    place_design
    route_design
    report_utilization -file [file join $out utilization.txt]
    report_timing_summary -file [file join $out timing.txt]
    set wns [get_property SLACK [get_timing_paths -max_paths 1 -nworst 1 -setup]]
    puts "WNS = $wns ns"
    if {$wns < 0} { fail "timing not met (WNS $wns ns)" }
    write_bitstream -force $bitfile
    puts "BITSTREAM OK: $bitfile"
    exit 0
}

if {$what eq "program"} {
    if {![file exists $bitfile]} { fail "no bitstream; run with 'bit' first" }
    open_hw_manager
    connect_hw_server
    open_hw_target
    set dev [lindex [get_hw_devices xc7a35t*] 0]
    if {$dev eq ""} { fail "no xc7a35t found: is the Cmod plugged in?" }
    current_hw_device $dev
    set_property PROGRAM.FILE $bitfile $dev
    program_hw_devices $dev
    puts "PROGRAMMED: $dev"
    exit 0
}

fail "usage: -tclargs sim | bit | program"
