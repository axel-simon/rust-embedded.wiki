# Physical Implementation of Communication Links

This section explores physical media, like UART and Ethernet topologies, to connect a set of motor controllers. This article focusses on the question of keeping the transmission delays low as motivated in the section on [communication](CommunicationSetup.md).

Assume the following robot hardware:

![Robot Hardware Setup](images/Robot%20Host%20and%20Embedded.drawio.svg)

This page details how the connection between the "aggregate controller" and the motor boards of one robot limb can be implemented. For the sake of argument, we assume that the control message and the status message require 16 bytes of payload. These messages form the high-priority traffic. Assume that the control loop of the aggregate controller runs at 1kHz. As such, we compute the remaining bandwidth when sending one control and one status message per 1ms control period, which provides the maximum data rate for sensors and low-priority traffic. For UART transports, we assume an overhead for high-priority traffic of 4 bytes per message (e.g. length, ID, 2-byte CRC).

## Using RS-485 to Control Motors

A connection that is simple is an RS-485 bus where a single twisted-pair is needed to connect the motor boards to the aggregate controller.

![RS-485](images/RS-485.drawio.svg)

Sending one byte over a UART link takes at least 10 bit times (a start bit, 8 data bits, and a stop bit), and the MCU must assert a `TX_EN` signal whenever it's transmitting — something the hardware generally provides for free. Because RS-485 is a shared, half-duplex bus, UARTs need a way to delineate frames from different nodes: a BREAK — a signal level held longer than any legal byte — can be sent and detected by most MCUs, so the aggregate controller can send one to mark the switch from one node's frame to the next.

At 10MBaud, with no parity or other overhead, every byte still costs 10 bit times, so the achievable data rate is 1MB/s, i.e. 1kB/s per 1ms control period. The three high-priority messages (16+4 = 20 bytes each) leave 940 bytes of that budget for low-priority traffic, minus the time for emitting BREAKs that are needed to keep frames from different MCUs apart. When allocating a conservative 40 bytes for BREAKs, 900 bytes of low-priority traffic is achievable per period.

The following diagram depicts the transfer of the command message: Once the aggregate controller (AG) has composed a new command message `C`, we assume that 3µs of MCU processing time `P` elapses before the three control commands are emitted on the wire. The commands are finialized by signalling a BREAK. After the BREAK, the AG can send low-priority traffic. Each board controller reacts to the BREAK by draining its UART input and extracting the control message which, again, takes `P` time. Each controller then applies the new control command `C`.

```mermaid
%%{init: {
    'gantt': {'displayMode': 'compact'},
    'themeVariables': {
        'activeTaskBkgColor': 'transparent',
        'activeTaskBorderColor': 'transparent',
        'critBkgColor': 'rgba(128,128,128,0.2)',
        'critBorderColor': 'transparent',
        'sectionBkgColor': '#dbe9ff',
        'sectionBkgColor2': '#ffe8cf',
        'altSectionBkgColor': '#e6f7e0'}}}%%
gantt
    title RS-485/RS-422: Control Message from Aggregate Controller to all three Motor Boards
    dateFormat X
    axisFormat %s

    section AG
    C                 :milestone, cAG, 0, 0s
    P                 :crit, gAG, after cAG, 3000s
    A0 message        :msgA0, after gAG, 20000s
    A1 message        :msgA1, after msgA0, 20000s
    A2 message        :msgA2, after msgA1, 20000s
    B                 :brk, after msgA2, 2000s
    low-priority      :lp, after brk, 30000s

    section A0
    P                 :crit, gA0, after msgA2, 3000s
    C                 :milestone, cA0, after gA2, 0s

    section A1
    P                 :crit, gA1, after msgA2, 3000s
    C                 :milestone, cA1, after gA2, 0s

    section A2
    P                 :crit, gA2, after msgA2, 3000s
    C                 :milestone, cA2, after gA2, 0s
```

The status direction runs the other way: all three boards sample at once, then take turns on the same bus. The sample is placed into a status message, taking `P` time, then the first board sends its status message. Other boards count BREAKs to determine when to send. The aggregate controller drains its UART input and updates the status `S` when observing the BREAK of the last motor controller A2. After these high-priority messages, controller board A1 is allowed to send low-priority traffic that it ends with another BREAK that the aggregate controller uses as a signal to drain the UART input.

```mermaid
%%{init: {
    'gantt': {'displayMode': 'compact'},
    'themeVariables': {
        'activeTaskBkgColor': 'transparent',
        'activeTaskBorderColor': 'transparent',
        'critBkgColor': 'rgba(128,128,128,0.2)',
        'critBorderColor': 'transparent',
        'sectionBkgColor': '#dbe9ff',
        'sectionBkgColor2': '#ffe8cf',
        'altSectionBkgColor': '#e6f7e0'}}}%%
gantt
    title RS-485/RS-422: Status Messages from all three motor boards to Aggregate Controller
    dateFormat X
    axisFormat %s

    section A0
    S                 :milestone, sA0, 0, 0s
    P                 :crit, pA0, after sA0, 3000s
    A0 message        :msgA0, after pA0, 20000s
    B                 :brkA0, after msgA0, 2000s

    section A1
    S                 :milestone, sA1, 0, 0s
    P               :crit, pA1, after brkA0, 3000s
    A1 message        :msgA1, after pA1, 20000s
    B                 :brkA1, after msgA1, 2000s

    section A2
    S                 :milestone, sA2, 0, 0s
    P               :crit, pA2, after brkA1, 3000s
    A2 message        :msgA2, after pA2, 20000s
    B                 :brkA2, after msgA2, 2000s

    section AG
    P                 :crit, gAG, after brkA2, 3000s
    S                 :milestone, sAG, after gAG, 0s

    section A1 (low-priority)
    P               :crit, gLpA1, after brkA2, 3000s
    low-priority      :lpA1, after gLpA1, 30000s
    B                 :lpbrkA1, after lpA1, 2000s
```

## Using RS-422 to Control Motors

By using two twisted pair cables, more low-priority data can be sent but the latency does not change — the control- and status-message timing charts in the RS-485 section above apply here unchanged, since splitting the traffic onto two dedicated pairs only means the two directions no longer have to share time with each other.

![RS-422](images/RS-422.drawio.svg)

Splitting the single RS-485 pair into two dedicated pairs — one downstream, one upstream — removes the need to time-share one pair between both directions.
The timing for the high-priority messages does not change, but the low-priority traffic sent by the aggregate controller does not have to stop when the first motor board starts sending its status; symmetrically, a motor board does not have to stop its low-priority traffic when the aggregate controller starts sending the next control message. In other words, the amount of low priority traffic is increased from 900 bytes/period for a single pair to two times 900 bytes/period with two pairs.

One downside is that motor boards cannot easily count the number of BREAKs emitted by other motor controller. The status messages from motor controllers must be sent based on time or the hardware has to be enhanced to detect BREAKs on the bus going to the aggregate controller.

## Ethernet Physical Medium

For motor control, 100MBit/s ("Fast Ethernet") is sufficient for throughput, but 1GBit/s ("Gigabit Ethernet") is of interest to reduce latency rather than to add bandwidth. Fast Ethernet can be carried over 100Base-T, the standard every off-the-shelf computer supports, which needs two twisted pairs (4 wires), or over 100Base-T1, an automotive standard that packs both directions onto a single twisted pair (2 wires). Gigabit Ethernet can likewise be carried over 1000Base-T, which needs four twisted pairs (8 wires) and is unattractive to route through the flexible, tight space of a robot limb, or over 1000Base-T1, which needs only a single twisted pair. All of these physical layers can deliver a small amount of power alongside the data — enough to supply the digital logic of a motor controller board — which is useful because it means the high-power motor supply can stay on a separate cable whose power can be cut as a safety mechanism without also losing the ability to talk to the board.

At the board level, PHYs connect to MCUs, Ethernet switches, or EtherCAT controllers through a media-independent interface. The main variants trade data width and clocking for pin count: MII carries 4 bits per direction over separate transmit/receive clocks (TXD[3:0], TX_EN, TX_CLK, RXD[3:0], RX_DV, RX_CLK — 12 wires); RMII halves the data width to 2 bits per direction and shares a single reference clock (TXD[1:0], TX_EN, RXD[1:0], CRS_DV, REF_CLK — 7 wires); RGMII keeps MII's 4-bit width but doubles the data rate per pin by clocking on both clock edges, folding the enable/error signals into combined TX_CTL/RX_CTL lines (TXD[3:0], TX_CTL, TXC, RXD[3:0], RX_CTL, RXC — 12 wires); and SGMII abandons a parallel bus altogether for a serialized differential link (TX+/TX-, RX+/RX-, plus an optional shared reference clock — 4 wires), the natural choice once gigabit speeds make a wide parallel bus impractical to route. Reverse MII (rev-MII) is the same 12-wire pinout as MII with the PHY's TXD/RXD roles swapped, which is how two PHYs can be wired directly to each other — one in each mode — without a MAC or switch chip translating between them; the switchless design later in this document relies on exactly that.

The latency a PHY adds is largely a function of how much work it has to do to encode and decode the signal on the wire: 100Base-T uses a comparatively simple line code and so incurs a smaller delay than 100Base-T1, whose single-pair, full-duplex operation needs more involved encoding and echo cancellation. Part of the remaining, variable delay comes from clocking: each PHY runs off its own local oscillator, and most Ethernet PHYs allow that oscillator to drift by up to 100ppm from nominal. If a transmitting PHY's clock is 100ppm fast and the receiving PHY's clock is 100ppm slow (or vice versa), a jumbo frame of 16KiB can take up to 256ns longer or shorter to arrive than nominal — and the PHY has to budget for that worst case to guarantee the the remainding frame can be fully received before the forwarding pipeline needs to output the end of the frame.

Concrete numbers bear this out — maximum latency per interface, taken from the datasheets of one representative PHY per medium: 100-BaseT1 from NXP's TJA1103, 100-BaseT from Analog Devices' ADIN1200, and 1G-BaseT1 from TI's DP83TG720S-Q1 (RS-FEC bypass mode):

<table>
<thead>
<tr><th rowspan="2">Interface</th><th colspan="3">Transmit latency (max)</th><th colspan="3">Receive latency (max)</th></tr>
<tr><th>100-BaseT1</th><th>100-BaseT</th><th>1G-BaseT1</th><th>100-BaseT1</th><th>100-BaseT</th><th>1G-BaseT1</th></tr>
</thead>
<tbody>
<tr><td>MII</td><td>207 ns</td><td>52 ns</td><td>—</td><td>808 ns</td><td>248 ns</td><td>—</td></tr>
<tr><td>rev-MII</td><td>366 ns</td><td>—</td><td>—</td><td>987 ns</td><td>—</td><td>—</td></tr>
<tr><td>RMII</td><td>486 ns</td><td>—</td><td>—</td><td>1047 ns</td><td>—</td><td>—</td></tr>
<tr><td>RGMII</td><td>526 ns</td><td>124 ns</td><td>600 ns</td><td>807 ns</td><td>250 ns</td><td>400 ns</td></tr>
<tr><td>SGMII</td><td>1120 ns</td><td>—</td><td>700 ns</td><td>1200 ns</td><td>—</td><td>450 ns</td></tr>
</tbody>
</table>

**On the MII row:** in MII, the PHY itself hands the MAC both TX_CLK and RX_CLK — its own transmit clock and its own recovered receive clock — so the MAC operates directly in the PHY's native clock domain, and the interface needs no elastic buffer to re-time data across a clock-domain boundary. RMII, RGMII, and SGMII all give up that property for fewer pins: RMII drives both directions off one shared external reference clock instead of the PHY's own recovered line clock, and SGMII recovers its clock from a fully serialized embedded-clock link — so each needs a small re-timing buffer between the PHY's native clock domain and whatever clock the interface actually runs on, which is part of where their extra latency in the table comes from. That buffering isn't avoided system-wide, though: a switch or EtherCAT controller relaying a frame between two separately-clocked MII ports still has to re-time it crossing from one port's clock domain into the other's, so the latency reappears there instead of at the PHY.

**On RS-FEC bypass:** the DP83TG720S-Q1 figures above are bypass-mode only; running its Reed-Solomon FEC — the default, and generally needed to hit 1000Base-T1's bit-error-rate target over an automotive-grade cable — pushes receive latency up to 8–9µs instead, an order of magnitude worse. Skipping FEC for the lower latency shown here shifts that error-rate burden onto the physical channel itself, so a shielded twisted pair, not unshielded, should be considered to keep the link's raw error rate low enough to run safely without it.

**On RMII:** the table lists RMII's TX/RX delay as a maximum, not a fixed number, and for good reason: unlike MII, where the PHY hands the MAC its own TX and RX clocks, RMII drives both directions off one shared external reference clock that runs independently of the PHY's internally recovered line clock. The elastic buffer bridging these two clock domains on ingress and egress of the PHY, leading to larger delays. Each clock domain bridge also adds some non-determinism as the phase between the two clocks is chosen anew with avery new frame and may incur a jitter of at least one clock cycle. Although RMII significantly reduces the wire count over MII, it is generally not recommended to be used for latency cricitcal applications.

## EtherCAT at 100MBit/s with MII

EtherCAT is an industry standard for motor control (see [Beckhoff's EtherCAT overview](https://www.beckhoff.com/en-us/products/i-o/ethercat/) for a description and the spec itself); it defines high- and low-priority messages, similar to the nomenclature used throughout this document. An EtherCAT controller has at least two ports in addition to its MCU interface, wired so that all nodes in a system form a loop. The image below shows an EtherCAT controller connected to its MCU via SPI: the path from the aggregate controller is examined and updated by the MCU port, while the path from the downstream motor controller is routed unmodified back toward the aggregate controller.

![EtherCAT](images/EtherCAT%20with%20PHYs.drawio.svg)

The leaf node in a limb routes the traffic egressing from its MCU directly back to the aggregate controller to close the loop. In normal operation, the aggregate controller sends a single Ethernet frame carrying the command messages for every motor board; each EtherCAT controller along the loop extracts the bytes matching its own command message and writes the status message its MCU most recently set via SPI into that same position before passing the frame on. The frame's pass-through the MCU processing pipeline itself costs only a few bit times — negligible — but when using two MII PHYs, the both PHYs will provide their own RX and TX clock which may be different. As such, an EtherCAT controller has an elastic buffer that delays an Ethernet frame by 235 to 305ns in order to allow for re-timing the egressing bits to the PHY. Orthogonally, when an external EtherCAT controller is used, transferring the status and control messages over SPI adds a delay relative to when the state was actually sampled, or when the command is actually applied.

In order to determine the delay incurred in a 3 node EtherCAT network using 100Base-T1, we assume that the control message and the status message both occupy 20 bytes. By transferring the 3*20 bytes as an L2 frame, the overhead (in bytes) of the Ethernet frame are as follows: preamble (7), start-of-frame byte (1), destination MAC (6), source MAC (6), Ether type (2), payload (60), CRC (4), inter-frame-gap (12): 98 bytes (7.84µs at 100MBit/s).

EtherCAT can send out the control message and gather the status messages by transferring a single Ethernet frame. The diagram below therefore shows both, the control message being prepared by the aggregate controller (AG) at time t=0 and the aggregate controller receiving the collected status message `S` from all motor controllers at time t=21.5µs. We will detail the timing first for the control message, then for the status message. In both cases, we ignore the latency that the SPI transactions require on the motor board side to communicate with the EtherCAT controller. For a 20MHz SPI clock and an assumed 24 bytes for setting/getting the status/control message, an additional 9.6µs are needed.

```mermaid
%%{init: {
    'gantt': {'displayMode': 'compact'},
    'themeVariables': {
        'activeTaskBkgColor': 'transparent',
        'activeTaskBorderColor': 'transparent',
        'critBkgColor': 'rgba(128,128,128,0.2)',
        'critBorderColor': 'transparent',
        'sectionBkgColor': '#dbe9ff',
        'sectionBkgColor2': '#ffe8cf',
        'altSectionBkgColor': '#e6f7e0'}}}%%
gantt
    title EtherCAT frame round trip
    dateFormat X
    axisFormat %s

    section AG
    C                 :milestone, cAG, 0, 0s
    P                 :crit, gAG, after cAG, 3000s
    Ethernet frame    :efAG, after gAG, 7840s
    TX                :txAG, after gAG, 207s

    section A0
    #32;              :active, fillA0, after cAG, 1015s
    S                 :milestone, sA0, after fillA0, 0s
    P                 :crit, gA0, after sA0, 2192s
    RX                :rxA0, after txAG, 808s
    Ethernet frame prefix      :pfxA0, after rxA0, 4960s
    CMD               :cmdA0, after pfxA0, 1600s
    suffix            :sfxA0, after cmdA0, 1280s
    R                 :rtA0, after rxA0, 305s
    TX                :txA0, after rtA0, 207s
    P                 :crit, gcA0, after cmdA0, 3000s
    C                 :milestone, cA0, after sfxA2, 0s

    section A1
    S                 :milestone, sA1, after fillA0, 0s
    P                 :crit, gA1, after sA1, 3000s
    RX                :rxA1, after txA0, 808s
    Ethernet frame prefix      :pfxA1, after rxA1, 3360s
    CMD               :cmdA1, after pfxA1, 1600s
    suffix            :sfxA1, after cmdA1, 2880s
    R                 :rtA1, after rxA1, 305s
    TX                :txA1, after rtA1, 207s
    P                 :crit, gcA1, after cmdA1, 3000s
    C                 :milestone, cA1, after sfxA2, 0s

    section A2 (leaf, loops back)
    S                 :milestone, sA2, after fillA0, 0s
    P                 :crit, gA2, after sA2, 3000s
    RX                :rxA2, after txA1, 808s
    prefix            :pfxA2, after rxA2, 1760s
    CMD               :cmdA2, after pfxA2, 1600s
    Ethernet frame suffix      :sfxA2, after cmdA2, 4480s
    R               :rtA2, after rxA2, 305s
    TX                :txA2, after rtA2, 207s
    P                 :crit, gcA2, after cmdA2, 3000s
    C                 :milestone, cA2, after sfxA2, 0s

    section A1 (return)
    RX                :rxA1r, after txA2, 808s
    Ethernet frame    :efA1r, after rxA1r, 7840s
    R               :rtA1r, after rxA1r, 305s
    TX                :txA1r, after rtA1r, 207s

    section A0 (return)
    RX                :rxA0r, after txA1r, 808s
    Ethernet frame    :efA0r, after rxA0r, 7840s
    R               :rtA0r, after rxA0r, 305s
    TX                :txA0r, after rtA0r, 207s

    section AG (return)
    RX                :rxAGr, after txA0r, 808s
    Ethernet frame    :efAGr, after rxAGr, 7840s
    P                 :crit, gAGr, after efAGr, 3000s
    S                 :milestone, sAG, after gAGr, 0s
```

Once the control message `C` is constructed, we assume a processing delay of 3µs is required before the Ethernet frame egresses. The frame passed through the TX path of the AG's PHY. Motor board A0's PHY RX path delays the frame before it enters the EtherCAT controller. The EtherCAT controller extracts the command message for A0 from the frame (which is located towards the end of the Ethernet frame). As soon as the command message has been received, the content are transferred to the MCU which takes 3µs of processing time `P`. The received control message is applied at `C` which happens at the same time across all three nodes. The Ethernet frame is delayed by re-timing the bits to match the PHY's TX clock. The same pattern repeats. When motor board A2 receives the frame, its control message, which resides at the front of the Ethernet frame, is processed by the MCU as soon as it is received. However, its validity is only checked when the CRC of the Ethernet frame has been inspected for which the whole Ethernet frame must have been processed. Thus, the end of the frame determines the time `C` at which the control message is applied in the motor controller boards.

The status is sampled at time `S`. This point is chosen so that enough processing time `P` is available to create a sample message before it is copied into the Ethernet frame that is flowing through the EtherCAT controller. Once the frame arrives at motor board A2, it is looped back and travels through all PHYs back to the aggregate controller, subject to re-timing and the TX and RX PHY delays.

## 100-BaseT1 Ethernet with MII to connect PHYs and MCU

Connecting a chain of motor controller boards to the aggregate controller over standard Ethernet requires each board to have its own Ethernet switch, since a switch has to determine where to forward each incoming frame. The hardware setup below uses an Ethernet switch with the MCU connected via MII:

![EthernetFast](images/Ethernet%20Switch%20with%20PHYs.drawio.svg)

The MII interface is drawn out for comlpeteness (the receive error signal `RX_ER` is optional as are a few other omitted signals, so the minimum is 12 wires). The amount of wires required is a big disadvantage of MII --- it can become a challenge when cramming hardware onto very small motor boards.

How much latency that switch adds depends on whether it stores and forwards each frame or cuts through it. A store-and-forward switch waits for the whole frame — and its trailing CRC — before forwarding it, so its latency scales with frame length. A cut-through switch instead only needs to inspect the preamble, the start-of-frame byte, and the destination MAC address (or, with VLANs enabled, it additionally needs to wait for the destination MAC, EtherType, and VLAN tag) before it can make a forwarding decision, which bounds its latency to a small, largely frame-length-independent minimum.

In contrast to EtherCAT, the MCU must receive the full Ethernet frame before it can act on it. Furthermore, the Ethernet frame must be routed through the switch, which we assume to be a cut-through switch. Also, we can consider sending the control message independently from getting the status message. Thus, we first consider the aggregate controller preparing a control message at time 0, denoted by `C`. After a processing time `P`, the corresponding Ethernet frame is sent to the switch. The second row shows the "cut-through" delay which is the time it takes the switch to receive the prefix that includes the destination MAC address. The frame is then sent out to the PHY which requires a re-timing step `R`. The "TX" label again denotes the encoding delay inside the PHY.

```mermaid
%%{init: {
    'gantt': {'displayMode': 'compact'},
    'themeVariables': {
        'activeTaskBkgColor': 'transparent',
        'activeTaskBorderColor': 'transparent',
        'critBkgColor': 'rgba(128,128,128,0.2)',
        'critBorderColor': 'transparent',
        'sectionBkgColor': '#dbe9ff',
        'sectionBkgColor2': '#ffe8cf',
        'altSectionBkgColor': '#e6f7e0'}}}%%
gantt
    title Control Message Latency from Aggregate Controller to Motor Boards
    dateFormat X
    axisFormat %s

    section AG
    C                 :milestone, cAG, 0, 0s
    P                 :crit, gAG, after cAG, 3000s
    Ethernet frame    :efAG, after gAG, 7840s
    cut-thru          :idAG, after gAG, 1760s
    R              :rtAG, after idAG, 305s
    TX                :txAG, after rtAG, 207s

    section A0
    RX                :rxA0, after txAG, 808s
    Ethernet frame    :efA0, after rxA0, 7840s
    cut-thru          :idA0, after rxA0, 1760s
    cut-thru          :idA0_MCU, after rxA0, 1760s
    Ethernet frame (MCU) :efA0mcu, after idA0_MCU, 7840s
    #32;              :active, fillA0_0, after efA0mcu, 10000s
    P                 :crit, gA0mcu, after efA0mcu, 3000s
    C                 :milestone, cA0, after gA2mcu, 0s
    R              :rtA0, after idA0, 305s
    TX                :txA0, after rtA0, 207s

    section A1
    RX                :rxA1, after txA0, 808s
    Ethernet frame    :efA1, after rxA1, 7840s
    cut-thru          :idA1, after rxA1, 1760s
    cut-thru          :idA1_MCU, after rxA1, 1760s
    Ethernet frame (MCU) :efA1mcu, after idA1_MCU, 7840s
    #32;              :active, fillA1_0, after efA1mcu, 7000s
    P                 :crit, gA1mcu, after efA1mcu, 3000s
    C                 :milestone, cA1, after gA2mcu, 0s
    R              :rtA1, after idA1, 305s
    TX                :txA1, after rtA1, 207s

    section A2
    RX                :rxA2, after txA1, 808s
    Ethernet frame    :efA2, after rxA2, 7840s
    cut-thru          :idA2, after rxA2, 1760s
    Ethernet frame (MCU) :efA2mcu, after idA2, 7840s
    #32;              :active, fillA2_0, after efA2mcu, 4000s
    P                 :crit, gA2mcu, after efA2mcu, 3000s
    C                 :milestone, cA2, after gA2mcu, 0s
```

On motor control board A0, the PHY decoding delays the frame by time `RX` before the Ethernet frame arrives inside the switch (3rd bar). After the cut-through delay, the frame egresses on two ports: the MCU port and the port towards the next motor controler. Once the MCU has received the full frame, it is able to apply the command `C`. However, in order to apply the command on all motor controllers simultaneously, each motor board waits to the time that the last motor controller A2 has received its Ethernet frame.

We now consider transmitting the status message from the motor controllers to the aggregate controller. At time t=0, all motor boards snapshot the status `S` and prepare an Ethernet frame with it. Note that this Ethernet frame is shorter (58 bytes instead of 98) as each only contains one 20 byte status message. Once the Ethernet frames start egressing, the switch on each board determines after the cut-through time that the frame must be sent upstream. Each switch starts egressing the frame received from the MCU while storing frames received from the other motor boards internally. The aggregate controller (AG) will process all three frames during `P` and update the local status `S`.

```mermaid
%%{init: {
    'gantt': {'displayMode': 'compact'},
    'themeVariables': {
        'activeTaskBkgColor': 'transparent',
        'activeTaskBorderColor': 'transparent',
        'critBkgColor': 'rgba(128,128,128,0.2)',
        'critBorderColor': 'transparent',
        'sectionBkgColor': '#dbe9ff',
        'sectionBkgColor2': '#ffe8cf',
        'altSectionBkgColor': '#e6f7e0'}}}%%
gantt
    title Status message reporting from A2/A1/A0 up to AG
    dateFormat X
    axisFormat %s

    section A2
    S                 :milestone, sA2, 0, 0s
    P                 :crit, gA2, after sA2, 3000s
    A2 Ethernet frame    :efA2own, after gA2, 4640s
    cut-thru          :ctA2own, after gA2, 1760s
    R              :rtA2own, after ctA2own, 305s
    TX                :txA2own, after rtA2own, 207s

    section A1
    #32;              :active, fillA2, after sA2, 5272s
    RX                :rxA1fromA2, after fillA2, 808s
    A2 Ethernet frame :efA1relay, after rxA1fromA2, 4640s
    S                 :milestone, sA1, 0, 0s
    P                 :crit, gA1, after sA1, 3000s
    A1 Ethernet frame :efA1own, after gA1, 4640s
    cut-thru          :ctA1own, after gA1, 1760s
    R              :rtA1own, after ctA1own, 305s
    TX                :txA1own, after rtA1own, 207s

    section A0
    #32;              :active, fillA1, after sA2, 5272s
    RX                :rxA0fromA1own, after fillA1, 808s
    A1 Ethernet frame :efA1relay1, after rxA0fromA1own, 4640s
    A2 Ethernet frame :efA0relay1, after efA1relay1, 4640s
    S                 :milestone, sA0, 0, 0s
    P                 :crit, gA0, after sA0, 3000s
    A0 Ethernet frame :efA0own, after gA0, 4640s
    cut-thru          :ctA0own, after gA0, 1760s
    R              :rtA0own, after ctA0own, 305s
    TX                :txA0own, after rtA0own, 207s

    section AG
    #32;              :active, fillA0, after sA2, 5272s
    RX                :rxAGfromA0, after fillA0, 808s
    A0 Ethernet frame :efAGown, after rxAGfromA0, 4640s
    A1 Ethernet frame :efAGrelay1, after efAGown, 4640s
    A2 Ethernet frame :efAGrelay2, after efAGrelay1, 4640s
    P                 :crit, gAG, after efAGrelay2, 3000s
    S                 :milestone, sAG, after gAG, 0s
```

## 1G-BaseT1 Ethernet with RGMII to connect PHYs and 100MBit/s MII connection to MCU

Using Ethernet switches rather than EtherCAT has the disadvantage that a larger number of frames need to be transmitted to report the status: each frame carries a lot of overhead and the transfer of the frames towards the aggregate controller is the bottleneck. Gigabit Ethernet can reduce this latency. Since few MCUs slated for motor control feature Gigabit Ethernet, we consider the case that these MCU are still connected via 100MBit/s MII. However, the aggregate controller needs to be connected via 1GBit/s Ethernet to make use of the increased bandwidth.

Switches that translate an ingressing 100MBit/s frame to a 1GBit/s port cannot use the cut-through technique (or, if they do, it would save very little). The following diagrams therefore assume that the switch uses the store-and-forward technique.

For the control message, the aggregate controller pushes its Ethernet frame straight onto the 1G-BaseT1 backbone. Each motor board's switch must receive the whole frame — at the backbone's bit rate, so only 784ns for the 98-byte frame instead of 7.84µs — before it can forward it, both onward to the next switch on the backbone and down to its own MCU over the local 100MBit/s MII port. Only the local MCU port pays the full 7.84µs frame time, since that leg never left 100MBit/s.

```mermaid
%%{init: {
    'gantt': {'displayMode': 'compact'},
    'themeVariables': {
        'activeTaskBkgColor': 'transparent',
        'activeTaskBorderColor': 'transparent',
        'critBkgColor': 'rgba(128,128,128,0.2)',
        'critBorderColor': 'transparent',
        'sectionBkgColor': '#dbe9ff',
        'sectionBkgColor2': '#ffe8cf',
        'altSectionBkgColor': '#e6f7e0'}}}%%
gantt
    title Control Message Latency from Aggregate Controller to Motor Boards (1G-BaseT1 backbone)
    dateFormat X
    axisFormat %s

    section AG
    C                 :milestone, cAG, 0, 0s
    P                 :crit, gAG, after cAG, 3000s
    Eth               :efAG, after gAG, 784s
    TX                :txAG, after efAG, 600s

    section A0
    Rx                :rxA0, after txAG, 400s
    Eth               :efA0, after rxA0, 784s
    Ethernet frame (MCU) :efA0mcu, after efA0, 7840s
    P                 :crit, gA0mcu, after efA0mcu, 3000s
    C                 :milestone, cA0, after gA2mcu, 0s
    TX                :txA0up, after efA0, 600s

    section A1
    Rx                :rxA1, after txA0up, 400s
    Eth               :efA1, after rxA1, 784s
    Ethernet frame (MCU) :efA1mcu, after efA1, 7840s
    P                 :crit, gA1mcu, after efA1mcu, 3000s
    C                 :milestone, cA1, after gA2mcu, 0s
    TX                :txA1up, after efA1, 600s

    section A2
    Rx                :rxA2, after txA1up, 400s
    Eth               :efA2, after rxA2, 784s
    Ethernet frame (MCU) :efA2mcu, after efA2, 7840s
    P                 :crit, gA2mcu, after efA2mcu, 3000s
    C                 :milestone, cA2, after gA2mcu, 0s
```

As before, all three boards apply `C` together, at the time the last board — A2 — has received its frame over the local MCU link and finished processing it.

For the status message, each board's own status frame first crosses its local 100MBit/s MCU link before its switch relays it onto the 1G-BaseT1 backbone. A board must finish sending its own frame upstream before it can relay a frame it forwards from further downstream; since every board's own frame is ready before any relayed frame arrives, each board's uplink always sends its own status first, then relays what it has received, in arrival order. Note that, for space reasons, the diagram below abbreviates the "A1 Ethernet frame" with "A1" when it travels at 1GBit/s.

```mermaid
%%{init: {
    'gantt': {'displayMode': 'compact'},
    'themeVariables': {
        'activeTaskBkgColor': 'transparent',
        'activeTaskBorderColor': 'transparent',
        'critBkgColor': 'rgba(128,128,128,0.2)',
        'critBorderColor': 'transparent',
        'sectionBkgColor': '#dbe9ff',
        'sectionBkgColor2': '#ffe8cf',
        'altSectionBkgColor': '#e6f7e0'}}}%%
gantt
    title Status Message Reporting from A2/A1/A0 up to AG (1G-BaseT1 backbone)
    dateFormat X
    axisFormat %s

    section A2
    S                 :milestone, sA2, 0, 0s
    P                 :crit, gA2, after sA2, 3000s
    A2 Ethernet frame (MCU) :efA2own, after gA2, 4640s
    TX                :txA2ownUp, after efA2own, 600s

    section A1
    #32;              :active, fillA2, after sA2, 8240s
    RX                :rxA1fromA2, after fillA2, 400s
    A2                :efA1relay, after rxA1fromA2, 464s
    S                 :milestone, sA1, 0, 0s
    P                 :crit, gA1, after sA1, 3000s
    A1 Ethernet frame (MCU) :efA1own, after gA1, 4640s
    TX                :txA1ownUp, after efA1own, 600s
    A1                :efA1ownSeg, after txA1ownUp, 464s
    A2                :efA1relaySeg, after efA1ownSeg, 464s

    section A0
    #32;              :active, fillA1, after sA1, 8240s
    RX                :rxA0fromA1, after fillA1, 400s
    A1                :efA0relay1, after rxA0fromA1, 464s
    A2                :efA0relay2, after efA0relay1, 464s
    S                 :milestone, sA0, 0, 0s
    P                 :crit, gA0, after sA0, 3000s
    A0 Ethernet frame (MCU) :efA0own, after gA0, 4640s
    TX                :txA0ownUp, after efA0own, 600s
    A0                :efA0ownSeg, after txA0ownUp, 464s
    A1                :efA0relay1Seg, after efA0ownSeg, 464s
    A2                :efA0relay2Seg, after efA0relay1Seg, 464s

    section AG
    RX                :rxAGfromA0, after txA0ownUp, 400s
    A0                :efAGown, after rxAGfromA0, 464s
    A1                :efAGrelay1, after efAGown, 464s
    A2                :efAGrelay2, after efAGrelay1, 464s
    P                 :crit, gAG, after efAGrelay2, 3000s
    S                 :milestone, sAG, after gAG, 0s
```

Tracing these diagrams end to end gives a command message latency of 20.0µs and a status message latency of 13.0µs.

## Switchless Ethernet 100-BaseT1

While a solution using an Ethernet switch is the obvious choice for an Ethernet-based solution, most switches with integrated T1 PHYs have more than the 3 ports needed for a controller board. Using a switch with a higher port count or using external PHYs requires physical board space that is often hard to come by on a motor controller board. Until such switches are available, we consider a solution that is Ethernet based but in spirit more like an RS-422 connection.

Specifically, let us connect two PHYs back-to-back using MII. MII has the lowest delays, but there is the challenge in that an MII PHY outputs both, the RX and TX clock. The solution is to configure the motor-board side PHY ("downstream PHY") into so-called reverse MII mode (rev-MII). In rev-MII mode, the PHY receives both clocks as input. In order to also connect the MCU to the MII signals, the MCU's RX signals are also connected to the RX outputs of the aggregate-controller-facing PHY ("upstream PHY"). Sending can be accomplished by using logic OR gates for the TX signals of the MCU and the upstream PHY. A single AND gate is used to construct a collision signal: If the MCU and the downstream PHY both assert their TX_EN signal, they transmit frames that overlap. We use this signal to feed the TX_ER (transmit error) signal of the upstream PHY which ensures that the PHY marks the Ethernet frame as invalid. The collision signal is labelled TX_COL in the diagram below:

![Ethernet with no switch](images/Ethernet%20Switchless%20with%20PHYs.drawio.svg)

In a chain of back-to-back MII PHYs connected this way, the aggregate controller provides the clock for data travelling towards the motor controller. The downstream rev-MII PHY therefore needs to re-time the data for both TX and RX paths which explains why the rev-MII delays are slightly larger.

An advantage of this setup over the Ethernet-switch-based solution is that no "cut-through" delay is incurred due to the switch. Thus, the control message will arrive sooner than in a solution with Ethernet switch. EtherCAT is still a bit faster as the payload of a frame can be processed before the whole Ethernet frame has been seen. The MCU in the current switch-less solution needs to receive the whole frame before processing it. The timing diagram for the control message is thus as follows:

```mermaid
%%{init: {
    'gantt': {'displayMode': 'compact'},
    'themeVariables': {
        'activeTaskBkgColor': 'transparent',
        'activeTaskBorderColor': 'transparent',
        'critBkgColor': 'rgba(128,128,128,0.2)',
        'critBorderColor': 'transparent',
        'sectionBkgColor': '#dbe9ff',
        'sectionBkgColor2': '#ffe8cf',
        'altSectionBkgColor': '#e6f7e0'}}}%%
gantt
    title Switchless: Control Message Latency from Aggregate Controller to Motor Boards
    dateFormat X
    axisFormat %s

    section AG
    C                 :milestone, cAG, 0, 0s
    P                 :crit, gAG, after cAG, 3000s
    Ethernet frame    :efAG, after gAG, 7840s
    TX                :txAG, after gAG, 207s

    section A0
    RX                :rxA0, after txAG, 808s
    Ethernet frame    :efA0, after rxA0, 7840s
    Ethernet frame (MCU) :efA0mcu, after rxA0, 7840s
    P                 :crit, gA0mcu, after efA0mcu, 3000s
    C                 :milestone, cA0, after gA2mcu, 0s
    TX                :txA0, after rxA0, 366s

    section A1
    RX                :rxA1, after txA0, 808s
    Ethernet frame    :efA1, after rxA1, 7840s
    Ethernet frame (MCU) :efA1mcu, after rxA1, 7840s
    P                 :crit, gA1mcu, after efA1mcu, 3000s
    C                 :milestone, cA1, after gA2mcu, 0s
    TX                :txA1, after rxA1, 366s

    section A2
    RX                :rxA2, after txA1, 808s
    Ethernet frame (MCU) :efA2mcu, after rxA2, 7840s
    P                 :crit, gA2mcu, after efA2mcu, 3000s
    C                 :milestone, cA2, after gA2mcu, 0s
```

The downside of this setup is obviously that access to the upstream transmit path has to be managed in a TDMA fashion, just like a RS-422 UART solution. In the following diagram, a motor boards $A_i$ waits for $4.64\mu s \cdot i$ time before sending its status message where $4.64/mu s$ is the length of the Ethernet frame. Separating consecutive Ethernet frame through a safety margin is implicitly provided by the PHY propagation delays TX and RX. The following diagram shows the minimum delay for propagate the statue messages up to the aggregate controller:

```mermaid
%%{init: {
    'gantt': {'displayMode': 'compact'},
    'themeVariables': {
        'activeTaskBkgColor': 'transparent',
        'activeTaskBorderColor': 'transparent',
        'critBkgColor': 'rgba(128,128,128,0.2)',
        'critBorderColor': 'transparent',
        'sectionBkgColor': '#dbe9ff',
        'sectionBkgColor2': '#ffe8cf',
        'altSectionBkgColor': '#e6f7e0'}}}%%
gantt
    title Switchless: Status Message Reporting from A2/A1/A0 up to AG
    dateFormat X
    axisFormat %s

    section A2
    S                 :milestone, sA2, 0, 0s
    wait              :crit, wA2, after sA2, 9280s
    P                 :crit, gA2, after wA2, 3000s
    A2 Ethernet frame :efA2own, after gA2, 4640s
    TX                :txA2own, after gA2, 207s

    section A1
    S                 :milestone, sA1, 0, 0s
    wait              :crit, wA1, after sA1, 4640s
    P                 :crit, gA1, after wA1, 3000s
    A1 Ethernet frame :efA1own, after gA1, 4640s
    TX                :txA1own, after gA1, 207s
    RX                :rxA1fromA2, after txA2own, 987s
    A2 Ethernet frame :efA1relay, after rxA1fromA2, 4640s
    TX                :txA1relay, after rxA1fromA2, 207s

    section A0
    S                 :milestone, sA0, 0, 0s
    P                 :crit, gA0, after sA0, 3000s
    A0 Ethernet frame :efA0own, after gA0, 4640s
    TX                :txA0own, after gA0, 207s
    #32;              :active, gapA0a, after efA0own, 207s
    RX                :rxA0fromA1, after gapA0a txA1own, 987s
    A1 Ethernet frame :efA0relay1, after rxA0fromA1, 4640s
    TX                :txA1relay2, after rxA0fromA1, 207s
    #32;              :active, gapA0b, after efA0relay1, 207s
    RX                :rxA0fromA2, after gapA0b, 987s
    A2 Ethernet frame :efA0relay2, after rxA0fromA2, 4640s
    TX                :txA2relay2, after rxA0fromA2, 207s

    section AG
    RX                :rxAGfromA0, after txA0own, 808s
    A0 Ethernet frame :efAGown, after rxAGfromA0, 4640s
    #32;               :active, gapAGb, after efAGown, 414s
    RX                :rxAGfromA1, after gapAGb, 808s
    A1 Ethernet frame :efAGrelay1, after rxAGfromA1, 4640s
    #32;               :active, gapAGc, after efAGrelay1, 414s
    RX                :rxAGfromA2, after gapAGc , 808s
    A2 Ethernet frame :efAGrelay2, after rxAGfromA2, 4640s
    P                 :crit, gAG, after efAGrelay2, 3000s
    S                 :milestone, sAG, after gAG, 0s
```

While the switchless version requires a TDMA scheme to avoid collisions, there are also hardware requirements that need to be met in order to merge the two transmitters onto one PHY. The timing of the TJA1103 in MII mode requires that the TXD[i], TX_EN, TX_ER are driven 10ns before the TX_CLK edge. For a nomnal clock period of 40ns (25MHz), this leaves 30ns to set up the correct levels. The TJA1103 maximum setup time for RXD[i], RX_DV, RX_ER is 25ns, leaving a 5ns for other delays. The TI and NXP 74LVC1G32, 74LVC2G32, and 74LVC32 devices delay their inputs by no more than 3.8ns (when operated in the industrial temperature range), leaving a little bit of margin for wire delay.

# Summary of Various Physical Layers

The table below adds up the end-to-end latency along each timing diagram above, from the `C`/`S` sample point at the source to the `C`/`S` availability at the destination.
Note that there is an assumption that the 3µs of processing time `P` is needed to serialize or deserialize these messages. In practice, the speed of the positioning loop may add more delays: assume the positioning loop runs at 10kHz (100µs period). Then an arriving command may not be acted upon for a time in $[0, \ldots, 100) \mu s$. Analogously, the status informatoin generated at the end of the poisitioning loop may sit $[0, \ldots, 100) \mu s$ before a status message is created that carries the status upstream. Ideally, the positioning loop's phase is algined to the command message arrival and the status message departure.

For ease of presentation, the following table sticks to the fixed 3µs processing period `P`:

<table>
<thead>
<tr><th>Physical layer</th><th>Command message</th><th>Status message</th><th>Sum</th></tr>
</thead>
<tbody>
<tr><td>UART (RS-485 / RS-422)</td><td>66.0 µs</td><td>78.0 µs</td><td>144.0 µs</td></tr>
<tr><td>EtherCAT 100-BaseT1, w/o SPI</td><td>14.5 µs</td><td>21.5 µs</td><td>35.9 µs</td></tr>
<tr><td>EtherCAT 100-BaseT1, with SPI</td><td>24.1 µs</td><td>31.1 µs</td><td>55.1 µs</td></tr>
<tr><td>Ethernet 100-BaseT1 (switched)</td><td>24.8 µs</td><td>23.0 µs</td><td>47.8 µs</td></tr>
<tr><td>Ethernet 1G-BaseT1 (switched) / 100MBit/s to MCU</td><td>20.0 µs</td><td>13.0 µs</td><td>33.0 µs</td></tr>
<tr><td>Switchless Ethernet 100-BaseT1</td><td>17.2 µs</td><td>23.4 µs</td><td>40.6 µs</td></tr>
</tbody>
</table>

It is obvious that the UART solution is the slowest of all. However, given that it runs at 1/10 of the data rate, the latency is surprisingly low.

Before delving into the comparison of the Ethernet solutions, we generalize the delays above for $N \geq 3$ motor boards. To this end, the AI-generated script [code/latency_formulas.py](code/latency_formulas.py) translates the latencies from the diagrams into closed-form formula over $N$ from which the following diagram was generated:

```mermaid
%%{init: {'xyChart': {'width': 1000, 'height': 500}, 'themeVariables': {'xyChart': {'plotColorPalette': '#DD8452,#C44E52,#55A868,#8172B2,#937860'}}}}%%
xychart-beta
    title "Command + Status Message Latency vs Number of Motor Boards"
    x-axis [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15]
    y-axis "Latency (us)" 0 --> 165
    line "EtherCAT w/o SPI" [35.9, 43.1, 50.3, 57.4, 64.6, 71.8, 78.9, 86.1, 93.2, 100.4, 107.5, 114.7, 121.9]
    line "EtherCAT with SPI" [55.1, 62.3, 69.5, 76.6, 83.8, 91.0, 98.1, 105.3, 112.4, 119.6, 126.8, 133.9, 141.1]
    line "Switched Ethernet 100-BaseT1" [47.8, 57.2, 66.5, 75.8, 85.1, 94.4, 103.8, 113.1, 122.4, 131.7, 141.0, 150.4, 159.7]
    line "1G-BaseT1 backbone" [33.0, 37.7, 42.6, 47.9, 53.5, 59.4, 65.7, 72.3, 79.2, 86.4, 93.9, 101.7, 109.9]
    line "Switchless Ethernet 100-BaseT1" [40.6, 49.2, 57.9, 66.5, 75.1, 83.8, 92.4, 101.0, 109.7, 118.3, 126.9, 135.6, 144.2]
```

All underlying formulas turn out linear in $N$ except one: the 1G-BaseT1 backbone's command message, which is quadratic. The reason is store-and-forward of control messages; every other design inspects only a fixed-size header before relaying. The 1G-backbone's *command* message is the one case where a switch must buffer the *entire*, $N$-dependent frame before relaying it — at *every* one of the $N$ hops — so a linearly-growing per-hop cost is paid a linearly-growing number of times, and the two multiply into $N^2$.

Within the 100MBit/s Ethernet solutions, EtherCAT (orange line) is the winner when it comes to latency.  It is important to understand that two Ethernet frames must be sent per control loop iteration: one for the control message and one for the status message (see the article on [Communication Setup for Robotics](CommunicationSetup.md) for why control and status information must be transmitted in separate messages). That is why the graph and the "Sum" column of the table shows the sum of the two latencies, even for EtherCAT.

However, there is one caveat: The EtherCAT controller must reside inside the MCU to enjoy the lowest latency. In this case, it should be easy to update the status message at the rate of the positioning loop (e.g. 10kHz) and have the EtherCAT peripheral grab the most recently published value when an Ethernet frame passes through. In contrast, if the EtherCAT controller is external and connected over SPI (red line), the latency introduced by the SPI transaction erases most of the EtherCAT advantage. Vendors will bring more MCUs with EtherCAT on the market, so using an external EtherCAT controller for the time being could be part of a longer-term strategy. EtherCAT is a winner if a very large number of nodes need to be connected (e.g. one bus that connects all limbs).

The alternatives could be plain Ethernet setups: here, the challenge is that there are no 3-port switches with two 100Base-T1 ports readily available, let alone switches with two 1GBase-T1 ports. If there is sufficient physical space, a switch with external PHYs can be an option. If not, 3-port Etherent switches with integrated 100Base-T ports can be used at the cost of wiring two twisted pair lines between each pair of motor controller boards. Recall that the PHY delays for 100Base-T are much lower, so this solution has smaller delays.
Amongst the examined solutions, 1G-BaseT1 (purple line) is the fastest and beats EtherCAT for a mid-sized number of nodes. The switched 100-BaseT1 solution (green line) is the slowest but conceptually simple, the switchless topology (brown line) is faster and beats external EtherCAT devices for limbs with up to 12 devices.

For all plain Ethernet solutions, the MCU firmware must be able to send Ethernet frames at pre-determined times. In contrast, an EtherCAT controller's status message can be updated continuously without knowing when the actual statue message is being sent out. Future MCU Ethernet peripherals may contain Time-Sensitive Networking (TSN) features, especially the IEEE 802.1Qbv feature of allowing certain network traffic to be sent at a specific point in time. If this feature is realized inside the MCU, the message to be sent at that particular time can be updated continuously, so that the most recent status information is sent when the trigger time has arrived.

Given that the software complexity of sending Ethernet frames at pre-determined times is required for all plain Ethernet setups, the switchless variant is only slightly more challenging in that sampling and sending out the status message are two rather than one action. The switchless implementation can be challenging hardware-wise.

