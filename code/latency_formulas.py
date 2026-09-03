#!/usr/bin/env python3
"""
Closed-form latency formulas for each physical layer in PhysicalLayer.md,
parameterized by N = number of motor boards (A0..A_{N-1}, A_{N-1} = leaf).

All formulas were derived by hand from the Mermaid gantt diagrams in the
wiki page for the N=3 case, then generalized algebraically. Two of the
trickier ones (1G-BaseT1-backbone control, which is quadratic in N because
of compounding store-and-forward delay, and switchless-Ethernet status,
which has the most intricate gap/TDMA logic) are cross-checked below
against an independent step-by-step simulation that walks the same
dependency chain the diagram encodes, rather than trusting the algebra
alone.

Units: nanoseconds throughout (matches the "1 chart-second = 1 real
nanosecond" convention used in the diagrams).
"""

# ---------------------------------------------------------------------------
# Shared building blocks
# ---------------------------------------------------------------------------

def frame_bytes(N):
    """Ethernet frame carrying N x 20-byte control messages: preamble(7) +
    SFD(1) + dstMAC(6) + srcMAC(6) + EtherType(2) + payload(20N) + CRC(4) +
    IFG(12) = 38 + 20N bytes."""
    return 38 + 20 * N

def frame_ns_100M(N):
    return 80 * frame_bytes(N)   # 100 MBit/s -> 80 ns/byte

def frame_ns_1G(N):
    return 8 * frame_bytes(N)    # 1 GBit/s -> 8 ns/byte


# ---------------------------------------------------------------------------
# 1. UART (RS-485 / RS-422) -- shared by both, same latency
# ---------------------------------------------------------------------------

def uart_control(N):
    # AG: C -> P(3000) -> N x 20000ns messages -> each board: P(3000) -> C
    return 20000 * N + 6000

def uart_status(N):
    # each board in turn: P(3000) + msg(20000) + BREAK(2000) = 25000,
    # chained N times, then AG: P(3000) -> S
    return 25000 * N + 3000


# ---------------------------------------------------------------------------
# 2. EtherCAT 100-BaseT1 (single frame loop, MII)
# ---------------------------------------------------------------------------

def ethercat_control(N):
    return 2920 * N + 5735

def ethercat_status(N):
    return 4240 * N + 8735

SPI_OVERHEAD = 9600  # flat, per-board SPI transfer, doesn't scale with N

def ethercat_control_spi(N):
    return ethercat_control(N) + SPI_OVERHEAD

def ethercat_status_spi(N):
    return ethercat_status(N) + SPI_OVERHEAD


# ---------------------------------------------------------------------------
# 3. Ethernet 100-BaseT1, switched (cut-through switches, MII)
# ---------------------------------------------------------------------------

def switched_control(N):
    return 4680 * N + 10800

def switched_status(N):
    return 4640 * N + 9080


# ---------------------------------------------------------------------------
# 4. Ethernet 1G-BaseT1 backbone / 100MBit MII to MCU (store-and-forward)
# ---------------------------------------------------------------------------

def backbone_1g_control(N):
    return 160 * N * N + 3064 * N + 9344

def backbone_1g_status(N):
    return 464 * N + 11640


# ---------------------------------------------------------------------------
# 5. Switchless Ethernet 100-BaseT1 (back-to-back rev-MII PHYs, TDMA)
# ---------------------------------------------------------------------------

def switchless_control(N):
    return 2774 * N + 8881

def switchless_status(N):
    return 5862 * N + 5793


# ---------------------------------------------------------------------------
# Independent simulations, to validate the two trickiest closed forms
# ---------------------------------------------------------------------------

def backbone_1g_control_sim(N):
    """Step through the AG -> A0 -> ... -> A_{N-1} store-and-forward relay
    chain exactly as the diagram's `after` dependencies do."""
    P, RX, TX = 3000, 400, 600
    txAG = P + frame_ns_1G(N) + TX
    prev_tx = txAG
    c_ready = []
    for k in range(N):
        rx = prev_tx + RX
        eth = rx + frame_ns_1G(N)
        # own MCU-ready path (parallel branch)
        mcu_frame = eth + frame_ns_100M(N)
        c_ready.append(mcu_frame + P)
        if k < N - 1:
            prev_tx = eth + TX
    return max(c_ready)


def switchless_status_sim(N):
    """Step through the switchless TDMA status chain: staggered per-board
    'wait', own send, and AG's fixed-cadence aggregation."""
    P, TX_up = 3000, 207
    own_tx0 = 0 * 4640 + P + TX_up  # OWN(0), A0's own-chain TX completion
    # AG receives from A0 with a fixed cadence: RX(808) + segment(4640),
    # separated by a fixed 414ns gap, N times, starting from A0's own TX.
    RX_ag, SEG, GAP, P_ag = 808, 4640, 414, 3000
    t = own_tx0
    for i in range(N):
        t = t + RX_ag + SEG
        if i < N - 1:
            t += GAP
    return t + P_ag


# ---------------------------------------------------------------------------
# Run + validate
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    Ns = range(3, 16)

    print("Validating closed forms against independent simulation...")
    for N in Ns:
        cf = backbone_1g_control(N)
        sim = backbone_1g_control_sim(N)
        assert cf == sim, f"1G backbone control mismatch at N={N}: cf={cf} sim={sim}"
    print("  1G-BaseT1 backbone control: OK for N=3..15")

    for N in Ns:
        cf = switchless_status(N)
        sim = switchless_status_sim(N)
        assert cf == sim, f"switchless status mismatch at N={N}: cf={cf} sim={sim}"
    print("  Switchless Ethernet status: OK for N=3..15")

    # Sanity check against the numbers already published in PhysicalLayer.md for N=3
    checks = {
        "UART control":            (uart_control(3), 66000),
        "UART status":             (uart_status(3), 78000),
        "EtherCAT control":        (ethercat_control(3), 14495),
        "EtherCAT status":         (ethercat_status(3), 21455),
        "EtherCAT+SPI control":    (ethercat_control_spi(3), 24095),
        "EtherCAT+SPI status":     (ethercat_status_spi(3), 31055),
        "Switched control":        (switched_control(3), 24840),
        "Switched status":         (switched_status(3), 23000),
        "1G backbone control":     (backbone_1g_control(3), 19976),
        "1G backbone status":      (backbone_1g_status(3), 13032),
        "Switchless control":      (switchless_control(3), 17203),
        "Switchless status":       (switchless_status(3), 23379),
    }
    print("\nCross-check against N=3 values already in the document:")
    for name, (got, expected) in checks.items():
        status = "OK" if got == expected else "MISMATCH"
        print(f"  {name:24s} got={got:7d}  expected={expected:7d}  [{status}]")
        assert got == expected, f"{name}: {got} != {expected}"

    layers = [
        ("UART (RS-485 / RS-422)",                     uart_control,          uart_status),
        ("EtherCAT 100-BaseT1, w/o SPI",                ethercat_control,      ethercat_status),
        ("EtherCAT 100-BaseT1, with SPI",               ethercat_control_spi,  ethercat_status_spi),
        ("Ethernet 100-BaseT1 (switched)",              switched_control,      switched_status),
        ("Ethernet 1G-BaseT1 backbone / 100M to MCU",   backbone_1g_control,   backbone_1g_status),
        ("Switchless Ethernet 100-BaseT1",              switchless_control,    switchless_status),
    ]

    print("\nLatency (us) for N = 3..15 -- command / status / sum:")
    header = "N".rjust(3) + "".join(f"{name[:18]:>26s}" for name, _, _ in layers)
    print(header)
    for N in Ns:
        row = f"{N:3d}"
        for _, cfun, sfun in layers:
            c, s = cfun(N) / 1000, sfun(N) / 1000
            row += f"{c:7.1f}/{s:<7.1f}={c+s:5.1f}"
        print(row)

    # Write CSV (command, status, and sum per layer) for the Mermaid diagram
    import csv
    with open("latency_results.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["N"] + [f"{name} ({kind})" for name, _, _ in layers for kind in ("cmd", "status", "sum")])
        for N in Ns:
            row = [N]
            for _, cfun, sfun in layers:
                c, s = round(cfun(N) / 1000, 2), round(sfun(N) / 1000, 2)
                row += [c, s, round(c + s, 2)]
            w.writerow(row)
    print("\nWrote latency_results.csv")
