"""Build the local Apple Silicon runner for the verified Steam assembly."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import urllib.request
import zipfile
from xml.sax.saxutils import escape


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "vendor/sts2-cli-update-main"
BUILD = ROOT / ".headless"
SDK = ROOT / ".sdk"
SDK_ARCHIVE = ROOT / "vendor/dotnet-sdk-10.0.405-osx-arm64.tar.gz"
SDK_URL = "https://builds.dotnet.microsoft.com/dotnet/Sdk/10.0.405/dotnet-sdk-10.0.405-osx-arm64.tar.gz"
SOURCE_URL = "https://codeload.github.com/aAltria/sts2-cli-update/zip/refs/heads/main"
GAME = (
    Path.home()
    / "Library/Application Support/Steam/steamapps/common/Slay the Spire 2"
    / "SlayTheSpire2.app/Contents/Resources/data_sts2_macos_arm64"
)
GAME_SHA256 = "0dba5816282c6483d9305032acbe1a9be1e5e31b505421834ef7d1e786c19abf"
STEAM_BUILD = "26655341"
OUTPUT = BUILD / "src/Sts2Headless/bin/Debug/net10.0"

DEPENDENCIES = (
    "sts2.dll", "SmartFormat.dll", "SmartFormat.ZString.dll", "Sentry.dll",
    "Steamworks.NET.dll", "MonoMod.Backports.dll", "MonoMod.ILHelpers.dll",
    "0Harmony.dll", "System.IO.Hashing.dll", "Sentry.Godot.dll",
)


def patch_source(path, replacements):
    content = path.read_text(encoding="utf-8")
    for old, new in replacements:
        if content.count(old) != 1:
            raise RuntimeError(f"Unexpected upstream source in {path.name}: {old.strip()}")
        content = content.replace(old, new)
    path.write_text(content, encoding="utf-8")


def stage_runner():
    for name in ("src", "localization_eng", "localization_zhs"):
        shutil.copytree(SOURCE / name, BUILD / name, dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("bin", "obj"))

    lib = BUILD / "lib"
    lib.mkdir(exist_ok=True)
    for name in DEPENDENCIES:
        shutil.copy2(GAME / name, lib / name)

    for project in (BUILD / "src").glob("*/*.csproj"):
        patch_source(project, [("<TargetFramework>net9.0</TargetFramework>",
                                "<TargetFramework>net10.0</TargetFramework>")])

    simulator = BUILD / "src/Sts2Headless/RunSimulator.cs"
    patch_source(simulator, [
        (
            '            Log($"Bought relic: {entry.Model.GetType().Name} for {entry.Cost}g");',
            '            task.GetAwaiter().GetResult();\n'
            '            Log("Relic purchase action completed");',
        ),
        (
            "RunManager.Instance.SetUpSavedSinglePlayer(_runState, save);",
            'if (save != null) return Error("Save loading is unavailable in this build.");',
        ),
        (
            "card.DynamicVars.Damage.BaseValue,\n"
            "                    MegaCrit.Sts2.Core.ValueProps.ValueProp.Move, card);",
            "card.DynamicVars.Damage, card, play);",
        ),
        (
            "        // Install inline sync context on main thread",
            """        // Initialize base-game content ordering for a headless run without mods.
        var gameAssembly = typeof(RunManager).Assembly;
        var flags = BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic;
        var modManager = gameAssembly.GetType("MegaCrit.Sts2.Core.Modding.ModManager", true)!;
        var state = modManager.GetProperty("State", flags)!;
        state.SetValue(null, Enum.Parse(state.PropertyType, "Initialized"));
        gameAssembly.GetType("MegaCrit.Sts2.Core.Modding.AssemblyInfo", true)!
            .GetMethod("Init", flags)!.Invoke(null, null);

        // Install inline sync context on main thread""",
        ),
    ])


def configure_build():
    # The SDK compiles against the assemblies supplied with the game. This
    # avoids downloading a targeting pack and avoids binding to .NET 10 at runtime.
    (reference_pack,) = SDK.glob("packs/Microsoft.NETCore.App.Ref/*/ref/net10.0")
    references = sorted(GAME / item.name for item in reference_pack.glob("*.dll")
                        if (GAME / item.name).is_file())
    references.append(GAME / "System.Private.CoreLib.dll")
    items = "\n".join(
        f'<Reference Include="{dll.stem}"><HintPath>{escape(str(dll))}</HintPath>'
        "<Private>false</Private></Reference>"
        for dll in references
    )
    (BUILD / "src/Directory.Build.props").write_text(
        "<Project><PropertyGroup>"
        "<DisableImplicitFrameworkReferences>true</DisableImplicitFrameworkReferences>"
        "<UseAppHost>false</UseAppHost>"
        "</PropertyGroup><ItemGroup>" + items + "</ItemGroup></Project>",
        encoding="utf-8",
    )
    nuget_config = BUILD / "NuGet.Config"
    nuget_config.write_text(
        "<configuration><packageSources><clear /></packageSources></configuration>",
        encoding="utf-8",
    )
    env = dict(os.environ, DOTNET_CLI_HOME=str(ROOT / ".dotnet-cli"),
               DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_GENERATE_ASPNET_CERTIFICATE="false",
               MSBUILDDISABLENODEREUSE="1")
    project = BUILD / "src/Sts2Headless/Sts2Headless.csproj"
    log = BUILD / "build.log"
    with log.open("w", encoding="utf-8") as handle:
        result = subprocess.run(
            [SDK / "dotnet", "build", project, "--configfile", nuget_config,
             "-m:1", "-p:UseSharedCompilation=false", "-p:NuGetAudit=false"],
            env=env, cwd=BUILD, stdout=handle, stderr=subprocess.STDOUT, check=False,
        )
    if result.returncode:
        raise RuntimeError(f"Runner build failed. See {log}.")


def configure_runtime():
    for path in GAME.iterdir():
        # Use the compiled Godot stubs and load the game assembly through lib/.
        if path.suffix in {".dll", ".dylib"} and path.name not in {"GodotSharp.dll", "sts2.dll"}:
            target = OUTPUT / path.name
            if not target.exists() and not target.is_symlink():
                target.symlink_to(path)
    shutil.copy2(SDK / "dotnet", OUTPUT / "dotnet")
    if not (OUTPUT / "host").is_symlink():
        (OUTPUT / "host").symlink_to(SDK / "host", target_is_directory=True)
    shutil.copy2(GAME / "sts2.runtimeconfig.json", OUTPUT / "Sts2Headless.runtimeconfig.json")

    game_deps = json.loads((GAME / "sts2.deps.json").read_text(encoding="utf-8"))
    deps_path = OUTPUT / "Sts2Headless.deps.json"
    runner_deps = json.loads(deps_path.read_text(encoding="utf-8"))
    game_target = game_deps["targets"][game_deps["runtimeTarget"]["name"]]
    runner_target = runner_deps["targets"][runner_deps["runtimeTarget"]["name"]]
    for name, entry in game_target.items():
        if name.startswith("runtimepack.Microsoft.NETCore.App.Runtime."):
            runner_target[name] = entry
            runner_deps["libraries"][name] = game_deps["libraries"][name]
    deps_path.write_text(json.dumps(runner_deps), encoding="utf-8")


def download(url, path):
    print(f"Downloading {url}", flush=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".part")
    with urllib.request.urlopen(url, timeout=60) as response, temporary.open("wb") as handle:
        shutil.copyfileobj(response, handle)
    temporary.replace(path)


def fetch_dependencies():
    """Download the open-source headless runner and the .NET SDK on first setup."""
    if not (SOURCE / "src/Sts2Headless/RunSimulator.cs").is_file():
        archive = ROOT / "vendor/sts2-cli-update-main.zip"
        download(SOURCE_URL, archive)
        with zipfile.ZipFile(archive) as bundle:
            bundle.extractall(ROOT / "vendor")
        archive.unlink()
    if not (SDK / "dotnet").is_file() and not SDK_ARCHIVE.is_file():
        download(SDK_URL, SDK_ARCHIVE)


def main():
    if not GAME.is_dir():
        raise RuntimeError(f"Slay the Spire 2 is not installed at {GAME}.")
    assembly_hash = hashlib.sha256((GAME / "sts2.dll").read_bytes()).hexdigest()
    if assembly_hash != GAME_SHA256:
        raise RuntimeError(f"Installed game assembly is unverified ({assembly_hash}). "
                           f"This setup targets Steam build {STEAM_BUILD}.")
    fetch_dependencies()
    if not (SDK / "dotnet").is_file():
        SDK.mkdir(exist_ok=True)
        with tarfile.open(SDK_ARCHIVE) as archive:
            archive.extractall(SDK, filter="data")
    stage_runner()
    configure_build()
    configure_runtime()
    print("Runner built. Run python3 simulator/first_fight.py --smoke to verify it.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, tarfile.TarError, zipfile.BadZipFile) as error:
        raise SystemExit(str(error))
