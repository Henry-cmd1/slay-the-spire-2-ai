# vendor/

Third-party downloads live here and are not committed. `python3 simulator/setup_headless.py` fetches them on first setup:

- `sts2-cli-update-main/`: the open-source headless runner ([aAltria/sts2-cli-update](https://github.com/aAltria/sts2-cli-update), a fork of [wuhao21/sts2-cli](https://github.com/wuhao21/sts2-cli), MIT licensed). Setup patches a copy of its source for the current Steam build.
- `dotnet-sdk-10.0.405-osx-arm64.tar.gz`: the .NET SDK from Microsoft, used only to compile the runner.

Game assemblies are never copied here. Setup reads them from your own Steam install.
