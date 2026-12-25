`default_nettype none
// ============================================================================
// demo_uart_aes
// ----------------------------------------------------------------------------
// Purpose : Board-independent part of the term-1 demo:
//           uart_rx -> demo_ctrl (with aes_gcm inside) -> uart_tx.
//           The board top (demo_top_cmod_a7) only adds the
//           clock, reset and LEDs.
//
// Ports   : clk, rst     system clock; synchronous active-high reset
//           uart_rx      serial line from the laptop (USB-UART bridge)
//           uart_tx      serial line to the laptop
//           st_*         status for LEDs (see demo_ctrl)
//           rx_pulse     1-cycle pulse per received byte
//           tx_pulse     1-cycle pulse per sent byte
// ============================================================================
module demo_uart_aes #(
    parameter CLK_HZ  = 12_000_000,
    parameter BAUD    = 115_200,
    parameter MAX_LEN = 256
) (
    input  wire       clk,
    input  wire       rst,
    input  wire       uart_rx,
    output wire       uart_tx,
    output wire       st_session,
    output wire       st_crypto,
    output wire [7:0] st_counter,
    output wire       rx_pulse,
    output wire       tx_pulse
);
    wire [7:0] rx_data, tx_data;
    wire       rx_valid, tx_start, tx_ready;

    uart_rx #(.CLK_HZ(CLK_HZ), .BAUD(BAUD)) u_rx (
        .clk(clk), .rst(rst), .rx(uart_rx), .data(rx_data), .valid(rx_valid));

    uart_tx #(.CLK_HZ(CLK_HZ), .BAUD(BAUD)) u_tx (
        .clk(clk), .rst(rst), .data(tx_data), .start(tx_start),
        .ready(tx_ready), .tx(uart_tx));

    demo_ctrl #(.CLK_HZ(CLK_HZ), .MAX_LEN(MAX_LEN)) u_ctrl (
        .clk(clk), .rst(rst),
        .rx_data(rx_data), .rx_valid(rx_valid),
        .tx_data(tx_data), .tx_start(tx_start), .tx_ready(tx_ready),
        .st_session(st_session), .st_crypto(st_crypto), .st_counter(st_counter));

    assign rx_pulse = rx_valid;
    assign tx_pulse = tx_start;
endmodule
`default_nettype wire
