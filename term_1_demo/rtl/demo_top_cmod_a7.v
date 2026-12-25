`default_nettype none
// ============================================================================
// demo_top_cmod_a7
// ----------------------------------------------------------------------------
// Purpose : Term-1 demo on the Cmod A7-35T (12 MHz clock, USB-UART on the
//           board's micro-USB port). The logic runs straight from 12 MHz:
//           a 256 B message still encrypts in ~0.2 ms.
//
// LEDs    : LED1 (led[0])  session active
//           LED2 (led[1])  AES-GCM core running
//           RGB blue       byte received from the laptop
//           RGB green      byte sent to the laptop
//           (the RGB LED is active low)
// Button  : BTN0 (btn[0]) reset. After a reset the FPGA refuses ENCRYPT
//           until the laptop starts a new session (no IV reuse).
// ============================================================================
module demo_top_cmod_a7 (
    input  wire       sysclk,        // 12 MHz, pin L17
    input  wire [1:0] btn,
    input  wire       uart_txd_in,   // from the USB-UART bridge
    output wire       uart_rxd_out,  // to the USB-UART bridge
    output wire [1:0] led,
    output wire       led0_r,
    output wire       led0_g,
    output wire       led0_b
);
    localparam CLK_HZ = 12_000_000;

    reg [1:0] btn_s = 2'b00;
    reg [7:0] por   = 8'hFF;
    reg       rst   = 1'b1;
    always @(posedge sysclk) begin
        btn_s <= {btn_s[0], btn[0]};
        if (por != 8'd0) por <= por - 8'd1;
        rst <= (por != 8'd0) || btn_s[1];
    end

    wire       st_session, st_crypto, rx_p, tx_p, rx_led, tx_led;
    wire [7:0] st_counter;

    demo_uart_aes #(.CLK_HZ(CLK_HZ)) u_demo (
        .clk(sysclk), .rst(rst), .uart_rx(uart_txd_in), .uart_tx(uart_rxd_out),
        .st_session(st_session), .st_crypto(st_crypto), .st_counter(st_counter),
        .rx_pulse(rx_p), .tx_pulse(tx_p));

    led_stretch #(.HOLD(CLK_HZ / 5))  u_l1 (.clk(sysclk), .rst(rst), .pulse(st_crypto), .led(led[1]));
    led_stretch #(.HOLD(CLK_HZ / 20)) u_lb (.clk(sysclk), .rst(rst), .pulse(rx_p),      .led(rx_led));
    led_stretch #(.HOLD(CLK_HZ / 20)) u_lg (.clk(sysclk), .rst(rst), .pulse(tx_p),      .led(tx_led));

    assign led[0] = st_session;
    assign led0_r = 1'b1;            // off
    assign led0_g = !tx_led;
    assign led0_b = !rx_led;
endmodule
`default_nettype wire
