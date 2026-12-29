#!/usr/bin/env python3
"""Install, upgrade or uninstall t3-firstmate. Standard library only.

First run: creates the directories for the first mate and the standby, opens three threads in T3, writes the config, loads the launchd job and runs a self-check.
Later runs: update the script and restart watch only. Your config, rules and data stay as they are.
After a failure: fix the cause and run it again. Threads that already exist are not created twice.
"""

import argparse
import json
import os
import plistlib
import re
import shutil
import sqlite3
import subprocess
import sys
import time

SRC = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SRC)
import firstmate  # noqa: E402

HOME = os.path.expanduser("~")
DEST = firstmate.DATA_DIR
LABEL = firstmate.LAUNCHD_LABEL
PLIST = os.path.join(HOME, "Library", "LaunchAgents", LABEL + ".plist")
T3_HOME = os.environ.get("T3CODE_HOME") or os.path.join(HOME, ".t3")
STATE_DB = os.path.join(T3_HOME, "userdata", "statev2.sqlite")
CONFIG = os.path.join(DEST, "config.json")
PROGRESS = os.path.join(DEST, "setup-progress.json")  # threads created so far, in case the install stops halfway
COORD_DIR = os.path.join(HOME, "t3-coordinator")
ROLES_DIR = os.path.join(HOME, "t3-roles")


def die(msg):
    raise SystemExit("✗ " + msg)


def say(msg):
    print("· " + msg, flush=True)


def tilde(p):
    return "~" + p[len(HOME):] if p.startswith(HOME + "/") else p


def read_json(path, default=None):
    try:
        with open(path) as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def write_json(path, obj, mode=0o600):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode), "w") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


# ---------------------------------------------------------------- T3

def find_t3():
    for p in (shutil.which("t3"), os.path.join(HOME, ".t3/bin/t3")):
        if p and os.access(p, os.X_OK):
            return p
    die("the t3 command was not found. Install T3 Code, open it once, and check that `t3 --version` works in a terminal.")


def t3(args, stdin=None):
    p = subprocess.run([T3] + args, input=stdin, capture_output=True, text=True, timeout=120)
    if p.returncode != 0:
        lines = [l for l in (p.stderr + p.stdout).splitlines() if l.strip() and not l.startswith("    at ")]
        die("t3 %s failed: %s\n  Check that T3 Code is open, then run ./install.sh again; it continues where it stopped." % (" ".join(args[:2]), " ".join(lines)[:500]))
    return p.stdout


def open_t3_db():
    try:
        return firstmate.T3DB(STATE_DB)
    except firstmate.T3DBError as e:
        die("%s\n  T3 Code may never have been opened, or its version does not match this tool." % e)


def ensure_project(path, title):
    def lookup():
        with open_t3_db() as db:
            for r in db.projects():
                if r["workspace_root"] and os.path.realpath(r["workspace_root"]) == os.path.realpath(path):
                    return r["project_id"]
    pid = lookup()
    if not pid:
        t3(["project", "add", "--title", title, path])
        for _ in range(20):
            pid = lookup()
            if pid:
                break
            time.sleep(0.5)
    return pid or die("project %s did not show up in T3." % tilde(path))


def recent_models():
    """Models used recently, newest first: [(provider, model, [option, …])]."""
    out, seen = [], set()
    with open_t3_db() as db:
        rows = db.q("select payload_json from orchestration_v2_projection_runs order by requested_at desc limit 500")
    for (pj,) in rows:
        try:
            m = json.loads(pj).get("modelSelection") or {}
        except Exception:
            continue
        key = (m.get("instanceId"), m.get("model"))
        if not all(key) or key in seen:
            continue
        seen.add(key)
        opts = m.get("options")
        opts = opts if isinstance(opts, list) else []
        out.append((key[0], key[1], ["%s=%s" % (o["id"], str(o["value"]).lower() if isinstance(o["value"], bool) else o["value"])
                                     for o in opts if isinstance(o, dict) and "id" in o and "value" in o]))
    return out


def parse_model(s, recent):
    if s.count("/") < 1:
        die("write the model as <provider>/<model>, for example claudeAgent/claude-opus-5-6")
    provider, model = s.split("/", 1)
    return next((r for r in recent if r[:2] == (provider, model)), (provider, model, []))


def choose_model(what, given, recent, default, ask):
    if given:
        return parse_model(given, recent)
    if not recent:
        die("no model has been used in your T3 yet, so there is nothing to pick from. Name one, for example:\n  ./install.sh --model claudeAgent/claude-opus-5-6")
    if ask and len(recent) > 1:
        print("\nWhich model for the %s? (recently used)" % what)
        for i, r in enumerate(recent[:8], 1):
            print("  %d. %s / %s %s%s" % (i, r[0], r[1], " ".join(r[2]), "   <- default" if r is default else ""))
        s = input("Type a number, or press Return for the default: ").strip()
        if s:
            if not s.isdigit() or not 1 <= int(s) <= len(recent[:8]):
                die("no such number: %s" % s)
            return recent[int(s) - 1]
    return default


def start_thread(progress, key, title, path, model, message):
    if progress.get(key):
        say("thread \"%s\" already exists, keeping it" % title)
        return progress[key]
    args = ["thread", "start", "--json", "--title", title, "--provider", model[0], "--model", model[1]]
    for o in model[2]:
        args += ["--option", o]
    out = t3(args + [path, "-"], stdin=message)
    try:
        tid = json.loads(out)["threadId"]
    except Exception:
        die("could not read the output of t3 thread start: %s" % out[:300])
    progress[key] = tid
    write_json(PROGRESS, progress)
    say("opened thread \"%s\" (%s / %s)" % (title, model[0], model[1]))
    return tid


# ---------------------------------------------------------------- directories

def git(path, *args):
    return subprocess.run(["/usr/bin/git", "-C", path] + list(args), capture_output=True, text=True)


def git_commit_all(path, msg):
    if git(path, "config", "user.email").returncode != 0:  # lessons must be committed even without a git identity
        git(path, "config", "user.name", "t3-firstmate")
        git(path, "config", "user.email", "t3-firstmate@example.invalid")
    git(path, "add", "-A")
    if git(path, "status", "--porcelain").stdout.strip():
        p = git(path, "commit", "-q", "-m", msg)
        if p.returncode != 0:
            die("commit failed in %s: %s" % (tilde(path), p.stderr.strip()[:300]))


def copy_template(name, path):
    if os.path.exists(os.path.join(path, "AGENTS.md")):
        say("%s already exists, keeping it" % tilde(path))
        return
    shutil.copytree(os.path.join(SRC, "templates", name), path, dirs_exist_ok=True)
    if tilde(DEST) != "~/.t3-firstmate":  # installed somewhere else: adjust the command paths in the rules
        for name_ in os.listdir(path):
            if name_.endswith(".md"):
                fill(os.path.join(path, name_), [("~/.t3-firstmate", tilde(DEST))])
    for link in ("CLAUDE.md", "GEMINI.md"):
        if not os.path.lexists(os.path.join(path, link)):
            os.symlink("AGENTS.md", os.path.join(path, link))
    say("created %s" % tilde(path))


def fill(path, pairs):
    with open(path) as f:
        s = old = f.read()
    for a, b in pairs:
        s = s.replace(a, b)
    if s != old:
        with open(path, "w") as f:
            f.write(s)


# ---------------------------------------------------------------- install into DEST, load the launchd job

def check_compatible():
    path = os.path.join(DEST, "firstmate.db")
    if not os.path.exists(path):
        return
    c = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
    try:
        for table, col in (("workshop", "owner_text"), ("workshop_msgs", "owner_text")):
            cols = [r[1] for r in c.execute("pragma table_info(%s)" % table)]
            if cols and col not in cols:
                die("%s holds a firstmate that is not compatible with this one; nothing was changed.\n  To switch, stop the old one first, then move that directory away." % tilde(DEST))
    finally:
        c.close()


def child_env():
    env = {"T3_FIRSTMATE_DIR": DEST, "T3_FIRSTMATE_LABEL": LABEL}
    if os.environ.get("T3CODE_HOME"):
        env["T3CODE_HOME"] = T3_HOME
    return env


def install_files():
    for d in ("bin", "logs", "trace"):
        os.makedirs(os.path.join(DEST, d), exist_ok=True)
    os.chmod(DEST, 0o700)
    tmp = os.path.join(DEST, "firstmate.py.new")
    shutil.copyfile(os.path.join(SRC, "firstmate.py"), tmp)
    os.chmod(tmp, 0o755)
    os.replace(tmp, os.path.join(DEST, "firstmate.py"))
    wrapper = os.path.join(DEST, "bin", "firstmate")
    with open(wrapper, "w") as f:
        f.write("#!/bin/bash\n")
        for k, v in child_env().items():
            f.write("export %s='%s'\n" % (k, v.replace("'", "'\\''")))
        f.write('exec /usr/bin/python3 "$T3_FIRSTMATE_DIR/firstmate.py" "$@"\n')
    os.chmod(wrapper, 0o755)
    say("script installed in %s" % tilde(DEST))


def launchctl(*args):
    return subprocess.run(["/bin/launchctl"] + list(args), capture_output=True, text=True)


def unload():
    target = "gui/%d/%s" % (os.getuid(), LABEL)
    launchctl("bootout", target)
    for _ in range(40):  # bootout is asynchronous, and bootstrap fails until it has finished
        if launchctl("print", target).returncode != 0:
            return
        time.sleep(0.25)


def load_watch():
    os.makedirs(os.path.dirname(PLIST), exist_ok=True)
    env = dict(child_env(), PATH="/usr/bin:/bin:/usr/sbin:/sbin", PYTHONIOENCODING="utf-8")
    with open(PLIST, "wb") as f:
        plistlib.dump({
            "Label": LABEL,
            "ProgramArguments": ["/usr/bin/python3", os.path.join(DEST, "firstmate.py"), "watch"],
            "RunAtLoad": True, "KeepAlive": True, "ThrottleInterval": 30, "ProcessType": "Background",
            "WorkingDirectory": DEST, "EnvironmentVariables": env,
            "StandardOutPath": os.path.join(DEST, "logs", "watch.out.log"),
            "StandardErrorPath": os.path.join(DEST, "logs", "watch.err.log")}, f)
    unload()
    t0 = time.time()
    p = launchctl("bootstrap", "gui/%d" % os.getuid(), PLIST)
    if p.returncode != 0:
        die("launchd could not load the job: %s" % (p.stderr or p.stdout).strip())
    say("watch is running, waiting for its first tick…")
    while time.time() - t0 < 90:
        with firstmate.LocalDB() as db:
            if ((db.kv_get("tick_fast") or {}).get("at") or 0) >= t0:
                return
        time.sleep(1)
    die("no sign of life from watch in 90 seconds. See %s" % tilde(os.path.join(DEST, "logs", "watch.err.log")))


def finish(args):
    install_files()
    if args.no_watch:
        return
    load_watch()
    print()
    if subprocess.run([os.path.join(DEST, "bin", "firstmate"), "doctor"]).returncode != 0:
        die("the self-check found problems, see the ✗ lines above.")


# ---------------------------------------------------------------- the three ways to use it

def example_config(name):
    with open(os.path.join(SRC, name)) as f:
        return json.loads(f.read().replace("~/.t3-firstmate", tilde(DEST)))


def setup_hub(args):
    recent = recent_models()
    ask = sys.stdin.isatty() and not args.yes
    model = choose_model("first mate", args.model, recent, recent[0] if recent else None, ask)
    # The standby gets another provider by default, so that it still works when the first mate's model does not
    other = next((r for r in recent if r[0] != model[0]), model)
    standby_model = choose_model("standby", args.standby_model, recent or [model], other, ask)
    if standby_model[0] == model[0]:
        say("note: the standby and the first mate use the same provider, so an outage there stops both")

    standby_dir = os.path.join(ROLES_DIR, "standby")
    copy_template("coordinator", COORD_DIR)
    copy_template("roles/standby", standby_dir)
    if not os.path.isdir(os.path.join(COORD_DIR, ".git")):
        git(COORD_DIR, "init", "-q")
    git_commit_all(COORD_DIR, "Initial rules")

    ensure_project(COORD_DIR, "First Mate")
    standby_pid = ensure_project(standby_dir, "Standby")
    progress = read_json(PROGRESS, {})
    coord = start_thread(progress, "coordinator", "First Mate", COORD_DIR, model,
                         "You are the first mate. Read AGENTS.md first and follow it from now on. For now, reply only \"Ready\" and run no commands.")
    shop = start_thread(progress, "workshop", "Workshop", COORD_DIR, model,
                        "You are the workshop. Read \"How the workshop works\" in section 0 of AGENTS.md first and follow it from now on. The t3-firstmate source is in %s. "
                        "For now, reply only \"Ready\" and run no commands." % tilde(SRC))
    standby = start_thread(progress, "standby", "Standby", standby_dir, standby_model,
                           "Read AGENTS.md first and follow it from now on. For now, reply only \"Ready\".")

    ids = [("<first mate threadId>", coord), ("<workshop threadId>", shop), ("<standby threadId>", standby),
           ("<source path>", tilde(SRC))]
    fill(os.path.join(COORD_DIR, "AGENTS.md"), ids)
    fill(os.path.join(COORD_DIR, "registry.md"), ids)
    git_commit_all(COORD_DIR, "Fill in thread ids")

    cfg = example_config("config.hub.example.json")
    cfg.update({"t3_bin": T3, "t3_state_db": STATE_DB, "gh_bin": shutil.which("gh"), "rules_dir": COORD_DIR,
                "coordinator_thread": coord, "standby_thread": standby, "workshop_threads": [shop],
                "exclude_projects": [standby_pid]})
    write_json(CONFIG, cfg)
    os.remove(PROGRESS)
    finish(args)
    link = ""
    try:
        for t in json.loads(t3(["thread", "list", "--json", "--project", COORD_DIR])):
            if t.get("threadId") == coord:
                link = t.get("link") or ""
    except (ValueError, SystemExit):
        pass
    print("\nDone. Open \"First Mate\" in T3 and say something, for example \"What is everyone doing?\"\n  %s" % link)
    print("The config is in %s; changes take effect within 30 seconds." % tilde(CONFIG))


def setup_remote(args):
    if not args.hub_thread:
        die("the id of the first mate's thread on the hub is also needed: ./install.sh --remote --hub-thread <id>\n  Run `~/.t3-firstmate/bin/firstmate doctor` on the hub to see it.")
    hub_env = args.hub_env
    if not hub_env:
        envs = json.loads(t3(["environment", "list", "--json"]))
        if len(envs) != 1:
            die("this machine is linked to %d others, so the hub cannot be guessed.\n  Link the hub with `t3 environment link`, or add --hub-env <environmentId>." % len(envs))
        hub_env = envs[0]["environmentId"]
    try:
        with open(os.path.join(T3_HOME, "userdata", "environment-id")) as f:
            self_env = f.read().strip()
    except OSError:
        self_env = None
    recent = recent_models()
    model = choose_model("relay (it does one thing only, a cheap model is enough)", args.model, recent, recent[0] if recent else None,
                         sys.stdin.isatty() and not args.yes)
    relay_dir = os.path.join(ROLES_DIR, "remote-relay")
    copy_template("roles/remote-relay", relay_dir)
    pid = ensure_project(relay_dir, "Remote Relay")
    relay = start_thread(read_json(PROGRESS, {}), "relay", "Remote Relay", relay_dir, model,
                         "Read AGENTS.md first and follow it from now on. For now, reply only \"Ready\".")
    cfg = example_config("config.remote.example.json")
    cfg.update({"t3_bin": T3, "t3_state_db": STATE_DB, "gh_bin": shutil.which("gh"), "exclude_projects": [pid]})
    cfg["relay"].update({"thread": relay, "target_environment": hub_env, "target_thread": args.hub_thread,
                         "self_environment": self_env})
    write_json(CONFIG, cfg)
    os.remove(PROGRESS)
    finish(args)
    print("\nThis machine is ready. One last step, in the t3-firstmate directory on the hub:\n  ./install.sh --relay-thread '%s' --remote-env '%s'" % (relay, self_env or "<environmentId of this machine>"))


def link_remote(args):
    cfg = read_json(CONFIG) or die("the hub is not installed yet; run ./install.sh first")
    if not cfg.get("coordinator_thread"):
        die("this machine is not the hub; run this where the first mate is.")
    cfg["remote_relay_thread"] = args.relay_thread
    write_json(CONFIG, cfg)
    if args.remote_env:
        for f in ("AGENTS.md", "registry.md"):
            fill(os.path.join(cfg["rules_dir"], f), [("<remote environmentId>", args.remote_env)])
        git_commit_all(cfg["rules_dir"], "Connect the remote machine")
    say("the remote machine is connected; takes effect within 30 seconds")


def uninstall():
    unload()
    for p in (PLIST, os.path.join(DEST, "firstmate.py"), os.path.join(DEST, "bin", "firstmate")):
        if os.path.exists(p):
            os.remove(p)
    say("watch stopped, script deleted. These were left alone; delete them yourself if you want:")
    print("  %s (config and data)\n  %s, %s (rules and lessons)\n  the First Mate, Workshop and Standby threads in T3" % (tilde(DEST), tilde(COORD_DIR), tilde(ROLES_DIR)))


def main():
    ap = argparse.ArgumentParser(prog="./install.sh", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", metavar="P/M", help="model for the first mate (or the relay), as <provider>/<model>")
    ap.add_argument("--standby-model", metavar="P/M", help="model for the standby, preferably from another provider")
    ap.add_argument("--yes", "-y", action="store_true", help="ask nothing, use the defaults")
    ap.add_argument("--no-watch", action="store_true", help="do not load the launchd job")
    ap.add_argument("--uninstall", action="store_true", help="stop watch and delete the script; keeps config and data")
    ap.add_argument("--remote", action="store_true", help="set this machine up as a remote that sends its events to the hub")
    ap.add_argument("--hub-thread", metavar="ID", help="with --remote: id of the first mate's thread on the hub")
    ap.add_argument("--hub-env", metavar="ID", help="with --remote: environmentId of the hub; not needed when only one machine is linked")
    ap.add_argument("--relay-thread", metavar="ID", help="on the hub: connect the relay of a remote machine")
    ap.add_argument("--remote-env", metavar="ID", help="with --relay-thread: environmentId of the remote machine")
    args = ap.parse_args()
    check_compatible()
    if args.uninstall:
        return uninstall()
    if args.relay_thread:
        return link_remote(args)
    global T3
    T3 = find_t3()
    open_t3_db().close()
    if os.path.exists(CONFIG):
        say("already installed: updating the script only; config, rules and data stay as they are")
        return finish(args)
    (setup_remote if args.remote else setup_hub)(args)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        die("interrupted. Run ./install.sh again to continue.")
