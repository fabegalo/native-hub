# Native Hub

[Português](README.pt-BR.md) · [Native Projects](https://fabegalo.github.io/native-projects/)

A desktop manager for the eleven Native Projects consoles. Install a release, update it in place and open the project's own launcher.

**[Download Native Hub](https://github.com/fabegalo/native-hub/releases)** · Extract the complete archive, then open the app. Python and Qt are bundled. The build instructions below are for contributors.

![Native Hub catalog on Windows](docs/catalog.png)

## Using the Hub

Choose the library under **Ajustes**, then select **Instalar**. A project is available only when its official GitHub release includes a matching OS and CPU archive with a SHA-256 digest. The Hub checks the size and digest before extraction. The check relies on the publisher's GitHub account. It is not an independent signature.

Previews are visible by default. Console auto-updates are optional. The Hub itself checks for stable releases at startup, verifies the download and tests it in a separate folder. Reopen the same shortcut to use the update. If the update fails to start, the previous Hub remains available. Use the refresh button to bypass the one-hour catalog cache. Already installed launchers can open offline.

Only Hub installations in the selected folder are managed. Switching folders does not migrate files. Each launcher retains its own runtime, prerequisites, games, firmware and saves. **⋯** offers verification, the installation folder, release notes and removal. Removal keeps added and modified files. Close the console before updating. If local changes conflict with an update, back them up and resolve the conflict first.

## Development

Python 3.13 and a desktop with Qt 6 support are required to build. Run these commands in a virtual environment.

```sh
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests
python main.py
python build.py
```

Keep the entire `.local/dist/native-hub` folder together. Run `native-hub.exe` on Windows or `./native-hub` on Linux and macOS. The catalog targets x64 and ARM64. Windows x64 has been tested with real console archives. Other platforms need real launch validation. The UI is currently in Brazilian Portuguese.

[BSD-3-Clause](LICENSE) · [Console icon credits](THIRD_PARTY.txt) · [Runtime notices](licenses/README.md)
