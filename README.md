# Houdini MCP

<!-- mcp-name: io.github.JTCHE/houdini-mcp -->

<img src="https://raw.githubusercontent.com/JTCHE/houdini-mcp/refs/heads/main/public/cover.png" alt="An illustration titled &quot;Houdini MCP&quot;, showing three agent platforms linked to the NodebookMD icon" />

<p align="center">
  <a href="https://pypi.org/project/houdini-mcp-server/"><img src="https://img.shields.io/pypi/v/houdini-mcp-server?color=blue" alt="PyPI Version"/></a>
  <a href="https://github.com/JTCHE/houdini-mcp/blob/main/LICENSE"><img src="https://img.shields.io/github/license/JTCHE/houdini-mcp?color=blue" alt="License: MIT"/></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/python-3.10%2B-blue?logo=python&logoColor=white" alt="Python 3.10+"/></a>
  <a href="https://modelcontextprotocol.io/"><img src="https://img.shields.io/badge/MCP-compatible-green" alt="MCP Compatible"/></a>
  <a href="https://www.sidefx.com/"><img src="https://img.shields.io/badge/Houdini-20.5%20%7C%2021.0%20%7C%2022.0-orange" alt="Houdini 20.5, 21.0 and 22.0"/></a>
  <a href="https://glama.ai/mcp/servers/JTCHE/houdini-mcp"><img src="https://glama.ai/mcp/servers/JTCHE/houdini-mcp/badges/score.svg" alt="HoudiniMCP MCP server – quality and maintenance score on Glama"></a>
</p>

Connect SideFX Houdini to Claude, Codex, Gemini, Cursor, opencode or pi.

This MCP provides **Full Markdown Documentation** and **Viewport Screenshots** support to your agents of choice, enabling strong feedback loops and autonomous workflows.

## Install

**Windows**

```powershell
powershell -c "irm https://raw.githubusercontent.com/JTCHE/houdini-mcp/main/bootstrap.bat -OutFile bootstrap.bat; .\bootstrap.bat"
```

**macOS / Linux**

```bash
curl -sSL https://raw.githubusercontent.com/JTCHE/houdini-mcp/main/bootstrap.sh | bash
```

**uv**

```bash
uv tool install houdini-mcp-server && houdinimcp-install
```

The installer adds the plugin to Houdini and the server to your AI clients of choice. Restart both.\
pi also needs `pi install npm:pi-mcp-adapter`.

**Claude plugin**

This repository is also a Claude plugin, for Claude Code and for Cowork on your computer. It needs [uv](https://docs.astral.sh/uv/).
The plugin starts a headless Houdini without setup. To connect the Houdini that you have open, ask Claude to run the `houdini-setup` skill.

<details>
<summary><b>What the plugin runs</b></summary>

- `uv run --frozen` builds an environment from `uv.lock` in the plugin folder, then starts the MCP server from this repository.
- The server talks to Houdini on `localhost` only. It starts `hython`, or `houdini` on request, from your Houdini install, and `ffmpeg` to encode a flipbook movie.
- `docs` reads the documentation out of your Houdini install with [houdinimd-docs](https://pypi.org/project/houdinimd-docs/). It sends nothing over the network.
- `houdini-setup` writes the HoudiniMCP package into your Houdini preferences folder, after you approve it.
- No tool sends data to a remote service. `execute` runs any Python that Claude writes in your Houdini session.

</details>

## Tools

|             |                                                                                                                           |
| ----------- | ------------------------------------------------------------------------------------------------------------------------- |
| **Read**    | `scene_overview` `node_inspect` `geometry_inspect` `stage_inspect` `select` `console`                                     |
| **Edit**    | `node_edit` `parm_set` `connect` `hda` `batch`                                                                            |
| **Run**     | `cook` `render` `pdg` `playbar` `scene_file`                                                                              |
| **See**     | `capture`: the viewport, a camera, four views or a flipbook                                                               |
| **Code**    | `execute`: Python, HScript, expressions, VEX check                                                                        |
| **Docs**    | `docs`: the Houdini documentation of your build, offline, from [houdinimd-docs](https://pypi.org/project/houdinimd-docs/) |
| **Session** | `session`: status; starts Houdini headless or with its window                                                             |

No Houdini open? The server starts a headless `hython`.

`batch` builds a whole network in one call, and it is all or nothing: a failed
step undoes the steps before it. A build that works comes back with the cooked
point and primitive counts, and the nodes with errors.

### One layout for every network

`node_edit` mode `layout` does for a Houdini network what Prettier does for code.
The graph alone decides the result: two people who lay out the same network get
the same picture, and a second run moves nothing. It works in SOP, LOP, DOP, TOP,
VOP and Copernicus networks.

- The chain that ends in the main result is one straight line.
- A branch stands to its right, one row above its reader. It goes to the left
  when fewer wires cross there.
- A source that is read further down stands further out, so wires nest.
- A long wire goes down in its own lane, and a network dot turns it in.
- A network box stays one block.

A network that an agent builds stays in this layout after each change. A network
that you placed by hand stays as it is until you ask.

> **Warning:** `execute` runs any Python in Houdini. Save your work.

<details>
<summary><b>House rules: tell agents how you work</b></summary>

Write your rules in `rules.md`, as a Markdown list in plain words. The agent reads them when it starts.

| System  | File                                                  |
| ------- | ----------------------------------------------------- |
| Windows | `%LOCALAPPDATA%\HoudiniMCP\rules.md`                  |
| macOS   | `~/Library/Application Support/HoudiniMCP/rules.md`   |
| Linux   | `~/.local/share/houdinimcp/rules.md`                  |

```markdown
- cache-simulations
- playblast-caches: not for colliders
- Our shots start at frame 1001.
```

An item that starts with one of these names also turns on a check in Houdini. All of them are off until you name them.

| Name                | What it does                                                                                            |
| ------------------- | ------------------------------------------------------------------------------------------------------- |
| `cache-simulations` | Refuses to cook a simulation live past its first 24 frames: it goes into a File Cache.                   |
| `clean-networks`    | Refuses a save while a network that the agent changed has layout faults, and asks for a strict node style. |
| `playblast-caches`  | Asks for a playblast after each cache write.                                                             |
| `no-bypass`         | Refuses scripts that start their own Houdini, and HScript that saves, renders or cooks.                  |

A change of the checks works at once. Restart the AI client to give the agent the new text.

Two rules are always on. A cache on disk is written over only when you ask for it, and a commercial scene never becomes non-commercial.

</details>

<details>
<summary><b>Troubleshooting</b></summary>

| Problem                                     | Fix                                                                                                                                                      |
| ------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------- |
| No Houdini listens for the bridge           | Start Houdini, or click **Toggle MCP Server** on the HoudiniMCP shelf.                                                                                   |
| No HoudiniMCP shelf                         | Restart Houdini. `houdinimcp-install --list` shows where the plugin went.                                                                                |
| Houdini started from Git Bash has no plugin | Git Bash sets `HOME`. Set the user variable `HOUDINI_USER_PREF_DIR` to `%USERPROFILE%\Documents\houdini__HVER__`.                                        |
| `capture` says there is no viewport         | The session is headless. Call `session` with `action="start_gui"`: its window is hidden.                                                                 |
| You must have a fixed port                  | Set `HOUDINIMCP_PORT` for Houdini and for the bridge. Without it, the plugin takes a free port from the operating system and tells the bridge which one. |

</details>

<details>
<summary><b>For agents and scripts</b></summary>

Without a terminal, the installer asks nothing and takes the defaults.

```bash
houdinimcp-install --list          # Houdini installs and clients found, as JSON
houdinimcp-install --yes --json    # newest Houdini, every client found; JSON report
houdinimcp-install --houdini-version 22.0 --harness claude-code --yes
houdinimcp-install --dry-run --yes # change nothing
houdinimcp-install --uninstall     # remove the plugin and every client entry
```

Flags: `--houdini-version none` skips the plugin, `--prefs-dir PATH` names the
prefs folder, `--harness none|all|KEY` (repeatable), `--quiet-start` stops the
first-launch dialogs. The bootstrap scripts pass every flag through.

Manual client setup: run `houdinimcp-bridge` with no arguments.
`claude mcp add --transport stdio houdini -- houdinimcp-bridge` for Claude Code.

From a clone: `uv run python -m bridge.onboarding.install`.

Layout: `src/houdinimcp/` is the plugin, a TCP server inside Houdini on
`localhost:9877`. `src/bridge/` is the MCP server and the installer. Messages
are JSON with a 4-byte length prefix. `HOUDINIMCP_NO_HEADLESS=1` stops the
headless start. Read [AGENTS.md](AGENTS.md) before you change code.

</details>

## Credits

Built on [blender-mcp](https://github.com/ahujasid/blender-mcp),
[capoomgit/houdini-mcp](https://github.com/capoomgit/houdini-mcp),
[eetumartola/houdini-mcp](https://github.com/eetumartola/houdini-mcp),
[Houdini21MCP](https://github.com/orrzxz/Houdini21MCP) and
[fxhoudinimcp](https://github.com/healkeiser/fxhoudinimcp). MIT licensed.

<sub>Not affiliated with SideFX. Houdini and SideFX are trademarks of SideFX Software Inc.</sub>
