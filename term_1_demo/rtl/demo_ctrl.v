`default_nettype none
// ============================================================================
// demo_ctrl
// ----------------------------------------------------------------------------
// Purpose : Term-1 demo controller. Receives framed commands from the laptop
//           over the UART, runs them on the project's aes_gcm core and sends
//           the result back. The key lives only inside the FPGA; it never
//           crosses the USB cable.
//
//   Laptop -> FPGA frame : A5 | cmd | len_hi | len_lo | payload[len]
//   FPGA -> laptop frame : 5A | rsp | len_hi | len_lo | payload[len]
//
//   cmd 0x01 SESSION  payload = session_id (3 B). Counter := 0.
//                     reply 0x81, no payload.
//   cmd 0x02 ENCRYPT  payload = plaintext (1..MAX_LEN B).
//                     reply 0x82, payload = header (18 B) | ciphertext | tag (16 B)
//                     header = magic 5256 | kind 01 | session_id | 0000 | 0000 | counter
//                     IV     = 01 | session_id | counter   (project brief §5.2)
//                     AAD    = header                       (project brief §5.1)
//                     The counter then goes up by 1, so no IV ever repeats
//                     within a session.
//   cmd 0x03 ECB      payload = one 16 B block. reply 0x83, payload = AES_K(block)
//                     (self-test: with the demo key this is FIPS-197 C.1)
//   errors            reply 0xEE, payload = 1 code byte:
//                     01 bad command or length, 02 ENCRYPT before SESSION
//
//   A frame whose bytes stop arriving for ~50 ms is dropped (resync).
//   ENCRYPT is refused until a SESSION command has been received since reset:
//   otherwise a reset FPGA would restart at counter 0 and reuse IVs.
//
// Ports   : clk, rst            system clock; synchronous active-high reset
//           rx_data, rx_valid   bytes from uart_rx
//           tx_data, tx_start   byte to uart_tx (1-cycle request)
//           tx_ready            uart_tx is idle
//           st_session          a session is active
//           st_crypto           the AES-GCM core is running (pulse train)
//           st_counter          low byte of the packet counter
//
// Latency : a 256 B message takes ~2.6k cycles in aes_gcm; the UART transfer
//           (115200 baud: ~25 ms each way) dominates.
// ============================================================================
module demo_ctrl #(
    parameter         CLK_HZ  = 12_000_000,
    parameter         MAX_LEN = 256,                       // multiple of 16
    parameter [127:0] KEY     = 128'h000102030405060708090a0b0c0d0e0f,
    parameter [15:0]  MAGIC   = 16'h5256                   // "RV"
) (
    input  wire       clk,
    input  wire       rst,
    input  wire [7:0] rx_data,
    input  wire       rx_valid,
    output reg  [7:0] tx_data,
    output reg        tx_start,
    input  wire       tx_ready,
    output wire       st_session,
    output wire       st_crypto,
    output wire [7:0] st_counter
);
    localparam integer NBLK    = MAX_LEN / 16;
    localparam [23:0]  TIMEOUT = CLK_HZ / 20;              // 50 ms
    localparam [15:0]  MAXL    = MAX_LEN;

    localparam [7:0] SYNC_IN = 8'hA5, SYNC_OUT = 8'h5A;
    localparam [7:0] C_SESSION = 8'h01, C_ENCRYPT = 8'h02, C_ECB = 8'h03;
    localparam [7:0] R_ERR = 8'hEE;

    localparam [3:0] S_SYNC  = 4'd0,  S_CMD   = 4'd1,  S_LENH  = 4'd2,
                     S_LENL  = 4'd3,  S_PAY   = 4'd4,  S_FLUSH = 4'd5,
                     S_EXEC  = 4'd6,  S_GCM   = 4'd7,  S_TX    = 4'd8;
    reg [3:0] state;

    // ---------------------------------------------------------------- data
    reg [127:0] mem [0:NBLK-1];      // message buffer, ciphertext written in place
    reg [127:0] asm_r;               // assembles 16 received bytes into a block
    reg [7:0]   cmd;
    reg [15:0]  len;                 // payload length of the received frame
    reg [15:0]  pidx;                // payload byte index
    reg [23:0]  sid;
    reg [63:0]  ctr;
    reg         have_session;
    reg [23:0]  idle_cnt;

    reg [7:0]   rsp;                 // reply code
    reg [15:0]  rsp_len;             // reply payload length
    reg [7:0]   err_code;
    reg [15:0]  tidx;                // reply byte index (incl. 4-byte frame header)
    reg [127:0] tag_r;

    wire [143:0] hdr = {MAGIC, 8'h01, sid, 16'd0, 16'd0, ctr};
    wire [95:0]  iv  = {8'h01, sid, ctr};

    // ------------------------------------------------------------- aes_gcm
    reg         g_start, g_ecb;
    reg  [5:0]  fi, oi;              // feed index / output block index
    reg  [5:0]  nfeed;
    wire        g_ready, g_in_ready, g_out_valid, g_done;
    wire [127:0] g_out_data, g_tag;
    wire        g_in_valid = (state == S_GCM) && (fi < nfeed);
    wire [127:0] g_in_data = (fi == 6'd0) ? hdr[143:16] :
                             (fi == 6'd1) ? {hdr[15:0], 112'd0} :
                                            mem[fi - 6'd2];

    aes_gcm u_gcm (
        .clk(clk), .rst(rst),
        .start(g_start), .decrypt(1'b0), .ecb(g_ecb),
        .key(KEY), .iv(iv),
        .aad_len(16'd18), .txt_len(len),
        .ready(g_ready),
        .in_valid(g_in_valid), .in_ready(g_in_ready), .in_data(g_in_data),
        .out_valid(g_out_valid), .out_ready(1'b1), .out_data(g_out_data),
        .done(g_done), .tag(g_tag), .tag_in(128'd0), .tag_match()
    );

    // ------------------------------------------------------ reply byte mux
    wire [15:0]  p      = tidx - 16'd4;              // payload byte index
    wire [15:0]  pm     = p - 16'd18;                // index into the message
    wire [15:0]  pt_    = pm - len;                  // index into the tag (ENCRYPT)
    wire [143:0] hdr_sh = hdr << {p[4:0], 3'b000};
    wire [127:0] msg_sh = mem[pm[9:4]] << {pm[3:0], 3'b000};
    wire [127:0] tag_sh = tag_r << {((rsp == 8'h83) ? p[3:0] : pt_[3:0]), 3'b000};
    reg  [7:0]   tx_byte;
    always @(*) begin
        tx_byte = 8'h00;
        case (tidx)
            16'd0:   tx_byte = SYNC_OUT;
            16'd1:   tx_byte = rsp;
            16'd2:   tx_byte = rsp_len[15:8];
            16'd3:   tx_byte = rsp_len[7:0];
            default: begin
                if (rsp == R_ERR)                  tx_byte = err_code;
                else if (rsp == 8'h83)             tx_byte = tag_sh[127:120];
                else if (p < 16'd18)               tx_byte = hdr_sh[143:136];
                else if (pm < len)                 tx_byte = msg_sh[127:120];
                else                               tx_byte = tag_sh[127:120];
            end
        endcase
    end

    // --------------------------------------------------------------- FSM
    wire [15:0] len_now = {len[15:8], rx_data};      // length once LENL arrives
    wire        rx_frame = (state == S_CMD) || (state == S_LENH) ||
                           (state == S_LENL) || (state == S_PAY);
    wire [4:0]  rem_b    = 5'd16 - {1'b0, len[3:0]}; // bytes missing in the last block

    always @(posedge clk) begin
        g_start  <= 1'b0;
        tx_start <= 1'b0;
        if (rst) begin
            state        <= S_SYNC;
            cmd          <= 8'd0;
            len          <= 16'd0;
            pidx         <= 16'd0;
            asm_r        <= 128'd0;
            sid          <= 24'd0;
            ctr          <= 64'd0;
            have_session <= 1'b0;
            idle_cnt     <= 24'd0;
            rsp          <= 8'd0;
            rsp_len      <= 16'd0;
            err_code     <= 8'd0;
            tidx         <= 16'd0;
            tag_r        <= 128'd0;
            g_ecb        <= 1'b0;
            fi           <= 6'd0;
            oi           <= 6'd0;
            nfeed        <= 6'd0;
            tx_data      <= 8'd0;
        end else begin
            // inter-byte timeout while a frame is being received
            if (rx_frame && !rx_valid) begin
                if (idle_cnt == TIMEOUT) state <= S_SYNC;
                else                           idle_cnt <= idle_cnt + 24'd1;
            end else begin
                idle_cnt <= 24'd0;
            end

            case (state)
                S_SYNC: if (rx_valid && rx_data == SYNC_IN) state <= S_CMD;

                S_CMD: if (rx_valid) begin
                    cmd   <= rx_data;
                    state <= S_LENH;
                end

                S_LENH: if (rx_valid) begin
                    len[15:8] <= rx_data;
                    state     <= S_LENL;
                end

                S_LENL: if (rx_valid) begin
                    len  <= len_now;
                    pidx <= 16'd0;
                    if ((cmd == C_SESSION && len_now == 16'd3) ||
                        (cmd == C_ECB     && len_now == 16'd16) ||
                        (cmd == C_ENCRYPT && len_now != 16'd0 &&
                         len_now <= MAXL)) begin
                        state <= S_PAY;
                    end else begin
                        // bad frame: reply with an error; any payload bytes
                        // that follow are skipped by the sync search
                        err_code <= 8'h01;
                        rsp      <= R_ERR;
                        rsp_len  <= 16'd1;
                        tidx     <= 16'd0;
                        state    <= S_TX;
                    end
                end

                S_PAY: if (rx_valid) begin
                    asm_r <= {asm_r[119:0], rx_data};
                    pidx  <= pidx + 16'd1;
                    if (pidx[3:0] == 4'hF)
                        mem[pidx[9:4]] <= {asm_r[119:0], rx_data};
                    if (pidx == len - 16'd1)
                        state <= (pidx[3:0] == 4'hF) ? S_EXEC : S_FLUSH;
                end

                // last block was partial: left-align it (byte 0 in [127:120])
                S_FLUSH: begin
                    mem[len[9:4]] <= asm_r << {rem_b, 3'b000};
                    state         <= S_EXEC;
                end

                S_EXEC: begin
                    tidx <= 16'd0;
                    if (cmd == C_SESSION) begin
                        sid          <= asm_r[23:0];
                        ctr          <= 64'd0;
                        have_session <= 1'b1;
                        rsp          <= 8'h81;
                        rsp_len      <= 16'd0;
                        state        <= S_TX;
                    end else if (cmd == C_ENCRYPT && !have_session) begin
                        err_code <= 8'h02;
                        rsp      <= R_ERR;
                        rsp_len  <= 16'd1;
                        state    <= S_TX;
                    end else if (g_ready) begin
                        g_ecb   <= (cmd == C_ECB);
                        g_start <= 1'b1;
                        fi      <= (cmd == C_ECB) ? 6'd2 : 6'd0;
                        nfeed   <= (cmd == C_ECB) ? 6'd3
                                   : 6'd2 + len[9:4] + {5'd0, |len[3:0]};
                        oi      <= 6'd0;
                        state   <= S_GCM;
                    end
                end

                S_GCM: begin
                    if (g_in_valid && g_in_ready) fi <= fi + 6'd1;
                    if (g_out_valid) begin
                        mem[oi[4:0]] <= g_out_data;          // ciphertext in place
                        oi           <= oi + 6'd1;
                    end
                    if (g_done) begin
                        tag_r   <= g_tag;
                        rsp     <= g_ecb ? 8'h83 : 8'h82;
                        rsp_len <= g_ecb ? 16'd16 : 16'd34 + len;
                        state   <= S_TX;
                    end
                end

                S_TX: begin
                    if (tx_ready && !tx_start) begin
                        if (tidx == rsp_len + 16'd4) begin
                            if (rsp == 8'h82) ctr <= ctr + 64'd1;  // next IV
                            state <= S_SYNC;
                        end else begin
                            tx_data  <= tx_byte;
                            tx_start <= 1'b1;
                            tidx     <= tidx + 16'd1;
                        end
                    end
                end

                default: state <= S_SYNC;
            endcase
        end
    end

    assign st_session = have_session;
    assign st_crypto  = (state == S_GCM);
    assign st_counter = ctr[7:0];
endmodule
`default_nettype wire
