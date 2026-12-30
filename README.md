# orberad-schedules

<img src="docs/orberad.svg" align="right" width="72" alt="The logo of Orberad">

A plugin of [Orberad](https://github.com/Vasissualiyp/orberad): see your assistant's scheduled jobs, when each
runs next, how its recent runs went and which agents a run started, and turn a switch on or off.

![The Schedules page: jobs by group, each with a switch, its schedule and the result of the last run](docs/screenshots/page.png)

## What it does

- The **Schedules** page (`g S`) lists your switches by group, each with its schedule: how often,
  next run, last run and its result. Jobs that no switch gates stand under "Other", read only.
  A job that runs by the clock in another time zone than your browser's names that zone.
- A press on a row shows the runs of the last 7 days and the next 10 run times, in your browser's
  time zone.
- A switch is turned only after you confirm. Turning on a **guarded** one (it spends shared
  resources or runs unattended) also needs its name typed, checked on the server.
- Agents a run started appear on its row by name; a press opens one.
- Every open device updates when a switch is turned, from the page or from the command line.
- With the assistant-chat plugin, failed runs and runs that started agents show in its feed.
- Command line: `orberad schedules` (`ls`, `runs [--since 1d] [--name N]`, `on NAME --yes
  [--typed NAME]`, `off NAME --yes`, each with `--json`).

Keys on the page: `j` / `k` move, `Enter` shows the runs, `Space` asks to turn the switch, `r` loads
again.

## What you need

- Orberad 1.13 or newer (below 2).
- The plugin [command-bridge](https://github.com/Vasissualiyp/orberad-command-bridge), set up with a program of yours that
  offers the areas `schedules` and, for switching, `switch`. What it has to answer is in
  [docs/contract.md](docs/contract.md). Without it the page says that your assistant does not report schedules.
- Optional: the plugin [assistant-chat](https://github.com/Vasissualiyp/orberad-assistant-chat), for the feed.

## Install

1. Install [Orberad](https://github.com/Vasissualiyp/orberad).
2. Add the bridge, then this plugin:

   ```sh
   orberad plugin add https://github.com/Vasissualiyp/orberad-command-bridge
   orberad plugin add https://github.com/Vasissualiyp/orberad-schedules
   ```

3. Name your program in `~/.config/orberad/config.toml`
   ([how the bridge runs it](https://github.com/Vasissualiyp/orberad-command-bridge#configuration)):

   ```toml
   [plugins.command-bridge]
   command = ["my-assistant"]
   ```

4. Run `orberad web restart`.
5. Open **Schedules** (keys `g S`), or run `orberad schedules ls` in a terminal.

Creating, editing or running a schedule is not part of this plugin.

**From a checkout** instead of `orberad plugin add`, name the directories in `config.toml`, then restart:

```toml
[plugins]
paths = ["/home/alice/src/orberad-command-bridge", "/home/alice/src/orberad-schedules"]
```

**Update, switch off, remove:**

```sh
orberad plugin update schedules
orberad plugin disable schedules       # and: orberad plugin enable schedules
orberad plugin remove schedules        # keeps its settings and state; --purge deletes them
orberad web restart                # after any of these
```

A directory named in `paths` cannot be removed with `remove`: take it out of the file. See
[Plugins](https://github.com/Vasissualiyp/orberad/blob/main/docs/plugins.md).

## Use it

Press a row to see its runs of the last 7 days and the next run times.

<p>
  <img src="docs/screenshots/runs.png" width="50%" alt="The runs of one job, one of them failed, and the next ten run times">
  <img src="docs/screenshots/phone.png" width="24%" alt="The page on a phone">
</p>

A guarded switch is turned on only after you type its name.

![The confirmation of a guarded switch, with its name typed](docs/screenshots/confirm.png)

The pictures show made-up data from the test stand-in.

## Settings

On the Settings page or under `[plugins.schedules]` in `config.toml`; a change counts from the next start.

| Setting | Default | Meaning |
|---|---|---|
| `timezone` | `UTC` | IANA time zone of a cron expression whose schedule names none |
| `feed` | `true` | Failed runs and runs that started agents in the assistant's feed |

## Privacy and security

- Switch names and job summaries describe your life: every route needs an owner device; a viewer
  device sees nothing.
- Agents get nothing from this plugin: it has no fleet tool, and `orberad schedules` is refused
  inside an agent. An agent that runs as your own user could still run your assistant's program;
  these rules protect against steered tools and mistakes, they are not a sandbox.
- A switch is changed by a person only, after a confirmation, at most 6 times a minute per device.
  The web's changes are written to core's audit log (the switch name and on or off, never a typed
  text). Core keeps no audit log for commands, so a change from `orberad schedules` is recorded only
  as the journal event `schedules.changed` with `"surface": "cli"` (the web's has `"web"`). The
  bridge records every call.
- Texts from the assistant are shown as text, never as markup. Run details do not go into logs or
  events; the live event carries the switch name and on or off.
- The command-bridge plugin caches your assistant's answers on this machine (its README says
  where).

## Limits / not verified yet

- The tests use a stand-in for the assistant's program. No real scheduler is part of them.
- The plugin does not create, edit or run a schedule.

## For other plugins

- Service `schedules.board` 1.0: `status()`, `board(fresh=False)`, `runs(since=, until=,
  schedule=, limit=)`, `set(switch, on, typed=)`. Errors are `SchedError` with a `kind`. `set`
  must only be called for an act of a person.
- Event `schedules.changed` `{switch, on, surface}` in the journal (`surface` is `web` or `cli`),
  sent to owner browsers as `x.schedules.changed` `{switch, on}`.
- Contributes the source `schedules` to `assistant-chat.feed_sources`.
- Agents tagged with `Card.refs["schedules"] = "<schedule id>:<run id>"` are shown on that schedule.
- `orberad_schedules.testing` has made-up data, fake areas for the bridge's fake program
  (`fake_command_env`) and an in-process stand-in (`orberad_schedules.testing.standin:STANDIN`).

## Development

```
python -m venv .venv && . .venv/bin/activate
pip install -e '../orberad[dev]' 'playwright==1.64.0' && playwright install chromium
git clone https://github.com/Vasissualiyp/orberad-command-bridge ../orberad-command-bridge
git clone https://github.com/Vasissualiyp/orberad-assistant-chat ../orberad-assistant-chat
python -m pytest            # everything, browser tests included
scripts/check fast          # ruff, eslint, prettier, unit and node tests
scripts/check e2e
orberad plugin check .
```

Without the command-bridge checkout beside this one (or `ORBERAD_BRIDGE`), the tests that need the
real bridge are skipped and say so; the same for the assistant-chat checkout (or
`ORBERAD_ASSISTANT_CHAT`) and the test of the feed in that plugin. `scripts/check fast` needs `node` and `npm`.

## Licence

AGPL-3.0-or-later. See [LICENSE](LICENSE).
