# Registry

The first mate's notebook, for static facts only. The rules are in `AGENTS.md`. Thread status, events and cases live in `firstmate` (`firstmate brief`), not here.

## Sidebar groups and default models

A model that the user names in a message comes first.

| Group / kind of task | Group id (`t3_thread_group`) | For | providerInstanceId | model | options |
|---|---|---|---|---|---|
| **Standing** | `<groupId>` | scheduled tasks and permanent conversations | `<provider>` | `<cheap model>` | |
| **Bugs** | `<groupId>` | fixes, and looking into a concrete problem or odd data | `<provider>` | `<strong model>` | |
| **Research** | `<groupId>` | analysis that does not lead straight to a code change | `<provider>` | `<cheap model>` | |
| **Features** | `<groupId>` | building something new | `<provider>` | `<strong model>` | |
| **Review** | `<groupId>` | review of a PR or some code, a new thread each time | `<provider>` | `<strong model>` | |

The setting for thinking effort has a different name per provider: `effort` for Claude, `thought_level` for Gemini, `reasoningEffort` for Codex.

## This system

| What | Where |
|---|---|
| First mate thread | `<first mate threadId>` |
| Standby thread | `<standby threadId>` |
| Workshop thread | `<workshop threadId>` |
| t3-firstmate source | `<source path>`, installed in `~/.t3-firstmate/` |

## Machines

| Name | environmentId | Notes |
|---|---|---|
| hub | `<environmentId>` (leave it out in calls) | |
| remote | `<remote environmentId>` | delete this row if there is none |

## Projects

| Project | projectId | Path | Repository |
|---|---|---|---|
| | | | |

## Tasks

| Name | Title | Machine | threadId | Project | Notes |
|---|---|---|---|---|---|
| | | | | | |
