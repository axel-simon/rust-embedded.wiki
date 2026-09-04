# Rust for Real-World Robotics

This repository exemplifies how to write embedded code for safety-critical robotics applications. The contribution lies in the setup of the firmware and the ideas rather than the firmware itself. That being said, the repository contains a mostly functional field-oriented motor controller with a simplified DS402 state machine that can form the starting point for more tailored firmwares.
(Currently, there is only a high-speed voltage control loop.)

Embedded systems written in Rust are often based on Embassy, a framework that provides a way to program embedded systems in idiomatic Rust code which, in itself, is non-trivial given Rust's stringent requirements on memory ownership. Embassy provides the following main features:

1. It incorporates Rust's async/await concurrency model through the embassy-executor. That means that several tasks can be spawned and each task can suspend itself while waiting for some event.
2. Embassy provides a device-specific hardware abstraction layer (HAL) that abstracts the access to hardware (which by its very nature is in general `unsafe` code). These HALs are specific to each platform (e.g. code written for STM32 that uses GPIOs and ADCs will not run on an NRF device without a rewrite). A HAL can only be compiled on that particular device, so unit tests that include a HAL cannot be written as they do not compile on host.

This repository proposes a different way of programming embedded, safety-critical robotics firmware. It leans on Embassy as much possible, but diverges when there are good reasons.

**Disclaimer:** The arguments herein are mine and I am an embedded infrastructure person, not a roboticist, a controls person, nor an electrical engineer. Still, I see value in paraphrasing and acting on lessons learned from aforementioned folks.

## Safety-Critical Systems require Unit Tests at the Firmware Level

Main article: [Safety-Critical Software Architecture: A Case for Firmware-Level Unit Testing](SafetyCritical)

For a competitive product, a team must be able to cut a new software release rapidly, meaning that the time required to test a release must be minimized. In the article, I argue that safety-critical systems will eventually impose many properties that must hold in every release and therefore must be tested for every release. Only when these properties are tested through unit tests at the firmware level can the testing obligations be satsified without slowing down the release process.

## A Controls System should use an RTIC-only Concurrency Model and not Embassy's Executor

Main article: [Concurrency in Embedded Systems for Robots](ConcurrencyModel)

RTIC provides a way to define a concurrent system where resources are shared through a priority-ceiling protocol. Embassy's executor uses an coorporative multi-tasking model.  Robotics firmware is mostly a control system that periodically performs corrective actions with hard real-time constraints. I argue that a Robotic application is better served with the RTIC priority-ceiling concurrency model than with the event-driven Embassy executor.

## Unit Testing at the Firmware Level

Main article: [Unit Testing at the Firmware Level](FirmwareLevelUnitTesting)

Testing a firmware as a whole requires that peripheral drivers of the MCU are replaced by fakes. Embassy provides different hardware abstraction layers (HAL), generally one HAL per MCU device. We explain the challenges in replacing device-specific HALs with device-specific fakes and then argue for introducing an abstract peripheral API that is tailored to the application domian (like robotics).

## Communication Setup for Robotics: Control Theory And Communication Overhead

Main article: [Communication Setup for Robotics](CommunicationSetup)

In modern robotics, an AI provides a policy to command the actuators of a robot. The control loop consists of reporting the sensor and motor positions to a central host that then evaluates the policy to determine the next motor commands. Decreasing the control loop period increases the bandwidth of the the controller and thereby the dexterity of the robot. We discuss how communication delays affect the control loop bandwidth and how to setup the communication channels to maximally utilize the communication channel.

## Quantitative Analysis of Communication Delays

Main article: [Physical Implementation of Communication Links](PhysicalLayer)

Higher Ethernet speeds also lower the delays that packets experience during transmission. Yet, many chose EtherCAT at 100MBit/s over Gigabit Ethernet. We analyze the communication overhead of a variety of UART and Ethernet solution. In particular, we provide the most scrappy way of connecting your limbs with Ethernet that has a competitive latency and is cheap.
