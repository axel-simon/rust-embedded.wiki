# Communication Setup for Robotics

High control loop frequencies are required for good dexterity: a robot can only react to a changing environment or a slipping grasp as fast as it re-evaluates its control loop. Assume the control loop steering the robot's limbs runs at 1kHz, i.e. a 1ms control period — a typical rate for joint-level motor control. Realistically, though, the policy itself can only be evaluated at a lower frequency, since the model behind it is too computationally expensive to run at 1kHz. This gap can be bridged by having the policy input and output richer information than just a position (for example: multiple positions, velocity, torque limits) so the 1kHz control loop can interpolate that intent into a full sequence of motor commands between policy evaluations.

Assume the following robot hardware:

![Robot Hardware Setup](images/Robot%20Host%20and%20Embedded.drawio.svg)

The 1kHz control loop runs on this "aggregate controller" node, which may double as the safety island of a larger SoC — a high-integrity MCU capable of bringing the robot to a safe state in response to a fault, independent of the policy-evaluating processor. Its job each cycle is to gather the current state $S_0$ and compute the next command $C_1 = f(S_0)$, where $f$ is the aggregate controller's own step function: it advances the most recently received policy intent by one increment.

The timing of this computation can be depicted as follows:

![Ideal Control Loop](images/Control%20Period%20Ideal.drawio.svg)

Let $d_f$ denote the time it takes to compute $f$. Ideally, this time is zero. Since $f$ only advances the current policy intent by one increment rather than re-running the policy itself, it should take well below 1ms. The state $S_i$ is the aggregation of every motor board's own state, i.e. $S_i = \langle S_i^{A0}, \ldots, S_i^{C2} \rangle$ for a robot with motor boards A0 through C2. The diagram idealizes communication away: the whole state $S_i$ reaches the aggregate controller instantaneously, and applying the resulting command $C_{i+1}$ back at the motors is likewise instantaneous. This article focusses on these communication delays.

## Control Loop with Communication Delays

The delay introduced through communication can be depicted as follows:

![Control Loop with Comms Delay](images/Control%20Period%20With%20Comms.drawio.svg)

The diagram shows three motor controllers, A0, A1, and A2, sending their state and receiving their commands one after another, since all three share the same communication channel. The arrows depicting the transfer of message $S_i^{A0}$ are slanted to show that serialization and reception don't happen at the same instant: transmitting a message over the wire itself takes time. There is a point in time $t_i^S$ at which all motor controllers sample their state, and a later point $t_{i+1}^C$ at which they all apply the command they've received; this introduces a delay $d_S$ between sampling the state and the aggregate controller being able to process it, and a delay $d_C$ between a new command becoming available and it being applied at the motor boards. Adding more limbs would not by itself increase $d_S$ or $d_C$, since each limb's motor boards communicate on their own channel and the aggregate controller can serve all limbs in parallel.

### Trading Smaller Delays for Shutter Effect

An alternative to fixing $t_i^S$ and $t_{i+1}^C$ for every node is to let each motor controller sample its own state right before sending it, and apply each command as soon as it arrives. This shrinks $d_S + d_C$, but introduces a shutter effect: the aggregate controller no longer observes the whole robot at one instant, but as a series of slightly staggered snapshots. If $d_m$ is the transmit time of a single message and there are $n$ nodes, fixed sampling times require $d_S + d_C \geq 2n\,d_m$, whereas allowing the shutter effect lowers that bound to $d_S + d_C \geq (n+1)d_m$ — worth considering for large $n$, but a distraction from the rest of this discussion, so we won't pursue it further here.

### Effect of Delays to Control Loop

The cumulative delays due to communications and computation may take up a considerable amount of the full control period $p$:

![Full Control Period](images/Full%20Control%20Period%20With%20Shared%20Comms.drawio.svg)

The control loop's achievable bandwidth is capped by two things: the control period $p$ itself, and the age of the sensor data the controller acts on, $d_s + d_f + d_c$. Shrinking $p$ below $d_s + d_f + d_c$ buys nothing, since the controller would just be recomputing a command against state that's already stale by more than one period. As $d_s + d_f + d_c$ approaches $p$, the delay eats into the phase margin available for feedback: a controller reacting to increasingly stale state has to run at lower gains to stay stable, since aggressive corrections based on outdated information tend to overshoot rather than damp out the error they're correcting for, so high-gain, high-dexterity control needs $d_s + d_f + d_c$ to be held well below the control period, not merely below it. Keeping $d_s$ and $d_c$ low requires a communication link with a much higher bandwidth than the status and control messages alone would need, since most of that headroom goes toward finishing the transfer quickly rather than toward carrying more data. That spare bandwidth doesn't have to sit idle, though: during the "motor traffic" window (see diagram), one of the three motor board, chosen round-robin, can piggyback other low-priority data onto its slot, and during the "host traffic" window, the aggregate controller can likewise push low-priority data down to the motor boards.

## Bidirectional Communication for Each Limb

The previous section labelled two durations in a control period with "motor traffic" and "host traffic". These two durations represent the low-priority traffic while the status message and the control message represent the high-priority traffic. The division of time in the last section matches well to the motor controllers and the aggregate controller sharing a single medium, like an RS485 serial bus.

An alternative connection between aggregate controller and the motor boards is a medium that allows bi-directional communication: one channel for the data from the aggregate controller to the motor boards and one channel from all motor controller boards to the aggregate controller. This setup can be depicted by drawing one horizontal line per bus:

![Bidi Communications](images/Full%20Control%20Period%20With%20Bidi%20Comms.drawio.svg)

The duration labelled "motor traffic" and "host traffic" can now be extended so that they end when a transmission in the same direction is about to start again. The interesting observation here is that a UART protocol is possible that is suitable for a shared medium or bi-directional medium by changing the "motor traffic" and "host traffic" durations. Note a bi-directional bus does not help to speed up the transmission of status and control messages.

Connecting motor board using Ethernet is similar to the bidirectional communications discussed in this section. Please see [PhysicalLayer.md](PhysicalLayer) for more details.

## EtherCAT: The Industry Standard for Low Latency

EtherCAT is an industry standard protocol for motor control. An Ethernet frame containing the control word is sent to a node on the bus. While the frame passes through an EtherCAT device, a portion of the frame is extracted and interpreted as the command and the same frame portion is replaced by the status. EtherCAT is thus similar to RS-485 in that there is a single, shared medium across all nodes.

 From a controls perspective, the status that is placed into the frame is the most recent one available before the control word arrives at the first node. This effectively means that $d_s$ is increased so that the sample time $t_{i+1}^S$ is even earlier than the time that the control word of the previous period is applied at $t_{i+1}^C$:

![EtherCAT](images/Full%20Control%20Period%20With%20EtherCAT.drawio.svg)

A control loop built around a single EtherCAT message per period has its bandwidth limited by $d_s + d_f + d_c$ rather than $p$, since $d_s + d_f + d_c > p$ for EtherCAT's single-frame round trip; reaching a bandwidth better than $1/p$ requires sending more than one EtherCAT message per period. Thus, if a system uses EtherCAT and sends high-priority messages at 1kHz, the actual bandwidth of the control loop is less than 500Hz. A control loop with a 1kHz bandwidth should send one EtherCAT message at the sampling point to gather the status and one when the control function $f$ is evaluated.

A quantitative analysis of communication delays is given in the article on [physical layer choices](PhysicalLayer).