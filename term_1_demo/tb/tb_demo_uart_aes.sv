// ============================================================================
// tb_demo_uart_aes : self-checking testbench for the term-1 demo.
//
// Drives demo_top_cmod_a7 (12 MHz, 115200 baud, exactly as on the board)
// through its UART pin with the conversation in demo_vectors.txt (made by
// host/gen_tb_vectors.py from the independent Python AES-GCM) and compares
// every byte the FPGA sends back. Stops with $fatal on any mismatch and
// prints TEST PASSED at the end.
//
// Plusarg: +VEC=<path to demo_vectors.txt>
// ============================================================================
`timescale 1ns/1ps
module tb_demo_uart_aes;
    localparam real CLK_NS = 1.0e9 / 12.0e6;
    localparam real BIT_NS = 1.0e9 / 115200.0;

    logic       clk = 1'b0;
    logic [1:0] btn = 2'b00;
    logic       to_fpga = 1'b1;
    wire        from_fpga;
    wire [1:0]  led;
    wire        led0_r, led0_g, led0_b;

    always #(CLK_NS / 2.0) clk = ~clk;

    demo_top_cmod_a7 dut (
        .sysclk(clk), .btn(btn), .uart_txd_in(to_fpga), .uart_rxd_out(from_fpga),
        .led(led), .led0_r(led0_r), .led0_g(led0_g), .led0_b(led0_b));

    // ------------------------------------------------- laptop -> FPGA bytes
    task automatic send_byte(input byte unsigned b);
        to_fpga = 1'b0; #(BIT_NS);                      // start bit
        for (int i = 0; i < 8; i++) begin
            to_fpga = b[i]; #(BIT_NS);                  // LSB first
        end
        to_fpga = 1'b1; #(BIT_NS);                      // stop bit
    endtask

    // ------------------------------------------ FPGA -> laptop, always on
    byte unsigned rxq[$];
    initial begin
        forever begin
            byte unsigned b;
            @(negedge from_fpga);
            #(BIT_NS / 2.0);
            if (from_fpga !== 1'b0) $fatal(1, "glitch: start bit not low in its middle");
            for (int i = 0; i < 8; i++) begin
                #(BIT_NS);
                b[i] = from_fpga;
            end
            #(BIT_NS);
            if (from_fpga !== 1'b1) $fatal(1, "framing error: stop bit not high");
            rxq.push_back(b);
        end
    end

    task automatic expect_byte(input byte unsigned want, input int idx, input int line_no);
        realtime t0 = $realtime;
        while (rxq.size() == 0) begin
            #(BIT_NS);
            if ($realtime - t0 > 20.0e6) $fatal(1, "line %0d byte %0d: no reply within 20 ms", line_no, idx);
        end
        begin
            byte unsigned got = rxq.pop_front();
            if (got !== want)
                $fatal(1, "line %0d byte %0d: got %02x, expected %02x", line_no, idx, got, want);
        end
    endtask

    function automatic int hexval(input byte c);
        if (c >= "0" && c <= "9") return c - "0";
        if (c >= "a" && c <= "f") return c - "a" + 10;
        return c - "A" + 10;
    endfunction

    // ------------------------------------------------------------ script
    initial begin
        string path, line, op, hex;
        int fd, line_no = 0, n_send = 0, n_expect = 0;

        if (!$value$plusargs("VEC=%s", path)) path = "demo_vectors.txt";
        fd = $fopen(path, "r");
        if (fd == 0) $fatal(1, "cannot open %s", path);

        #(20_000);                                      // power-on reset done
        if (led[0] !== 1'b0) $fatal(1, "session LED on after reset");

        while ($fgets(line, fd)) begin
            line_no++;
            if (line.len() < 4) continue;
            if ($sscanf(line, "%s %s", op, hex) != 2) $fatal(1, "bad line %0d", line_no);
            if (op == "WAIT") begin
                #(hex.atoi() * 1000.0);
            end else begin
                for (int i = 0; i < hex.len() / 2; i++) begin
                    byte unsigned b = 8'(hexval(hex[2*i]) * 16 + hexval(hex[2*i+1]));
                    if (op == "SEND") send_byte(b);
                    else if (op == "EXPECT") expect_byte(b, i, line_no);
                    else $fatal(1, "unknown op %s", op);
                end
                if (op == "SEND") n_send++; else n_expect++;
            end
        end
        $fclose(fd);

        #(5 * 10 * BIT_NS);
        if (rxq.size() != 0) $fatal(1, "%0d unexpected extra bytes from the FPGA", rxq.size());
        if (led[0] !== 1'b1) $fatal(1, "session LED off at the end");

        // reset button: session must be forgotten (ENCRYPT refused again)
        btn[0] = 1'b1; #(1000); btn[0] = 1'b0; #(30_000);
        if (led[0] !== 1'b0) $fatal(1, "session LED still on after reset");
        send_byte(8'hA5); send_byte(8'h02); send_byte(8'h00); send_byte(8'h01); send_byte(8'h41);
        expect_byte(8'h5A, 0, 0); expect_byte(8'hEE, 1, 0);
        expect_byte(8'h00, 2, 0); expect_byte(8'h01, 3, 0); expect_byte(8'h02, 4, 0);

        $display("%0d frames sent, %0d replies checked byte by byte", n_send, n_expect);
        $display("TEST PASSED");
        $finish;
    end
endmodule
