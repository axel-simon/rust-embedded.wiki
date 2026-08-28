# Communication Setup for Robotics

* high control loop frequencies are required for a good dexterity
* assume that the control loop for steering the robot's limbs runs at a frequency of 1kHz
* realistically, the policy be evaluated at a lower frequency due to computational constraints
* this can be addressed by making the policy output richer information, for example, instead of only outputting the desired position, output the desired position, velocity, and torque limits; the 1kHz control loop can turn this information into sequence of motor commands that reflect the intent of the policy

Assume the following robot hardware:

![Robot Hardware Setup](images/Robot%20Host%20and%20Embedded.drawio.svg)

* the 1kHz control loop will run on the "aggregate controller" node that may be the safety island of a bigger SoC (i.e. a high-integrity MCU that knows how to bring the robot to a safe state in case of a fault).
* the task of the aggregate controller is to gather the current state (say, $S_0$) and to compute a new command $C_1$ as the result of evaluating the current policy intent against $S_0$, i.e. $C_1 = f(S_0)$ where $f$ encodes the current policy

The timing of this computation can be depicted as follows:

![Ideal Control Loop](images/Control%20Period%20Ideal.drawio.svg)

* let $d_f$ be the time it takes to compute $f$; ideally $d_f$ is close to zero
* the state $S_i$ is an aggregation of all motor states, i.e. $S_i = \langle S_i^{A0}, \ldots, S_i^{C2} \rangle$.
* the diagram idealizes that the whole state is sent to the aggregated controller instantaneously; similarly, applying the command $C_{i+1}$ is instantaneous

## Control Loop with Communication Delays

The delay introduced through communication can be depicted as follows:

![Control Loop with Comms Delay](images/Control%20Period%20With%20Comms.drawio.svg)

* the diagram shows the three motor controllers A0, A1, and A2; they send their state and receive their commands in sequence as they share the same communication channel
* the arrows depicting the transfer of the message $S_i^{A0}$ is slanted to indicate that the time that the motor board start to serialize the message is not the same as the time the aggregate controller has received the message as transferring the message requires time
* there is point in time $t_i^S$ where all motor controllers sample their state and a time $t_{i+1}^C$ where all motor controllers apply the command they received, resulting in a delay $d_S$ between sampling the state and processing the state and a delay $d_C$ between the new command being available and it being applied at the motor controller boards
* considering more limbs would not increase $d_S$ or $d_C$ as communication with other motor boards would happen in parallel

### Trading Smaller Delays for Shutter Effect

* an alternative to defining times $t_i^S$ and $t_{i+1}^C$ would be to let each motor controller sample before sending its status and apply the command as soon as it is received; this would decrease $d_S + d_C$ but at the cost of introducing a shutter-effect in that the controller would not observe the world at a single point in time but as a series of snapshots over time; if $d_m$ is the transmit time of each message, then $n$ nodes require that $d_S+d_C \geq 2 n d_m$ when sampling at fixed $t_i^S$ and $t_{i+1}^C$, when allowing a shutter effect,  $d_S+d_C \geq (n+1) d_m$ is the lower bound; for large $n$, the improved lower bound might be worth the tradeoff; in this discussion, this optimization would be distracting, so we don't consider a solution with shutter effect any further

### Effect of Delays to Control Loop

The cummulative delays due to communications and computation may take up a considerable amount of the full control period $p$:

![Full Control Period](images/Full%20Control%20Period%20With%20Shared%20Comms.drawio.svg)

* talk that the control loop's bandwidth is limited by the control period $p$ and the age of the sensor data $d_s + d_f + d_c$; there is no benefit of chosing $p$ to be smaller than the sensor delay
* say how $d_s + d_f + d_c$ approaching $p$ reduces the ability to have a control loop with high gains (justify this in math or with a reference to some online article)
* keeping the communication overhead $d_s$ and $d_c$ low requires much higher data rates than the amount of data in the status and control messages themselves
* the remaining bandwidth can be used to offload low-priority data: in the period labelled with "motor traffic", one of the motor controller board can upload other, low-priority data; in each period a different motor controller could be chosen in a round-robin fashen; in the period labelled "host traffic", the host or aggregate controller can send data to the motor controller boards

## Bidirectional Communication for Each Limb

The previous section labelled two durations in a control period with "motor traffic" and "host traffic". These two durations represent the low-priority traffic while the status message and the control message represent the high-priority traffic. The division of time in the last section matches well to the motor controllers and the aggregate controller sharing a single medium, like an RS485 serial bus.

An alternative connection between aggregate controller and the motor boards is a medium that allows bi-directional communication: one channel for the data from the aggregate controller to the motor boards and one channel from all motor controller boards to the aggregate controller. This setup can be depicted by drawing one horizontal line per bus:

![Bidi Communications](images/Full%20Control%20Period%20With%20Bidi%20Comms.drawio.svg)

The duration labelled "motor traffic" and "host traffic" can now be extended so that they end when a transmission in the same direction (status messages or control message) is about to start again. The interesting observation here is that a UART protocol is possible that is suitable for a shared medium or bi-directional medium by changing the "motor traffic" and "host traffic" durations. Note that nothing changes around sending status and control messages: a bi-directional bus does not help to speed these operations up.

Connecting motor board using Ethernet is similar to the bidirectional communications discussed in this section. Please see [ScrappyLimbs.md](ScrappyLimbs.md) for more details.

## EtherCAT: The Elephant in the Room

EtherCAT is an industry standard protocol for motor control. An Ethernet frame containing the control word is sent to a node on the bus. The EtherCAT device reads the commands and places the status work into the frame. The frame is sent onwwards, thereby incurring very little delay in message processing. From a controls perspective, the status that is placed into the frame is the most recent one available before the control word is sent. This effectively means that $d_s$ is increased so that the sample time $t_{i+1}^S$ lies before the control word applied at $t_{i+1}^C$:

![EtherCAT](images/Full%20Control%20Period%20With%20EtherCAT.drawio.svg)

* the bandwidth of a control loop built around a single EtherCAT message limited by $d_s + d_f + d_c$ since $d_s + d_f + d_c > p$; more than one EtherCAT message would have to be sent per period to achieve a bandwidth better than $1/p$
* an Ethernet-based infrastructure at the same Ethernet speed can deliver a better control bandwidth using individual messages
