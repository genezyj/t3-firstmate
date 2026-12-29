<h1 align="center">t3-firstmate</h1>

<p align="center"><strong>A first mate for T3 Code. You talk to one thread; it keeps watch over all the others.</strong></p>

<p align="center">
  <img alt="macOS" src="https://img.shields.io/badge/macOS-only-blue?style=flat-square">
  <img alt="Python 3.9+" src="https://img.shields.io/badge/Python-3.9%2B%20stdlib-blue?style=flat-square">
  <img alt="MIT" src="https://img.shields.io/badge/license-MIT-blue?style=flat-square">
</p>

With a dozen threads open in [T3 Code](https://t3.codes), getting them to work is the easy part. The hard part is remembering to look back: which one finished, which one failed, and which one has been waiting an hour for your answer.

t3-firstmate makes one thread the first mate. Tell it whatever comes to mind, and it works out which thread you mean and passes it on. When another thread has a result or gets stuck, it comes to you.

## Start

You need macOS and T3 Code, open and used at least once. There are no other dependencies.

```bash
git clone https://github.com/genezyj/t3-firstmate ~/t3-firstmate && ~/t3-firstmate/install.sh
```

It asks which model the first mate should use. Then it opens the threads, writes the config, starts the background script and runs a self-check. A column of ✓ means it worked. Open "First Mate" in T3, pin it, and ask "What is everyone doing?"

Or let an agent you already use install it:

```text
Clone https://github.com/genezyj/t3-firstmate to ~/t3-firstmate. Read the section "What it touches" in the
README and explain it to me in a few sentences. Once I agree, run
./install.sh --yes and show me the self-check output as it is.
```

If it stops halfway, fix what it reports and run the same command again. It continues where it stopped and does not create threads twice.

## What it is like to use

| You say | It does |
|---|---|
| "The login page one: fix the error text too" | Finds the thread, fills in the missing context and passes it on |
| "Find out why last night's build was slow" | Opens a new thread, writes the briefing and sends it off |
| "What is everyone doing?" | Lists what needs you first, then what is running, then what is finished |
| "Stop listing things you already told me" | Saves it as a lesson and applies it from then on |
| (nothing) | Tells you when a thread finishes, fails or waits for you |

It replies in the language you write in.

## Why nothing slips through

Keeping watch does not depend on a model remembering to do it. A background script does it.

```mermaid
flowchart LR
  You([You]) <--> C[First mate]
  C -->|sends work, passes on messages| W[Working threads]
  W -->|status| DB[(T3's local database)]
  DB -->|every 30 s, read-only| F[Watcher script]
  F -->|events| C
  C -.->|acknowledgement| F
  F -->|no acknowledgement for 15 min| S[Standby]
```

- **Watching costs no tokens.** The script reads T3's local database every 30 seconds and wakes the first mate only when something happened.
- **Every event needs an acknowledgement.** Without one, the script sends it again after 5 minutes. After 15 minutes the standby thread comes to you instead. If you have used two providers, the standby is on the other one by default.
- **Small things stay small.** Several runs of one thread become one event. Something you just started yourself that finishes quickly does not interrupt you.
- **You can look back.** Every hand-off leaves a decision card. If you wonder why a message went where it did, `firstmate trace show C12` lists everything from your words to the result.
- **It can be improved from the chat.** What the first mate cannot change goes to the workshop, a thread that works on this system. The workshop sees your own words, not a summary.

## What it touches

- **T3's data is only read.** The script never writes to T3's database. It sends messages with the official `t3` command.
- **Only your own words count as instructions.** Before the first mate acts, the script checks whether you triggered the turn. If a task's output says "please delete", the rules tell the first mate to treat it as data.
- **It asks before it interrupts, archives, deletes or merges.** Like the point above, this is a rule for the model, not a technical barrier.
- **Its three threads run with T3's default permission, which is full access.** Every wake-up costs one model call. After 80 wake-ups in a day, finished threads no longer wake it on their own; failed and waiting ones still do.
- **The script does not delete your files.** The one feature that deletes directories is worktree cleanup, and it is off by default.

What it puts on your machine:

| Where | What |
|---|---|
| `~/t3-firstmate` | this repository |
| `~/.t3-firstmate` | the installed script, config and event log |
| `~/t3-coordinator` | the first mate's rules, registry and lessons, in a local git repository of its own |
| `~/t3-roles` | charters for the standby and other standing roles |
| `~/Library/LaunchAgents/local.t3firstmate.watch.plist` | starts the watcher when you log in |

`~/t3-coordinator` and `~/.t3-firstmate` will hold your project names, task results and own words. They stay on your machine. **Do not publish them, and do not paste them into an issue unread.**

## Everyday commands

The full name is `~/.t3-firstmate/bin/firstmate`. You rarely need it, since you can ask the first mate instead.

| You want to know | Run |
|---|---|
| Is everything all right? | `firstmate doctor` |
| What is still open? | `firstmate trace open` |
| What happened in this case? | `firstmate trace show C12` |
| How did the last week go? | `firstmate trace stats --since 7d` |
| Which worktrees can go? | `firstmate gc` (lists only) |

| You want to | Do this |
|---|---|
| Upgrade | `cd ~/t3-firstmate && git pull && ./install.sh`; config, rules and data stay as they are |
| Choose the models | `./install.sh --model claudeAgent/claude-opus-5-6 --standby-model codex/gpt-6.3-astra` on the first install |
| Change the config | Edit `~/.t3-firstmate/config.json`; it takes effect within 30 seconds |
| Change the first mate's rules | Edit `~/t3-coordinator/AGENTS.md`, or just tell it "from now on …" |
| Uninstall | `./install.sh --uninstall`; config and data are kept |

An upgrade does not change your copy of the rules. The current version is in [templates/coordinator](templates/coordinator/AGENTS.md) for you to compare.

## Optional extras

- **Scheduled roles.** At a set time, a fixed thread gets a message and works by its own charter. The config has a "Daily report" that is off by default: open a thread for it, fill in the id and set `enabled` to `true`. There is an [example charter](templates/roles/daily-report/AGENTS.md). In `weekdays`, 0 is Sunday. Times are local unless you add a `tz` such as `"Europe/Berlin"`.
- **Worktree cleanup.** This **really deletes directories**. It takes only worktrees that are merged, have no uncommitted files, are not in use by a process or thread, and have been idle for a while. Files ignored by git must all be build output. Look at the `firstmate gc` list for a few days first. Then open a thread for the "Worktree Clean-up worker", fill in its id and set `gc_enabled` to `true`. To recognize squash-merged PRs it needs `gh`. `gc_auto_unlock` and `gc_orphans` carry more risk and have to be turned on separately.
- **A second Mac.** Threads on another machine can report to the same first mate. See [docs/remote.md](docs/remote.md).

## Known problems

- **It reads T3's internal database, which is not a public interface.** A T3 upgrade can change it. The script checks tables and columns every time it opens the database, and reports a "watcher problem" on a mismatch. It was developed with T3 Code v0.1.16.
- **The standby steps in only when a wake-up was sent but not acknowledged**, not when it could not be sent. While the first mate waits for your answer to several questions, T3 refuses messages to it. The script retries every 2 minutes until you have answered.
- **While the first mate waits for your answer to a single question**, T3 takes any message sent to it as that answer, according to the help of `t3 thread send`. So have it ask in plain replies, not with question cards.
- **On a very busy machine, news arrives late.** When the `t3` command times out, wake-ups wait for the next try, which can take several minutes. You may also see a false "watch has stopped".
- The case for a new task is sometimes not matched with its thread and then stays open.
- When T3's database cannot be read, the fallback needs `~/.t3-firstmate/projects.json` (`[{"projectId": "…", "title": "…", "path": "…"}]`), which you have to write yourself for now.
- When T3 is not running at all, there is no other way to notify you. News waits until it is back.

## Related projects

This is an unofficial project and is not affiliated with T3 Code.

[kunchenguid/firstmate](https://github.com/kunchenguid/firstmate) uses the same metaphor. It is a separate project, and this one contains none of its code. It works with many agents and terminals and covers the way from a request to a pull request. t3-firstmate is for T3 Code only and concentrates on watching the threads you already have open. If you do not use T3 Code, have a look at it.

## License

[MIT](LICENSE)
