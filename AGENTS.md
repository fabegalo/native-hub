# Native Hub

**Protect the user's computer.** Performance gains must come from the project’s code. Never write to the host Windows Registry or change the user’s system settings. This applies to builds, installation, launchers, runtime, tools, benchmarks and CI. Do not change power plans, clocks, voltage, driver profiles, services, security settings or persistent environment variables. Do not force high performance or elevated process priority, prevent sleep or generate artificial load to raise FPS. Keep configuration and emulated system state in project-owned files. Read-only telemetry, accurate timers and guest scheduling are allowed. Measure comparable workloads with normal host settings and preserve fidelity, timing and audio.

Native Hub manages public Native Projects releases. The eleven consoles keep their own launchers and runtimes. Keep Hub operations independent of source checkouts, developer tools, personal credentials and machine-specific paths. Do not distribute games, firmware or private state.

Use Python 3.13 and the pinned dependencies in the README. Keep generated content under .local/. Use synthetic offline tests for routine changes. When packaging or install behavior changes, exercise a real public archive in an isolated library, including the individual launcher. Distinguish automated builds from tested installations.

Only accept matching archives from the listed official repositories. Check the OS, architecture, size, SHA-256, extraction paths and launcher. Preserve user files on update, recovery and removal. Test conflicts, interrupted writes and offline startup. Preserve per-project prerequisites. Do not install external toolchains on behalf of a console.

Report actual results in Portuguese. Follow the Native Projects publication contract. No public release, new tag or change to other repositories without explicit authorization.
