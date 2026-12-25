`default_nettype none
// ============================================================================
// led_stretch
// ----------------------------------------------------------------------------
// Purpose : Keeps an LED on for HOLD clock cycles after each input pulse,
//           so 1-cycle events (a byte received, an encryption) are visible.
//
// Ports   : clk, rst   system clock; synchronous active-high reset
//           pulse      event input (any length)
//           led        1 while the hold timer runs
// ============================================================================
module led_stretch #(
    parameter HOLD = 5_000_000
) (
    input  wire clk,
    input  wire rst,
    input  wire pulse,
    output wire led
);
    reg [25:0] cnt;
    always @(posedge clk) begin
        if (rst)             cnt <= 26'd0;
        else if (pulse)      cnt <= HOLD;
        else if (cnt != 26'd0)   cnt <= cnt - 26'd1;
    end
    assign led = (cnt != 26'd0);
endmodule
`default_nettype wire
