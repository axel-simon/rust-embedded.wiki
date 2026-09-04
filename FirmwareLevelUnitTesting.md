# Unit Testing at the Firmware Level

**Note: this section is half-baked. It should eventually provide an argument as to why an abstract peripherals API is preferable over creating a fake for e.g. the `embedded-stm32` crate.**

[SafetyCritical.md](SafetyCritical) argues why safety-critical robotics firmware needs unit tests that exercise the whole application, not just individual functions in isolation. This page is about how that is actually done in this repository, end to end, without any hardware attached.

## Every peripheral is a trait, with two backends

The `peripherals` crate defines each peripheral — GPIO, clock, ADC, DMA, quadrature encoder, PWM, math coprocessor — as a trait in `src/api/`, with two implementations: a real one in `src/stm32g4/`, gated to `cfg(target_arch = "arm")`, and a fake one in `src/fake/` that runs on `std` and is available on every other target. Firmware code is written once against the trait; which backend it actually gets is decided by a single type alias in `esc1_discovery`:

```rust
#[cfg(not(target_arch = "arm"))]
pub use peripherals::fake as backend;
#[cfg(target_arch = "arm")]
pub use peripherals::stm32g4 as backend;
```

`esc1_discovery::initialize()` builds a `BoardPeripherals` out of `backend::gpio::Gpio`, `backend::adc::Adc`, and so on — real drivers when cross-compiled for the chip, fakes everywhere else. No firmware crate has to know or care which one it got.

## RTIC gets the same treatment

The concurrency layer is faked the same way. `#[rtic_shim::app(...)]` re-exports `rtic_real`'s real `#[rtic::app]` on `target_arch = "arm"`, and `rtic_fake`'s host-only stand-in everywhere else, so firmware like `motor_control` builds real RTIC — with its priority-ceiling `Mutex` enforcing resource access — on the chip, and a plain, non-concurrent equivalent on the host, from the same source. `rtic_shim::Mutex::lock()` is real RTIC's lock on hardware; on the host it's a blanket impl that just calls the closure directly, since there is no interrupt-driven scheduler to protect against.

## Tests drive the firmware struct directly

Because every dependency a firmware crate holds — peripherals and RTIC resources alike — is trait-typed, a `#[cfg(test)] mod tests` can construct the same `Firmware`/`app` types the real chip uses, but wired to fakes, and drive them directly: inject stimuli (an ADC reading, a GPIO edge, a potentiometer position) and assert on outputs (a PWM duty cycle, a logged fault, a DS402 state transition). `motor_control`'s own test suite does exactly this — for example `opens_adc1_adc2_and_pwm_with_the_expected_options`, `adc_isr_fires_automatically_from_the_pwm_trigger_out`, `firmware_commands_current_control_from_the_potentiometer_while_operation_enabled`, and `quick_stop_active_automatically_clears_back_to_switch_on_disabled` — covering both the happy path and the fault-recovery paths SafetyCritical.md argues are the ones most worth locking down with a test.

## No flags, no separate test harness

The workspace's `.cargo/config.toml` sets no default `--target`, so plain `cargo test -p <crate>` already builds for the host. The `cfg(target_arch = "arm")`-gated real drivers — and `stm32-metapac`, the one dependency that pulls in — are never compiled during a host test run at all, so there is no risk of the real hardware path silently breaking the build people actually run day to day. Flashing real hardware is the one case that needs `--target thumbv7em-none-eabihf` spelled out explicitly; everything else, including editor tooling and `cargo clippy`, targets the host by default.
