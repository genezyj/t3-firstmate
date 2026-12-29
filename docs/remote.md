# Adding a second machine

The remote machine runs the same `firstmate.py`, but has no first mate. It bundles events into one "[remote events]" message and gives it to a local thread, the Remote Relay. The relay passes it unchanged to the first mate on the hub, using T3's tools for talking to other machines. The event numbers start with B.

## Install

1. On the remote machine, link the hub with `t3 environment link`.
2. On the hub, run `~/.t3-firstmate/bin/firstmate doctor` and note the id after `coordinator_thread`.
3. On the remote machine:

   ```bash
   git clone https://github.com/genezyj/t3-firstmate ~/t3-firstmate && ~/t3-firstmate/install.sh --remote --hub-thread <first mate thread id>
   ```

   The relay does one thing only, so the cheapest model is enough.
4. The installer ends by printing a command. Run it in `~/t3-firstmate` on the hub, and the two are connected.

If the first mate should also look into the remote machine and send work there, link the remote machine from the hub as well.

## Design

- **Delivery is checked, not taken on trust.** The script reads the tool calls of the relay's run. Only a `t3_thread_send` with the same `clientRequestId` and a `messageId` in its output counts as delivered. If the text that was sent differs from the original, it logs `relay_altered`.
- **Retries** wait 120, 300, 900 and then 1800 seconds. After one failure the script sends a short version without results, in case a result that reads like an instruction keeps making the relay refuse.
- **When the hub cannot be reached**, the relay is not woken, so no model call is spent.
- **Aside-level events** travel with the next wake-up, after 4 hours at the latest.

## Cleaning worktrees when repositories are in Documents

Python started by launchd has no permission to read the Documents folder. If you do not want to grant it, set `scan_via_worker: true` on the gc role. Every `gc_every_s` the script then sends the cleanup worker a message, and the worker runs `firstmate gc --worker` inside T3. When nothing was deleted it replies only "Result: nothing to clean", which `quiet_if` treats as quiet, so you are not disturbed.
