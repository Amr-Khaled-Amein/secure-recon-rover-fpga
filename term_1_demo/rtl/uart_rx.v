`default_nettype none
// ============================================================================
// uart_rx
// ----------------------------------------------------------------------------
// Purpose : UART receiver, 8 data bits, no parity, 1 stop bit (8N1).
//           The rx pin is asynchronous, so it goes through a 2-flop
//           synchronizer first. Each bit is sampled in its middle.
//
// Ports   : clk, rst   system clock; synchronous active-high reset
//           rx         serial input pin (idle high)
//           data       received byte, valid with `valid`
//           valid      1-cycle pulse when a byte with a good stop bit arrives
//
// Latency : `valid` pulses ~half a bit time after the stop bit starts.
// ============================================================================
module uart_rx #(
    parameter CLK_HZ = 12_000_000,
    parameter BAUD   = 115_200
) (
    input  wire       clk,
    input  wire       rst,
    input  wire       rx,
    output reg  [7:0] data,
    output reg        valid
);
    localparam integer DIV  = CLK_HZ / BAUD;     // clocks per bit
    localparam integer HALF = DIV / 2;

    // 2-flop synchronizer (project brief §6: no direct async crossings)
    reg rx_m, rx_s;
    always @(posedge clk) begin
        if (rst) begin
            rx_m <= 1'b1;
            rx_s <= 1'b1;
        end else begin
            rx_m <= rx;
            rx_s <= rx_m;
        end
    end

    localparam [1:0] S_IDLE = 2'd0, S_START = 2'd1, S_DATA = 2'd2, S_STOP = 2'd3;
    reg [1:0]  state;
    reg [15:0] cnt;
    reg [2:0]  bitn;
    reg [7:0]  sh;

    always @(posedge clk) begin
        valid <= 1'b0;
        if (rst) begin
            state <= S_IDLE;
            cnt   <= 16'd0;
            bitn  <= 3'd0;
            sh    <= 8'd0;
            data  <= 8'd0;
        end else begin
            case (state)
                S_IDLE: if (!rx_s) begin               // falling edge: start bit
                    cnt   <= 16'd0;
                    state <= S_START;
                end
                S_START: if (cnt == HALF - 1) begin     // middle of the start bit
                    cnt   <= 16'd0;
                    bitn  <= 3'd0;
                    state <= rx_s ? S_IDLE : S_DATA;     // glitch: back to idle
                end else cnt <= cnt + 16'd1;
                S_DATA: if (cnt == DIV - 1) begin       // middle of a data bit
                    cnt  <= 16'd0;
                    sh   <= {rx_s, sh[7:1]};             // LSB first
                    bitn <= bitn + 3'd1;
                    if (bitn == 3'd7) state <= S_STOP;
                end else cnt <= cnt + 16'd1;
                S_STOP: if (cnt == DIV - 1) begin       // middle of the stop bit
                    if (rx_s) begin
                        data  <= sh;
                        valid <= 1'b1;
                    end
                    state <= S_IDLE;
                end else cnt <= cnt + 16'd1;
                default: state <= S_IDLE;
            endcase
        end
    end
endmodule
`default_nettype wire
