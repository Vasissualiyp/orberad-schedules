# The bridge areas `schedules` 1.0 and `switch` 1.0

What a program behind the command-bridge plugin implements so that the Schedules plugin can show
its scheduled jobs. The process, envelope, errors and freshness rules are those of the
command-bridge contract (version 1); this document only adds the two areas.

A program offers the areas in `describe`:

```json
{"areas": {"schedules": "1.0", "switch": "1.0"},
 "verbs": {"schedules.list": {"ttl": 60}, "schedules.runs": {"ttl": 60},
           "switch.set": {"write": true}}}
```

`switch` is optional: without `switch.set` the page shows the switches and does not let them be
turned.

## Rules for all shapes

- `id` of a switch or a schedule is a string matching `^[A-Za-z0-9][A-Za-z0-9_.:-]{0,79}$`. A row
  without a usable id is left out.
- Times are ISO-8601 with an offset.
- Texts are plain text. Control characters are removed and long texts are cut.
- `status` is `ok`, `error`, `running`, `skipped` or `off`; anything else is shown as `skipped`.

## `schedules.list`

Params `{}`. Answer:

```json
{"ok": true, "as_of": "2030-06-01T12:00:00+00:00",
 "switches": [Switch], "schedules": [Schedule], "notes": ["the run history is being rebuilt"]}
```

`notes`: at most 5 short lines, shown above the list.

**Switch**: something the person can turn on and off.

| Key | Meaning |
|---|---|
| `id` | its name, shown to the person |
| `group` | heading it stands under, at most 40 (default `Other`); groups show in the order sent |
| `summary` | one or two sentences, at most 300 |
| `on` | boolean |
| `guarded` | turning it **on** needs the person to type its name |

**Schedule**: one job with its own times.

| Key | Meaning |
|---|---|
| `id`, `name` | the name is shown, at most 80 |
| `kind` | free, at most 30 (`cron`, `interval`, `event`, `timer`, `chain-step`, ...) |
| `switch` | id of the switch that gates it, or null |
| `expr` | `<5-field cron>`, `every <n> <unit>` (s, min, h, d) or empty. Used for the upcoming runs |
| `tz` | IANA zone of a cron `expr`; empty: the plugin's `timezone` setting |
| `human` | how often, in words, at most 80 |
| `next` | the next run, or null. It anchors `every` expressions |
| `active` | false: no upcoming runs are listed |
| `last` | `{"start", "end"?, "status"}` or null |

## `schedules.runs`

Params `{"since", "until"?, "schedule"?, "limit"}`; `until` is left out for a window that reaches
the present. Answer, newest first:

```json
{"ok": true, "as_of": "...", "runs": [Run], "truncated": false}
```

**Run**: `{"id", "schedule", "start", "end"?, "status", "detail"?, "agents_ref"?}`. `id` is at most
80; `detail` at most 300 (say why it failed, not what it handled). `agents_ref` defaults to
`<schedule>:<id>`.

## `switch.set`

A write. Params `{"id": "<switch>", "on": true|false}`. Answer:

```json
{"ok": true, "switch": Switch, "text": "backup-logs is off"}
```

An unknown id is `not_found`. The plugin has already asked the person, and for a guarded switch
checked the typed name. A call for a switch that is already in that state must succeed.

## Tagging the agents a run starts

So that a run shows the agents it started, start them with the command line and a ref:

```
orberad new -k <kind> -C <dir> --origin my-assistant \
    --ref 'schedules=<schedule id>:<run id>' "the first message"
```

The value is the run's `agents_ref`. Refs allow `[A-Za-z0-9_./:-]` up to 200 characters, so keep
schedule and run ids within those characters. The fleet tool `fleet_spawn` cannot set refs, and
core refuses `--origin` and `--ref` from a command that runs inside an agent.
