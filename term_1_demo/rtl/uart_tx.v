`default_nettype none
// ============================================================================
// uart_tx
// ----------------------------------------------------------------------------
// Purpose : UART transmitter, 8N1.
//
// Ports   : clk, rst   system clock; synchronous active-high reset
//           data       byte to send, sampled when start is accepted
//           start      request; accepted only while ready = 1
//           ready      1 = idle (combinational from the state)
//           tx         serial output pin (idle high)
//
// Latency : one byte takes 10 bit times; ready returns 1 after the stop bit.
// ============================================================================
module uart_tx #(
    parameter CLK_HZ = 12_000_000,
    parameter BAUD   = 115_200
) (
    input  wire       clk,
    input  wire       rst,
    input  wire [7:0] data,
    input  wire       start,
    output wire       ready,
    output reg        tx
);
    localparam integer DIV = CLK_HZ / BAUD;

    reg        busy;
    reg [15:0] cnt;
    reg [3:0]  bitn;     // 0 = start bit, 1..8 = data, 9 = stop
    reg [9:0]  frame;    // {stop, data[7:0], start}

    assign ready = !busy;

    always @(posedge clk) begin
        if (rst) begin
            busy  <= 1'b0;
            cnt   <= 16'd0;
            bitn  <= 4'd0;
            frame <= 10'h3FF;
            tx    <= 1'b1;
        end else if (!busy) begin
            tx <= 1'b1;
            if (start) begin
                frame <= {1'b1, data, 1'b0};
                tx    <= 1'b0;                 // start bit goes out now
                cnt   <= 16'd0;
                bitn  <= 4'd0;
                busy  <= 1'b1;
            end
        end else if (cnt == DIV - 1) begin
            cnt <= 16'd0;
            if (bitn == 4'd9) begin
                busy <= 1'b0;
                tx   <= 1'b1;
            end else begin
                bitn <= bitn + 4'd1;
                tx   <= frame[bitn + 4'd1];
            end
        end else begin
            cnt <= cnt + 16'd1;
        end
    end
endmodule
`default_nettype wire
