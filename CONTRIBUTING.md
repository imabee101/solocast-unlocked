# Contributing

Reports from other microphones and systems are the most useful thing right now: this was developed on one of each.

**Reporting a result or a problem:** include the output of `sudo ./solocast status`, `./solocast stress` and, if you have it, `sudo ./solocast selftest`.
Say which Linux and PipeWire versions you use. Never attach firmware images or dumps: they contain HP's code.

**Changing something:** [docs/development.md](docs/development.md) explains the layout, the tests and the safety rules. In short:

- `make test` must pass.
- A claim about sound or delay needs a measurement and the command that made it.
- Changes to the flasher need a test that fails without them.
- Keep the docs in step. `make test` checks their links and commands.

**Porting to another microphone:** do not flash this image to it. Other HyperX models use different code, even with the same chip. Start with
reading (`disasm`, `reg`), and prove the way back before the first erase, the way [docs/flashing.md](docs/flashing.md) describes.
