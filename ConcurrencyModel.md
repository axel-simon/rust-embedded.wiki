# Concurrency in Embedded Systems for Robots

Embedded firmware running in robots generally constitutes a distributed control system: a host executes a control step that takes in the robot's current actuator positions/velocities, the sensor inputs and evaluates the model's intention in this situation, yielding a new target position/velocity data for the actuators.
The cadence of this iteration is necessarily fixed, as control loop parameters and possibly the communication infrastructure are designed based on that cadence. If one of the nodes slips in its cadence by e.g. trampling over some other node's messages on a shared UART bus, the system has failed and should enter a degraded state. A system that fails when a timing constraint is not met is considered a hard real-time system.

* Suppose that the main loop runs at 1kHz. Determining if the work done in each iteration can be completed in 1ms, one needs to determine what work will be done. In motor control, there is often a positioning loop (running e.g. at 10kHz) and a current control loop (running e.g. at 40kHz). Consider the main loop and the scenario where 4 low-speed tasks are running (e.g. gathering IMU data, temperature, and other data that is not updating at 1kHz).

* turn the following pseudo code C++ into Rust:
```
declare 4 tasks, called task A to D.
declare 4 states, each state is shared with one task
spawn 4 Embassy tasks to run in the back ground
while (true) {
  status_message.a = a.lock().copy();
  status_message.b = b.lock().copy();
  status_message.c = c.lock().copy();
  status_message.d = d.lock().copy();
  if (bus.new_message_available()) { // arrives every 1ms
    auto message = bus.last_message();
    position_command.update(message.position);
    // Schedule the sending of the status_message.
    schedule_status_message_sending(message.time_slot_start);
  }
}
```

## The Rust Executor

 Rust has built-in support for creating lightweight tasks using functions annotated with `async` and the `await` keyword that can be used to relinquish execution until some event has happened that provides the necessary data to proceed. Event-driven systems like user interfaces and many IoT devices fit well into an event-driven paradigm. A motor controller, however, is mostly a control loop that might have a few finite state machines to manage, for instance, the state of the motor, the reading of a sensor, etc.

 Specifically, assume that a motor controller has the following four state machines that are called "Tasks":

 ![State Machines](images/Tasks.drawio.svg)

Each of these state machines can be implemented as a class TaskX that defines a local State enum and uses a switch-statement inside a poll() function to implement the transitions (exemplify this with Task B and Task C in Rust). In this model a "task" has no priority at all: it is simply the next poll() call in a fixed, cooperative order, and can only be preempted at the point where poll() returns. True priority-based scheduling instead lets a scheduler suspend a running task at essentially any instruction boundary the moment a higher-priority task becomes ready, which is a fundamentally stronger guarantee than "runs to the next poll() boundary".

Assum that the state machines all start in their first state:

![State Machines](images/Tasks1.drawio.svg)

After two iterations, the state machines may have progressed to the following states:

![State Machines](images/Tasks2.drawio.svg)

After two more iterations, another combination of states is possible:

![State Machines](images/Tasks3.drawio.svg)

For a motor controller, it is important to bound the maximum runtime of each loop. When using switch-statements to implement these FSMs, it is guaranteed that at most one transition is taken in each outer loop; showing code where an outer while(true) loop calls poll() on task A to task D illustrates that the maximum time for one loop iteration is the sum of the maximum transition time of each FSM. This additive worst case is the signature of cooperative, single-priority scheduling: because nothing can preempt anything else, every task's worst-case execution time (WCET) is paid on every iteration. Priority-based scheduling changes the question from "how long does the whole loop take" to "how quickly does the highest-priority task get to run", since that task's response time no longer depends on the sum of everyone else's WCET.

The same tasks could equally be implemented using Embassy's Executor, by implementing the back arc in each FSM as a return from the task. Swapping a poll() transition for an .await point changes the programming style, not the scheduling guarantees: Embassy's executor is still a run-to-completion scheduler for the tasks that share one priority level, so genuine preemption in Embassy only appears when different tasks are bound to different interrupt priorities, not from the executor itself. When using Embassy's executor, however, the number of steps taken in each FSM is not naturally bounded by the while(true) loop, and since the main loop should run at a fixed cadence — it operates PID controllers that rely on their time constants — operating these FSMs outside the control of the main loop makes it harder to determine the maximum time the main loop will take to run. This is precisely the problem priority-based scheduling is designed to solve: give the fixed-cadence control loop the highest priority so it always preempts the less time-critical FSM tasks and keeps its period, independent of how much queued async work those lower-priority tasks still have outstanding.

Since the state machines already cause a combinatorial explosion of the different state configurations that have to be exercised to hit the transitions that take the maximum amount of time, it is worthwhile minimising the number and size of the FSMs inside a motor controller — fewer, smaller FSMs also shrink the priority-assignment problem itself, since with fewer independently schedulable units there are fewer priority levels to choose between and fewer possible preemption interleavings that have to be checked against each task's deadline. More generally, the fewer independent tasks there are, the less the event-driven paradigm is beneficial; moreover, unit testing event-driven firmware requires a fake for the executor, which is tricky, as the fake executor will not necessarily exercise the tasks in the way the real executor does, thereby missing crucial state combinations, e.g. those that could have a deadlock. A priority-based, preemptive scheduler avoids this class of problem because the scheduling itself is enforced by hardware (interrupt priority levels) rather than emulated in a test harness: the same priority rules that run in production also run under test, so the interleavings that could violate a deadline or deadlock are naturally exercised instead of depending on how faithfully a fake executor happens to reproduce them.

## Priority-Based Concurrency

Determining if the real-time requirements of a motor controller can be met, it is much easier to model the workload as a set of recurring tasks. Let us consider four such tasks: a main task that examines an incoming high-priority and possibly a low-priority command, storing the high-priority command as the new setpoint while the low-priority command is evaluated, which takes a varying amount of time; a position control loop that computes a torque to eliminate a position error; a current control loop that computes the next PWM ratios based on the rotor position and the commanded torque; and a task that schedules the sending of already prepared data onto a shared bus.

The main task, Task 1, will continuously monitor the communication bus for a control message from the host, which should arrive at a frequency of 1kHz; the control word is turned into a command for the positioning loop, and the positioning loop produces a status every time it runs. Under a rate-monotonic priority assignment — the standard rule of thumb for periodic tasks, where priority is inversely proportional to period — Task 1's 1kHz rate places it on par with the positioning loop but below the 40kHz current loop, so a priority-based scheduler must still guarantee Task 1 runs often enough that a burst of low-priority command handling never delays the timely arrival of a new setpoint.

The host instructs each motor controller to send its status to the host at a specific time; assuming access to the bus is managed by giving each controller a time slice in which to send, the sending of the status message must be triggered at a precise time, which is done by the bus-scheduling task, Task 4. Because it must fire at a precise instant on a shared, time-sliced bus, Task 4 is a natural candidate for the highest priority in the system: a priority-based scheduler must guarantee it preempts every other task so its short, precisely-timed action is never delayed by whatever lower-priority task happens to be running.

The current control loop, Task 3, will run maybe four times as fast as the position control loop, Task 2 — for instance, Task 2 may run at 1kHz whereas Task 3 runs at 40kHz — while Task 4 will typically run once or twice per main loop iteration and, each time, will be very short. This large spread in rates is what motivates a priority-based scheme over simple round-robin or cooperative scheduling: a fixed priority order derived from frequency (Task 3 above Task 2 above Task 1, with Task 4 elevated for its timing precision rather than its rate) lets the higher-frequency, tighter-deadline tasks always win access to the CPU when they need it. Tasks 2 and 3 run control loops, and for these to stay stable their cadence must be adhered to as much as possible; priority-based preemptive scheduling is what makes that cadence achievable, because Task 3 can interrupt Task 2 (and both can interrupt Task 1) the instant it becomes ready, so each control loop's period is governed by its own priority and workload rather than by how long whatever lower-priority task happened to be running when it became due.

Since Task 3 runs at the highest frequency, it is likely to use most of the CPU time — suppose it takes 13µs; given that a 40kHz control loop has a period of 25µs, only 12µs remain for Tasks 1, 2, and 4. This is a textbook fixed-priority schedulability calculation: because Task 3 holds the highest priority, it is guaranteed its 13µs within every 25µs period, and every lower-priority task collectively has to fit into the remaining 12µs of slack, or a deadline somewhere in the system will be missed. It might seem tempting to run the 10kHz positioning loop, Task 2, every fourth time Task 3 finishes; however, the positioning loop likely takes more than 12µs, since it is generally more expensive than the current control loop. By allowing Task 3 to interrupt Task 2, Task 2 can run for longer — up to 4×12µs — so let us assume Task 2 takes 24µs, leaving 24µs for the main loop. Letting Task 3 preempt Task 2 mid-execution, instead of running Task 2 to completion in one uninterrupted block, is exactly what priority-based scheduling provides over a cooperative scheme: Task 2 makes incremental progress across several of Task 3's periods using whatever slack Task 3 leaves behind, while Task 3's own deadline is never put at risk because it always runs the moment it becomes ready.

Finally, the main task, Task 1, may take a varying amount of time, but it must use less than 10×24µs = 240µs, otherwise the system may stop communicating correctly. Running at the lowest priority, Task 1 only gets the CPU time left over once Tasks 2, 3 and 4 have met their own deadlines; the priority-based scheduler guarantees that slack deterministically, but it remains Task 1's own responsibility to bound its execution within the 240µs budget the higher-priority tasks leave available, since a low priority does not excuse it from the overall real-time contract.

This setup results in a time slicing that can be illustrated by a timeline whose Y-axis represents the task priority the MCU is currently running with:

![Tasks based on Priority](images/TasksPrioritized.drawio.svg)

Similar diagrams can be obtained through a logic analyzer by asserting a GPIO when a task starts and deasserting the GPIO when the task has finished.

The current priority shows which tasks is being executed. The positioning task 2 is exectued at P2 and usually interrupted by the current control task 3, running at the higher priority 3. The exception is execution E that is not interrupted. As the positioning loop updates computes a new state that can be sent to the host, it's period could be adjusted so that a new sample is taken shortly before it is sent to the host. Here, the execution E may update the sample that is then sent to the host by taks 4 that runs at priority P4. Task 4 would even interrupt the current control task, so it has to be very short. Specifically, it would only start a DMA transfer to push out the status message to the bus.

## Priority-Based Resource Management

The tasks above still need to exchange data with each other: Task 4 has to read the status sample that Task 2 last computed, and Task 1 has to hand a new setpoint to Task 2. If that shared data were protected the conventional way — with a lock that a task blocks on when it is already held — priority-based scheduling would lose exactly the guarantee it was introduced to provide: a low-priority task holding the lock can stall a high-priority task that needs it, and if a medium-priority task then preempts the low-priority holder, the high-priority task can be blocked for an unbounded amount of time. This is the classic *priority inversion* problem, and it is what sank Mars Pathfinder's watchdog resets in 1997, the canonical cautionary tale for this topic.

The usual fix in a priority-based scheduler is to not use a blocking lock at all. Instead, the task that is about to access the shared resource raises its own execution priority to the resource's *ceiling priority* — the highest priority of any task that could ever touch that resource — for the duration of the access, and restores its previous priority on exit. While its priority is raised, no task at or below the ceiling can preempt it, so the access is exclusive purely as a side effect of priority, with no separate blocking primitive and no possibility of a lower-priority task holding up a higher-priority one: the maximum time any task can be delayed by resource sharing is bounded to at most one critical section, regardless of how many tasks share the resource, and the scheme is also immune to deadlock between tasks that share more than one resource. Applied to this design, Task 4 would briefly run at its own (already highest, or further elevated) priority while it reads the status sample, so that neither Task 2 nor Task 1 can preempt it mid-read and hand it a half-updated value.

This technique is usually called the Priority Ceiling Protocol (PCP) or, in its simpler and more common embedded form where the priority is raised immediately on entry rather than only on actual contention, Immediate Priority Ceiling, the Priority Protect Protocol, or the Highest Locker Protocol. It is distinct from priority inheritance, which instead raises a resource holder's priority reactively, only once a higher-priority task actually blocks on it; ceiling protocols raise it proactively at lock time, which is what lets them be implemented "for free" using only the priority levels already present in an interrupt controller, without any runtime bookkeeping of who is waiting on what.

### References

Several established RTOSes and standards implement exactly this kind of priority-based resource management. OSEK/VDX OS, and its successor AUTOSAR OS, used across the automotive industry, declare resources statically with a ceiling priority, and their GetResource() / ReleaseResource() API implements the Priority Ceiling Protocol directly. POSIX real-time threads offer the same ceiling-priority mutex semantics through pthread_mutexattr_setprotocol() with PTHREAD_PRIO_PROTECT, available on any POSIX-compliant RTOS such as QNX, VxWorks' POSIX layer, RTEMS, or PREEMPT_RT Linux. RTEMS itself lets semaphores be created with either the Priority Ceiling or the Priority Inheritance protocol as a configurable attribute, and VxWorks offers priority ceiling ("priority protection") as a mutex option alongside priority inheritance. In Ada, the Ravenscar profile goes further and makes this mandatory: pragma Locking_Policy (Ceiling_Locking) makes the Priority Ceiling Protocol for protected objects a language-level part of the concurrency model rather than a library add-on. The same underlying principle — priority-based preemptive scheduling with bounded blocking times for shared resources — also underpins ARINC 653, the partitioned avionics OS standard.
