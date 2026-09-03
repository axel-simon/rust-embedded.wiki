# Rust for Real-World Robotics

This repository exemplifies how to write embedded code for safety-critical robotics applications. The contribution lies in the setup of the firmware and the ideas rather than the firmware itself. That being said, the repository contains a fully functional field-oriented motor controller with a simplified DS402 state machine that can form the starting point for more tailored firmwares.

Embedded systems written in Rust are often based on Embassy, a framework that provides a way to program embedded systems in idiomatic Rust code which, in itself, is non-trivial given Rust's stringent requirements on memory ownership. Embassy provides the following main features:

1. It incorporates Rust's async/await concurrency model through the embassy-executor. That means that several tasks can be spawned and each task can suspend itself while waiting for some event.
2. Embassy provides a device-specific hardware abstraction layer (HAL) that abstracts the access to hardware (which by its very nature is in general `unsafe` code). These HALs are specific to each platform (e.g. code written for STM32 that uses GPIOs and ADCs will not run on an NRF device without a rewrite). A HAL can only be compiled on that particular device, so unit tests that include a HAL cannot be written as they do not compile on host.

This repository proposes a different way of programming embedded, safety-critical robotics firmware. It leans on Embassy as much possible, but diverges when there are good reasons. The arguments herein are mine and I am an embedded infrastructure person, not a roboticist, a controls person, or an electrical engineer. Still, I see value in paraphrasing and acting on lessons learned from aforementioned folks.

## Safety-Critical Systems require Unit Tests at the Firmware Level

Main article: [Safety-Critical Software Architecture: A Case for Firmware-Level Unit Testing](SafetyCritical.md)

For a competitive product, a team must be able to cut a new software release rapidly, without resorting to time-intensive testing procedures. In the article, I argue that safety-critical systems will eventually impose many properties that must hold in every release and that these properties must be implemented as unit tests at the firmware level in order to ensure that these testing obligations doesn't slow down cutting a new release.

## A Controls System should use an RTIC-only Concurrency Model and not Embassy's Executor

Main article: [Concurrency in Embedded Systems for Robots](ConcurrencyModel.md)

RTIC provides a way to define a concurrent system where resources are shared through a priority-ceiling protocol. Embassy's executor uses an coorporative multi-tasking model.  Robotics firmware is mostly a control system that periodically performs corrective actions with hard real-time constraints. I argue that a Robotic application is better served with the RTIC priority-ceiling concurrency model.

## Unit Testing at the Firmware Level

Main article: [Unit Testing at the Firmware Level](FirmwareLevelUnitTesting.md)

## Communication Setup for Robotics: A case for UART/Ethernet and against EtherCAT

Main article: [Communication Setup for Robotics](CommunicationSetup.md)

In modern robotics, an AI provides a policy to command the actuators of a robot. The control loop consists of reporting the sensor and motor positions to a central host that then evaluates the policy to determine the next motor commands. Decreasing the control loop period increases the bandwidth of the the controller and thereby the dexterity of the robot. We discuss how communication delays affect the control loop bandwidth and how to keep the delays low.

## The Most Scrappy Way to Talk To Your Limbs

Main article: [Physical Implementation of Communication Links](PhysicalLayer.md)

Higher Ethernet speeds also lower the delays that packets experience during transmission. We detail a 100MBit/s Ethernet solution using automotive 100Base-T1 connections that allows for a daisy chain of motor and sensor boards without relying on cut-through Ethernet switches or other hardware-intense solutions like EtherCAT.
