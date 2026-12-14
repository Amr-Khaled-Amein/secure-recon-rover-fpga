# ============================================================================
# chipmap_export.tcl : read the placement out of every routed checkpoint
#                      for the "Chip map" tab of docs/hardware-explorer.html.
#
# Usage (normally through scripts\chipmap.bat):
#   vivado -mode batch -nojournal -source scripts/chipmap_export.tcl \
#          -tclargs <output.txt>
#
# Reads    : %ROVER_BUILD%\synth\<module>\<module>_routed.dcp (written by
#            scripts/synth.tcl), else %LOCALAPPDATA%\rover_fpga_build\...
# Writes   : one text file, one record per line:
#   D <part> <vivado version>
#   S <site> <site type> <tile column> <tile row> <tile type> <clock region>
#   M <module>                                    start of a module
#   U <LUTs> <FFs> <BRAM36>                       utilization (routed)
#   C <site> <primitive group> <cell name>        one placed cell
#   P <slack ns> <start pin> <end pin>            worst setup path
#   PC <site> <cell>                              cells on that path, in order
#   N <routed nets>
# scripts/chipmap_build.py turns this into the page's data.
# ============================================================================
if {[llength $argv] != 1} { error "usage: -tclargs <output.txt>" }
set out [lindex $argv 0]
if {[info exists ::env(ROVER_BUILD)]} {
    set synth [file join [file normalize $::env(ROVER_BUILD)] synth]
} else {
    set synth [file join [file normalize $::env(LOCALAPPDATA)] rover_fpga_build synth]
}
set dcps [lsort [glob -nocomplain [file join $synth * *_routed.dcp]]]
if {[llength $dcps] == 0} {
    error "CHIPMAP: no routed checkpoints in $synth. Run scripts\\run_all.bat (or scripts\\run.bat <module> synth) first."
}

proc util_num {rpt name} {
    if {[regexp "\\|\\s*${name}\\s*\\|\\s*(\[0-9.\]+)\\s*\\|" $rpt -> used]} { return $used }
    return 0
}

set fh [open $out w]
set first 1
foreach dcp $dcps {
    set m [string range [file tail $dcp] 0 end-[string length _routed.dcp]]
    puts "CHIPMAP: $m"
    open_checkpoint $dcp
    if {$first} {
        set first 0
        puts $fh "D [get_property PART [current_design]] [version -short]"
        foreach s [get_sites -filter {SITE_TYPE =~ SLICE* || SITE_TYPE =~ RAMB*36* || SITE_TYPE == DSP48E1 || SITE_TYPE =~ IOB33* || SITE_TYPE == BUFGCTRL || SITE_TYPE == MMCME2_ADV || SITE_TYPE == PLLE2_ADV || SITE_TYPE == XADC}] {
            set t [get_tiles -of $s]
            puts $fh "S [get_property NAME $s] [get_property SITE_TYPE $s] [get_property COLUMN $t] [get_property ROW $t] [get_property TYPE $t] [get_property CLOCK_REGION $s]"
        }
    }
    puts $fh "M $m"
    set rpt [report_utilization -return_string]
    puts $fh "U [util_num $rpt {Slice LUTs\*?}] [util_num $rpt {Slice Registers}] [util_num $rpt {Block RAM Tile}]"
    foreach c [get_cells -hier -filter {IS_PRIMITIVE && LOC != ""}] {
        puts $fh "C [get_property LOC $c] [get_property PRIMITIVE_GROUP $c] $c"
    }
    set p [lindex [get_timing_paths -max_paths 1 -setup] 0]
    puts $fh "P [get_property SLACK $p] [get_property STARTPOINT_PIN $p] [get_property ENDPOINT_PIN $p]"
    foreach c [get_cells -quiet -of $p] {
        set loc [get_property LOC $c]
        if {$loc ne ""} { puts $fh "PC $loc $c" }
    }
    puts $fh "N [llength [get_nets -hier -filter {ROUTE_STATUS == ROUTED}]]"
    close_design
}
close $fh
puts "CHIPMAP: wrote $out"
