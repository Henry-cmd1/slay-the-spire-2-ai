"""Build the headless game runner against the installed Steam game.

Supports macOS on Apple Silicon (verified) and Windows x64 (for a compute-only
machine; see docs/STATUS.md). Pass --allow-unverified to build against a
game assembly whose hash differs from the verified Mac build.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tarfile
import urllib.request
import zipfile
from xml.sax.saxutils import escape


from paths import CONFIG

ROOT = Path(__file__).resolve().parents[1]
WINDOWS = platform.system() == "Windows"
SOURCE = ROOT / "vendor/sts2-cli-update-main"
BUILD = ROOT / ".headless"
SDK = ROOT / ".sdk"
SDK_NAME = "dotnet-sdk-10.0.405-win-x64.zip" if WINDOWS else "dotnet-sdk-10.0.405-osx-arm64.tar.gz"
SDK_ARCHIVE = ROOT / "vendor" / SDK_NAME
SDK_URL = f"https://builds.dotnet.microsoft.com/dotnet/Sdk/10.0.405/{SDK_NAME}"
SOURCE_URL = "https://codeload.github.com/aAltria/sts2-cli-update/zip/refs/heads/main"
EXE = "dotnet.exe" if WINDOWS else "dotnet"


def steam_libraries():
    """Steam library folders on Windows: the install from the registry plus libraryfolders.vdf."""
    roots = []
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            roots.append(Path(winreg.QueryValueEx(key, "SteamPath")[0]))
    except OSError:
        pass
    roots.append(Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam")
    for root in list(roots):
        try:
            text = (root / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for match in re.finditer(r'"path"\s+"([^"]+)"', text):
            roots.append(Path(match.group(1).replace("\\\\", "\\")))
    seen, unique = set(), []
    for root in roots:
        if str(root).lower() not in seen:
            seen.add(str(root).lower())
            unique.append(root)
    return unique


def find_game():
    if CONFIG.get("game_dir"):
        return Path(os.path.expanduser(CONFIG["game_dir"]))
    if WINDOWS:
        roots = steam_libraries()
        for root in roots:
            folder = root / "steamapps/common/Slay the Spire 2"
            for data in sorted(folder.glob("data_sts2_windows_*")):
                return data
        return roots[0] / "steamapps/common/Slay the Spire 2/data_sts2_windows_x86_64"
    return (Path.home() / "Library/Application Support/Steam/steamapps/common/Slay the Spire 2"
            / "SlayTheSpire2.app/Contents/Resources/data_sts2_macos_arm64")


GAME = find_game()
GAME_SHA256 = "0dba5816282c6483d9305032acbe1a9be1e5e31b505421834ef7d1e786c19abf"
STEAM_BUILD = "26655341"
OUTPUT = BUILD / "src/Sts2Headless/bin/Debug/net10.0"
DOTNET = OUTPUT / EXE   # the runner's host executable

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
        try:
            shutil.copy2(GAME / name, lib / name)
        except PermissionError:
            # Steam can hold the game files open (updates, verification). Keep the copy we already have.
            if not (lib / name).exists():
                raise
            print(f"Warning: {name} is locked in the game folder; keeping the existing copy in lib", flush=True)

    for project in (BUILD / "src").glob("*/*.csproj"):
        patch_source(project, [("<TargetFramework>net9.0</TargetFramework>",
                                "<TargetFramework>net10.0</TargetFramework>")])

    patch_source(BUILD / "src/Sts2Headless/Program.cs", [(
        '            case "get_map":\n',
        '            case "get_state":\n                return sim.CurrentState();\n\n            case "get_map":\n',
    )])
    # Godot members the game calls that the upstream stubs lack. Without them the Kaiser Crab boss
    # (its Crusher part calls SetVisible) failed to start its fight and the runner went straight
    # to the boss reward: a free Act 2 boss kill (found 2026-12-14).
    patch_source(BUILD / "src/GodotStubs/UI.cs", [(
        "    public bool IsVisibleInTree() => Visible;\n",
        "    public bool IsVisibleInTree() => Visible;\n"
        "    public void SetVisible(bool visible) => Visible = visible;\n"
        "    public bool IsVisible() => Visible;\n",
    )])
    patch_source(BUILD / "src/GodotStubs/Math.cs", [(
        "    public static Vector2I Zero { get; } = new(0, 0);\n",
        "    public static Vector2I Zero { get; } = new(0, 0);\n"
        "    public static Vector2I One { get; } = new(1, 1);\n",
    )])
    # Node.GetIndex is called when the last Decimillipede segment dies (ReattachPower.DoFadeOutOnAllSegments);
    # the missing stub made the method fail to compile and left the fight unfinished (2026-12-15).
    patch_source(BUILD / "src/GodotStubs/Core.cs", [(
        "    public Node? GetParent() => _parent;\n",
        "    public Node? GetParent() => _parent;\n    public int GetIndex(bool includeInternal = false) => _parent == null ? 0 : _parent._children.IndexOf(this);\n",
    )])
    simulator = BUILD / "src/Sts2Headless/RunSimulator.cs"
    # Stopgap for a timing race under full CPU load (found by the optimization thread): bounded
    # waits for background game steps (100 x 10 ms and similar) gave up after 1-3 s and returned a
    # half-finished state. Every such loop exits early when the step completes, so a 5x larger
    # bound costs nothing normally and only waits longer when the machine is busy.
    content = simulator.read_text(encoding="utf-8")
    pattern = re.compile(r"for \(int i = 0; i < (\d+); i\+\+\)(\s*\{\s*_syncCtx\.Pump\(\);)")
    content, count = pattern.subn(lambda m: f"for (int i = 0; i < {int(m.group(1)) * 5}; i++){m.group(2)}", content)
    if count < 8:
        raise RuntimeError(f"Unexpected upstream source: only {count} pump-wait loops found")
    simulator.write_text(content, encoding="utf-8")
    # Knowledge Demon (Act 2 boss) asks for a card choice during the enemy turn. end_turn's waits never
    # checked for a pending selection, timed out after ~11 s and forced a false game_over (victory=false,
    # hp=0). Found by the optimization thread (sts2-fastsim 3c97b0c); same patch without their helper class:
    # the waits stop at a pending selection and the state is returned as a card_select decision.
    text = simulator.read_text(encoding="utf-8")
    start = text.index("private Dictionary<string, object?> DoEndTurn(Player player)")
    end = text.index("private Dictionary<string, object?> DoSelectCardReward", start)
    body = text[start:end]
    pending = "(_cardSelector.HasPending || _cardSelector.HasPendingReward || _pendingBundles != null)"
    loops = body.count("if (_turnStarted.IsSet || _combatEnded.IsSet) break;")
    body = body.replace("if (_turnStarted.IsSet || _combatEnded.IsSet) break;",
                        f"if (_turnStarted.IsSet || _combatEnded.IsSet || {pending}) break;")
    stuck = "if (CombatManager.Instance.IsInProgress && !IsPlayPhase() && !player.Creature.IsDead)"
    stuck_count = body.count(stuck)
    body = body.replace(stuck, stuck[:-1] + f" && !{pending})")
    if loops < 3 or stuck_count < 3:
        raise RuntimeError(f"end_turn patch does not fit: {loops} loops, {stuck_count} stuck checks")
    simulator.write_text(text[:start] + body + text[end:], encoding="utf-8")
    # Kaiser Crab (Crusher / Rocket) death hooks only play audio and background animations, and
    # NAudioManager.Instance is null in the headless runner: killing a part threw a
    # NullReferenceException inside the card's damage action and left the combat stuck, so the same
    # state came back for every action ("Repeated unchanged state: combat_play"; 17 of 512 games on
    # the Mac, 2-3 % of Windows host gate pairs; found 2026-12-15).
    # set_player relics: the old code added unowned mutable relics, so EnterRoom hit a NullReferenceException in
    # RunState.IterateHookListeners (fight-from-spec transplant test, 2026-12-15). AddRelicInternal sets the owner.
    patch_source(simulator, [(
        "                        if (model != null) list.Add(model.ToMutable());\n",
        "                        if (model != null) player.AddRelicInternal(model.ToMutable(), -1, true);\n",
    )])
    # set_player: optional deck_upgraded (0/1 per deck entry) upgrades the created cards (transplant test, 2026-12-15).
    patch_source(simulator, [
        ('                foreach (var cEl in deckEl.EnumerateArray())\n',
         '                int deckPos = -1;\n                System.Text.Json.JsonElement upEl = default;\n                bool hasUp = args.TryGetValue("deck_upgraded", out upEl) && upEl.ValueKind == System.Text.Json.JsonValueKind.Array;\n                var ups = hasUp ? upEl.EnumerateArray().Select(u => u.GetInt32()).ToList() : new List<int>();\n                foreach (var cEl in deckEl.EnumerateArray())\n'),
        ('                        player.Deck.AddInternal(card, silent: true);\n',
         '                        player.Deck.AddInternal(card, silent: true);\n                        deckPos++;\n                        if (deckPos < ups.Count && ups[deckPos] > 0 && card.IsUpgradable)\n                        {\n                            card.UpgradeInternal();\n                            card.FinalizeUpgradeInternal();\n                        }\n'),
    ])
    patch_source(simulator, [
        ("        PatchTalkCmd();\n", "        PatchTalkCmd();\n        PatchSkipVisualDeathHooks();\n"),
        ("    private static void PatchTalkCmd()\n",
         "    private static void PatchSkipVisualDeathHooks()\n"
         "    {\n"
         "        try\n"
         "        {\n"
         "            var harmony = new Harmony(\"sts2headless.deathfx\");\n"
         "            var prefix = typeof(YieldPatches).GetMethod(nameof(YieldPatches.SkipBeforeDeathPrefix),\n"
         "                System.Reflection.BindingFlags.Static | System.Reflection.BindingFlags.Public);\n"
         "            foreach (var name in new[] { \"Crusher\", \"Rocket\" })\n"
         "            {\n"
         "                var type = typeof(CombatManager).Assembly.GetType(\"MegaCrit.Sts2.Core.Models.Monsters.\" + name);\n"
         "                var method = type?.GetMethod(\"BeforeDeath\", System.Reflection.BindingFlags.Public | System.Reflection.BindingFlags.Instance | System.Reflection.BindingFlags.DeclaredOnly);\n"
         "                if (method != null) harmony.Patch(method, new HarmonyMethod(prefix));\n"
         "                else Console.Error.WriteLine($\"[WARN] Could not find {name}.BeforeDeath to patch\");\n"
         "            }\n"
         "            // Decimillipede: killing the last segment fades the whole group out with Godot node calls the\n"
         "            // stubs lack (MissingMethodException Node.GetIndex), which left the combat unfinished.\n"
         "            var reattach = typeof(CombatManager).Assembly.GetType(\"MegaCrit.Sts2.Core.Models.Powers.ReattachPower\");\n"
         "            var fade = reattach?.GetMethod(\"DoFadeOutOnAllSegments\", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Instance);\n"
         "            var skip = typeof(YieldPatches).GetMethod(nameof(YieldPatches.SkipVoidPrefix),\n"
         "                System.Reflection.BindingFlags.Static | System.Reflection.BindingFlags.Public);\n"
         "            if (fade != null) harmony.Patch(fade, new HarmonyMethod(skip));\n"
         "            else Console.Error.WriteLine(\"[WARN] Could not find ReattachPower.DoFadeOutOnAllSegments to patch\");\n"
         "        }\n"
         "        catch (Exception ex)\n"
         "        {\n"
         "            Console.Error.WriteLine($\"[WARN] Failed to patch BeforeDeath hooks: {ex.Message}\");\n"
         "        }\n"
         "    }\n\n"
         "    private static void PatchTalkCmd()\n"),
        ("        public static bool TalkCmdPlayPrefix(",
         "        public static bool SkipVoidPrefix() => false;\n\n"
         "        public static bool SkipBeforeDeathPrefix(ref System.Threading.Tasks.Task __result)\n"
         "        {\n"
         "            __result = System.Threading.Tasks.Task.CompletedTask;\n"
         "            return false;\n"
         "        }\n\n"
         "        public static bool TalkCmdPlayPrefix("),
    ])
    patch_source(simulator, [
        (
            "                        if (!task.IsCompleted) task.Wait(2000);\n"
            "                        _syncCtx.Pump();\n"
            "                    }\n"
            "                    catch (Exception ex) { Log($\"Event choose: {ex.Message}\"); }",
            "                        if (!task.IsCompleted) task.Wait(2000);\n"
            "                        _syncCtx.Pump();\n"
            "                        // Settle (setup_headless.py): the option's task can finish before its card prompt\n"
            "                        // is raised; looking too early made the same seed give different events.\n"
            "                        int quiet = 0;\n"
            "                        for (int settle = 0; settle < 400 && quiet < 20; settle++)\n"
            "                        {\n"
            "                            _syncCtx.Pump();\n"
            "                            if (_cardSelector.HasPending || _cardSelector.HasPendingReward || _pendingBundles != null) break;\n"
            "                            if (RunManager.Instance.ActionExecutor.IsRunning || !task.IsCompleted) quiet = 0; else quiet++;\n"
            "                            Thread.Sleep(5);\n"
            "                        }\n"
            "                        if (_cardSelector.HasPending || _cardSelector.HasPendingReward || _pendingBundles != null)\n"
            "                        {\n"
            "                            WaitForActionExecutor();\n"
            "                            return DetectDecisionPoint();\n"
            "                        }\n"
            "                    }\n"
            "                    catch (Exception ex) { Log($\"Event choose: {ex.Message}\"); }",
        ),
        (
            "    private Dictionary<string, object?> DetectDecisionPoint()",
            "    // Lets a client re-read the state after a failed action (added by setup_headless.py).\n"
            "    public Dictionary<string, object?> CurrentState() => DetectDecisionPoint();\n\n"
            "    private Dictionary<string, object?> DetectDecisionPoint()",
        ),
        (
            '            Log($"Bought relic: {entry.Model.GetType().Name} for {entry.Cost}g");',
            '            task.GetAwaiter().GetResult();\n'
            '            Log("Relic purchase action completed");',
        ),
        (
            "RunManager.Instance.SetUpSavedSinglePlayer(_runState, save);",
            # The game renamed SetUpSavedSinglePlayer; call SetUpSavedSingleplayer by reflection
            # so load_save works (fight replays: a loaded save replays deterministically).
            '{ var setUp = typeof(RunManager).GetMethod("SetUpSavedSingleplayer", BindingFlags.Instance | '
            'BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic)!; '
            'var callArgs = setUp.GetParameters().Select(pi => pi.ParameterType.IsInstanceOfType(_runState) ? '
            '(object?)_runState : pi.ParameterType.IsInstanceOfType(save) ? save : '
            'pi.ParameterType.IsInstanceOfType(netService) ? netService : pi.HasDefaultValue ? pi.DefaultValue : null).ToArray(); '
            'setUp.Invoke(setUp.IsStatic ? null : RunManager.Instance, callArgs); }',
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
            [SDK / EXE, "build", project, "--configfile", nuget_config,
             "-m:1", "-p:UseSharedCompilation=false", "-p:NuGetAudit=false"],
            env=env, cwd=BUILD, stdout=handle, stderr=subprocess.STDOUT, check=False,
        )
    if result.returncode:
        raise RuntimeError(f"Runner build failed. See {log}.")


def configure_runtime():
    for path in GAME.iterdir():
        # Use the compiled Godot stubs and load the game assembly through lib/.
        if path.suffix in {".dll", ".dylib", ".so"} and path.name not in {"GodotSharp.dll", "sts2.dll"}:
            target = OUTPUT / path.name
            if not target.exists() and not target.is_symlink():
                if WINDOWS:  # symlinks need admin rights on Windows
                    shutil.copy2(path, target)
                else:
                    target.symlink_to(path)
    shutil.copy2(SDK / EXE, DOTNET)
    host = OUTPUT / "host"
    if not host.exists():
        if WINDOWS:
            shutil.copytree(SDK / "host", host)
        else:
            host.symlink_to(SDK / "host", target_is_directory=True)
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


def setup_fingerprint():
    """Hash of this script: a worker rebuilds the runner when it changes."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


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
    if not (SDK / EXE).is_file() and not SDK_ARCHIVE.is_file():
        download(SDK_URL, SDK_ARCHIVE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-unverified", action="store_true",
                        help="Build even if sts2.dll differs from the verified Mac build.")
    args = parser.parse_args()
    if not GAME.is_dir():
        raise RuntimeError(f"Slay the Spire 2 is not installed at {GAME}. "
                           'Set "game_dir" in config.json to the folder that holds sts2.dll.')
    assembly_hash = hashlib.sha256((GAME / "sts2.dll").read_bytes()).hexdigest()
    if assembly_hash != GAME_SHA256:
        message = (f"Installed game assembly is unverified ({assembly_hash}). "
                   f"This setup targets Steam build {STEAM_BUILD}.")
        if not args.allow_unverified:
            raise RuntimeError(message + " Rerun with --allow-unverified to try anyway.")
        print("Warning: " + message, flush=True)
    fetch_dependencies()
    if not (SDK / EXE).is_file():
        SDK.mkdir(exist_ok=True)
        if SDK_ARCHIVE.suffix == ".zip":
            with zipfile.ZipFile(SDK_ARCHIVE) as archive:
                archive.extractall(SDK)
        else:
            with tarfile.open(SDK_ARCHIVE) as archive:
                archive.extractall(SDK, filter="data")
    stage_runner()
    configure_build()
    configure_runtime()
    (BUILD / "setup.sha256").write_text(setup_fingerprint(), encoding="utf-8")
    print("Runner built. Run python3 simulator/first_fight.py --smoke to verify it.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, tarfile.TarError, zipfile.BadZipFile) as error:
        raise SystemExit(str(error))
