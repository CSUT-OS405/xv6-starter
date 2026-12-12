#!/usr/bin/env python3
"""Phase 1 tests. Run them from the top folder of the repo, outside xv6:

    python3 tests/run.py                all parts (under a minute)
    python3 tests/run.py getprocs       one part
    python3 tests/run.py ps timeit      a few parts
    python3 tests/run.py usertests      usertests -q on 3 CPUs (a few minutes)

The script builds xv6 with xv6's own Makefile and a fresh disk image, boots it
in QEMU, types commands into the xv6 shell and checks what comes back, while
you watch. Everything xv6 printed is saved in tests/last-run.log. It needs only
Python 3 (standard library) and the tools you already use for "make qemu".
Do not change this file: the grader uses its own copy, with the same checks
for pingpong, ps and timeit.
"""
import os
import re
import select
import signal
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG = os.path.join(ROOT, "tests", "last-run.log")

# name: (CPUS, commands, programs it needs, what it tests)
PARTS = {
    "pingpong":  (1, ["pingpong", "pingpong 20", "pingpong 0"], ["pingpong"], "the output of pingpong"),
    "getppid":   (1, ["p1test getppid"], ["p1test"], "p1test getppid"),
    "getprocs":  (1, ["p1test getprocs"], ["p1test"], "p1test getprocs"),
    "ps":        (1, ["ps"], ["ps"], "the output of ps"),
    "waitx":     (1, ["p1test waitx"], ["p1test"], "p1test waitx (this also tests the time accounting)"),
    "timeit":    (1, ["timeit pingpong 3", "timeit nosuchcmd", "timeit"], ["timeit"], "the output of timeit"),
    "smp":       (3, ["p1test"], ["p1test"], "all of p1test on 3 CPUs (catches races)"),
    "usertests": (3, ["usertests -q"], ["usertests"], "xv6's own tests on 3 CPUs, a few minutes"),
}
DEFAULT = ["pingpong", "getppid", "getprocs", "ps", "waitx", "timeit", "smp"]
TIMEOUT = {"usertests -q": 1200, "p1test": 300}       # seconds; everything else: 120

HINTS = [
    (r"unknown sys call", "the kernel does not know this system call: add it to "
                          "kernel/syscall.h and to the table in kernel/syscall.c"),
    (r"usertrap\(\): unexpected scause", "a user program crashed. sepc is the address of the instruction "
                                         "that crashed: look for it in user/<program>.asm"),
    (r"\bpanic: ", "the kernel panicked. The text after 'panic:' says where; "
                   "kernel/kernel.asm helps with addresses"),
    (r"^exec (\S+) failed", "xv6 does not have this program: is it in UPROGS in the Makefile?"),
]
BUILD_HINTS = [
    (r"Couldn't find a riscv64 version of GCC", "the RISC-V compiler is not installed: run the apt-get command from the handout"),
    (r"declared inside parameter list", "add this line near the top of user/user.h:  struct pinfo; struct ptimes;"),
    (r"undefined reference to `(\w+)'", "user/usys.pl has no entry for this system call (or the name is misspelled)"),
    (r"No rule to make target '(user/_\w+)'", "the Makefile lists a program whose .c file does not exist"),
    (r"conflicting types for '(\w+)'", "user/user.h declares this function differently from the handout"),
]

# ----------------------------------------------------------------------------
# Checks on the output of pingpong, ps and timeit. The grader imports these
# functions, so a check that passes here passes there too.
# c maps a command (e.g. "pingpong 20") to everything it printed.
# Each function returns a list of (check, passed).
# ----------------------------------------------------------------------------


def check_pingpong(c):
    res = []
    o = c.get("pingpong", "")
    ping = re.findall(r"^(\d+): received ping\s*$", o, re.M)
    pong = re.findall(r"^(\d+): received pong\s*$", o, re.M)
    res.append(("pingpong: one 'received ping' and one 'received pong' line", len(ping) == 1 and len(pong) == 1))
    res.append(("pingpong: ping and pong printed by different pids", bool(ping and pong and ping[0] != pong[0])))
    res.append(("pingpong: '1 round trips in <t> ticks'", bool(re.search(r"^1 round trips in \d+ ticks\s*$", o, re.M))))
    o = c.get("pingpong 20", "")
    res.append(("pingpong 20: '20 round trips in <t> ticks'",
                bool(re.search(r"^20 round trips in \d+ ticks\s*$", o, re.M))))
    res.append(("pingpong 20: ping/pong printed only in the first round",
                len(re.findall(r"received ping", o)) == 1 and len(re.findall(r"received pong", o)) == 1))
    res.append(("pingpong 0: prints 'usage: pingpong [rounds]'", "usage: pingpong [rounds]" in c.get("pingpong 0", "")))
    return res


def check_ps(c):
    o = c.get("ps", "")
    lines = [line for line in o.splitlines() if line.strip()]
    rows = [line.split() for line in lines if re.fullmatch(r"-?\d+", line.split()[0])]
    long_rows = [r for r in rows if len(r) >= 3]
    return [
        ("ps: a header line comes first",                  # e.g. "PID PPID STATE ..."
         bool(lines) and not re.fullmatch(r"-?\d+", lines[0].split()[0]) and "pid" in lines[0].lower()),
        ("ps: at least 3 process lines with 11 columns", len(rows) >= 3 and all(len(r) == 11 for r in rows)),
        ("ps: init line (pid 1, ppid 0, sleep, name last)",
         any(r[0] == "1" and r[1] == "0" and r[2] == "sleep" and r[-1] == "init" for r in long_rows)),
        ("ps: its own line has state 'run' and name 'ps'", any(r[2] == "run" and r[-1] == "ps" for r in long_rows)),
        ("ps: sh line has ppid 1", any(r[1] == "1" and r[-1] == "sh" for r in long_rows)),
    ]


TIMEIT_LINE = (r"^timeit: {cmd} pid=(\d+) status=(-?\d+) turnaround=(-?\d+) run=(-?\d+) "
               r"wait=(-?\d+) sleep=(-?\d+) response=(-?\d+)\s*$")


def check_timeit(c):
    res = []
    o = c.get("timeit pingpong 3", "")
    m = re.search(TIMEIT_LINE.format(cmd="pingpong"), o, re.M)
    res.append(("timeit pingpong 3: the command ran ('3 round trips')", "3 round trips in" in o))
    res.append(("timeit pingpong 3: exact final line format, status=0", bool(m and m.group(2) == "0")))
    res.append(("timeit pingpong 3: turnaround >= 0, response >= 0, run+wait+sleep <= turnaround+2",
                bool(m and int(m.group(3)) >= 0 and int(m.group(7)) >= 0 and
                     int(m.group(4)) + int(m.group(5)) + int(m.group(6)) <= int(m.group(3)) + 2)))
    o = c.get("timeit nosuchcmd", "")
    m = re.search(TIMEIT_LINE.format(cmd="nosuchcmd"), o, re.M)
    res.append(("timeit nosuchcmd: 'timeit: exec nosuchcmd failed'", "timeit: exec nosuchcmd failed" in o))
    res.append(("timeit nosuchcmd: final line with status=1", bool(m and m.group(2) == "1")))
    res.append(("timeit (no args): prints 'usage: timeit cmd [args...]'", "usage: timeit cmd [args...]" in c.get("timeit", "")))
    return res


TOOL_CHECKS = {"pingpong": check_pingpong, "ps": check_ps, "timeit": check_timeit}


def p1test_checks(path):
    """{section: [check message, ...]} read from user/p1test.c."""
    out, section = {}, None
    for line in open(path, encoding="utf-8"):
        h = re.search(r'printf\("(getppid|getprocs|waitx):\\n"\)', line)
        if h:
            section = h.group(1)
            out[section] = []
        m = re.search(r'CHECK\(.*,\s*"((?:[^"\\]|\\.)*)"\)\s*;', line)
        if m and section:
            out[section].append(m.group(1))
    return out

# ----------------------------------------------------------------------------
# Terminal output
# ----------------------------------------------------------------------------


COLOR = sys.stdout.isatty() and os.environ.get("TERM") != "dumb" and "NO_COLOR" not in os.environ


def paint(code, s):
    return "\033[%sm%s\033[0m" % (code, s) if COLOR else s


def ok(msg):
    print("  " + paint("32", "ok  ") + " " + msg, flush=True)


def fail(msg):
    print("  " + paint("31;1", "FAIL") + " " + msg, flush=True)


def skip(msg):
    print("  " + paint("33", "SKIP") + " " + msg, flush=True)


def note(msg):
    print("  " + paint("2", "| " + msg), flush=True)


def hint(msg):
    print("  " + paint("36", "hint: " + msg), flush=True)


def header(title):
    print("\n" + paint("1", "== " + title), flush=True)

# ----------------------------------------------------------------------------
# Talking to xv6
# ----------------------------------------------------------------------------


def make_env():
    env = dict(os.environ)
    for k in ("MAKEFLAGS", "MAKELEVEL", "MFLAGS", "MAKEOVERRIDES"):
        env.pop(k, None)               # in case this script is started from make
    return env


class Xv6:
    """One QEMU running xv6. run() types a command and streams the output."""

    def __init__(self, cpus, log):
        self.cpus, self.log, self.proc = cpus, log, None
        self.boot_failed = False

    def alive(self):
        return self.proc is not None and self.proc.poll() is None

    def boot(self):
        self.log.write("\n######## boot, CPUS=%d\n" % self.cpus)
        self.proc = subprocess.Popen(
            ["make", "-s", "--no-print-directory", "qemu", "CPUS=%d" % self.cpus],
            cwd=ROOT, env=make_env(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, start_new_session=True)
        text, status = self._wait(60, None, None)
        if status != "prompt":
            fail("xv6 did not boot (CPUS=%d). Its last output:" % self.cpus)
            for line in text.splitlines()[-15:]:
                note(line)
            if re.search(r"qemu-system-riscv64: (not found|No such file)|qemu-system-riscv64: command not found", text):
                hint("QEMU is not installed: run the apt-get command from the handout")
            if re.search(r'Failed to get "write" lock|Is another process using the image', text):
                hint("another xv6 is running from this folder. Quit it (Ctrl-a x) and try again")
            if status == "timeout":
                self._ctrl_p()
                hint("xv6 stops while booting. Code you changed that runs at boot (allocproc, userinit, "
                     "the timer interrupt) loops forever or waits for a lock it never gets")
            self.stop()
            self.boot_failed = True       # do not wait for it again in every part
            return False
        return True

    def _ctrl_p(self):
        """Ask xv6 for its process list (Ctrl-p) and show it."""
        self.proc.stdin.write(b"\x10")
        self.proc.stdin.flush()
        dump, end = "", time.time() + 1.5
        while time.time() < end:
            more = self._read(0.3)
            if more is None:
                break
            dump += more
        if dump.strip():
            print(paint("2", "  what xv6 was doing at that moment (Ctrl-p):"))
            for line in dump.strip().splitlines():
                note(line)

    def _read(self, timeout):
        """Some output, '' if none in time, None if QEMU exited."""
        fd = self.proc.stdout.fileno()
        r, _, _ = select.select([fd], [], [], timeout)
        if not r:
            return "" if self.proc.poll() is None else None
        data = os.read(fd, 65536)
        if not data:
            return None
        text = data.decode("utf-8", "replace").replace("\r", "")
        self.log.write(text)
        return text

    def _wait(self, timeout, cmd, on_line):
        """Read until the shell prompt. Returns (all text, status), status is
        'prompt', 'panic', 'timeout' or 'exited'."""
        end = time.time() + timeout
        text, pending, echo = "", "", cmd
        while True:
            left = end - time.time()
            if left <= 0:
                return text, "timeout"
            chunk = self._read(min(left, 0.5))
            if chunk is None:
                return text, "exited"
            text += chunk
            pending += chunk
            while "\n" in pending:
                line, pending = pending.split("\n", 1)
                if echo is not None and line.strip() == echo:      # xv6 echoes what we type
                    echo = None
                    continue
                echo = None
                if on_line:
                    on_line(line)
                if re.search(r"\bpanic: ", line):
                    end2 = time.time() + 0.5
                    while time.time() < end2:              # the rest of the panic message
                        more = self._read(0.2)
                        if more is None:
                            break
                        text += more
                        for extra in more.splitlines():
                            if on_line and extra.strip():
                                on_line(extra)
                    return text, "panic"
            if pending.endswith("$ "):
                rest = pending[:-2]
                if on_line and rest.strip() and rest.strip() != echo:
                    on_line(rest)
                return text, "prompt"

    def run(self, cmd, timeout, on_line):
        """Type cmd into the xv6 shell. Calls on_line(line) for each line as it
        arrives. Returns (output, status) like _wait. On a hang or a panic,
        xv6 is stopped and the next run() boots it again."""
        if self.boot_failed:
            skip("'%s' not run: xv6 did not boot" % cmd)
            return "", "noboot"
        if not self.alive() and not self.boot():
            return "", "noboot"
        self.log.write("\n######## $ %s\n" % cmd)
        self.proc.stdin.write((cmd + "\n").encode())
        self.proc.stdin.flush()
        text, status = self._wait(timeout, cmd, on_line)
        lines = text.replace("\r", "").split("\n")
        if lines and lines[0].strip() == cmd:
            lines = lines[1:]
        out = "\n".join(lines)
        if out.endswith("$ "):
            out = out[:-2]
        if status == "timeout":
            fail("'%s' did not finish in %d seconds" % (cmd, timeout))
            self._ctrl_p()
            self.stop()
        elif status == "panic":
            note("(xv6 is restarted for the next part)")
            self.stop()
        elif status == "exited":
            fail("QEMU exited while running '%s'" % cmd)
            self.stop()
        return out, status

    def stop(self):
        if self.proc is None:
            return
        try:
            if self.proc.poll() is None:
                self.proc.stdin.write(b"\x01x")            # Ctrl-a x quits QEMU
                self.proc.stdin.flush()
                self.proc.wait(timeout=3)
        except Exception:
            pass
        try:
            os.killpg(self.proc.pid, signal.SIGKILL)       # QEMU is a child of make
        except Exception:
            pass
        self.proc = None

# ----------------------------------------------------------------------------
# The parts
# ----------------------------------------------------------------------------


def in_uprogs(prog):
    try:
        mk = open(os.path.join(ROOT, "Makefile"), encoding="utf-8").read()
    except FileNotFoundError:
        return False
    return re.search(r"^\s*\$U/_%s\\\s*$" % re.escape(prog), mk, re.M) is not None


def missing_programs(progs):
    """(todo, problems): programs not written yet, programs not in UPROGS."""
    todo, problems = [], []
    for prog in progs:
        if prog == "usertests":
            continue
        if not os.path.exists(os.path.join(ROOT, "user", prog + ".c")):
            todo.append("user/%s.c does not exist yet" % prog)
        elif not in_uprogs(prog):
            problems.append("user/%s.c exists, but $U/_%s\\ is not in UPROGS in the Makefile "
                            "(the grader adds it, but takes 0.5 points off)" % (prog, prog))
    return todo, problems


class Hints:
    def __init__(self):
        self.shown = set()

    def line(self, line):
        for pat, msg in HINTS:
            if re.search(pat, line) and msg not in self.shown:
                self.shown.add(msg)
                hint(msg)


def run_tool_part(name, xv6, cmds):
    outputs, hints = {}, Hints()
    for cmd in cmds:
        print(paint("2", "  $ " + cmd), flush=True)

        def show(line):
            note(line)
            hints.line(line)
        out, status = xv6.run(cmd, TIMEOUT.get(cmd, 120), show)
        outputs[cmd] = out
    results = TOOL_CHECKS[name](outputs)
    for msg, passed in results:
        (ok if passed else fail)(msg)
    return sum(p for _, p in results), len(results), False


def run_p1test_part(name, xv6, expected):
    seen, hints, skipped = {}, Hints(), []

    def show(line):
        m = re.match(r"\s+(ok|FAIL|SKIP)\s+(.*?)\s*$", line)
        if m:
            kind, msg = m.group(1), m.group(2)
            if kind == "SKIP":
                skipped.append(msg)
                skip(msg)
                return
            msg_only = re.sub(r" \(line \d+\)$", "", msg)
            seen.setdefault(msg_only, kind == "ok")
            (ok if kind == "ok" else fail)(msg)
        elif re.match(r"^(getppid|getprocs|waitx):$", line.strip()) or line.startswith("p1test: "):
            pass
        elif line.strip():
            note(line)
        hints.line(line)
    out, status = xv6.run("p1test " + name, TIMEOUT.get("p1test"), show)
    never = [m for m in expected if m not in seen]
    if never and not skipped:
        why = {"panic": "the kernel panicked", "timeout": "p1test hung", "noboot": "xv6 did not boot",
               "exited": "QEMU exited"}.get(status, "p1test crashed")
        fail("%d check(s) never ran, because %s:" % (len(never), why))
        for m in never:
            note(m)
    got = sum(1 for m in expected if seen.get(m))
    return got, len(expected), bool(skipped) and not seen


def run_smp_part(xv6):
    hints = Hints()

    def show(line):
        if re.match(r"\s+ok\s", line) or re.match(r"^(getppid|getprocs|waitx):$", line.strip()):
            return
        if re.match(r"\s+FAIL\s", line):
            fail(line.strip()[5:])
        elif re.match(r"\s+SKIP\s", line):
            skip(line.strip()[5:])
        else:
            note(line.strip())
        hints.line(line)
    out, status = xv6.run("p1test", TIMEOUT["p1test"], show)
    passed = status == "prompt" and "p1test: ALL TESTS PASSED" in out
    todo = "some were skipped" in out and not re.search(r"^\s+FAIL\s", out, re.M)
    if todo:
        skip("p1test on 3 CPUs runs fully once every system call is added")
    else:
        (ok if passed else fail)("p1test passes on 3 CPUs, with no panic")
    return int(passed), 1, todo


def run_usertests(xv6):
    # usertests crashes some of its own children on purpose, so the
    # usertrap() lines are normal here; show only the test names and results.
    def show(line):
        if re.match(r"^(test \S+|usertests|ALL TESTS|SOME TESTS)", line) or re.search(r"FAIL|panic", line):
            note(line)
    out, status = xv6.run("usertests -q", TIMEOUT["usertests -q"], show)
    passed = status == "prompt" and "ALL TESTS PASSED" in out
    (ok if passed else fail)("usertests -q: ALL TESTS PASSED")
    return int(passed), 1, False


def build(log):
    """Build the kernel and a fresh disk. Returns True if it worked."""
    header("build")
    try:
        os.remove(os.path.join(ROOT, "fs.img"))           # start every run from a fresh disk
    except FileNotFoundError:
        pass
    t0 = time.time()
    try:
        p = subprocess.run(["make", "-s", "--no-print-directory", "kernel/kernel", "fs.img"], cwd=ROOT,
                           env=make_env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except FileNotFoundError:
        fail("'make' is not installed. xv6 is built with make; run the apt-get command from the handout")
        return False
    text = p.stdout.decode("utf-8", "replace")
    log.write("######## build\n" + text)
    if p.returncode == 0:
        ok("xv6 builds (%.1fs)" % (time.time() - t0))
        return True
    fail("xv6 does not build. The compiler said:")
    lines = [line for line in text.strip().splitlines() if "LOAD segment with RWX permissions" not in line]
    for line in lines[-30:]:
        note(line)
    shown = set()
    for pat, msg in BUILD_HINTS:
        m = re.search(pat, text)
        if m and msg not in shown:
            shown.add(msg)
            hint((m.group(1) + ": " if m.groups() else "") + msg)
    return False


def git_state():
    try:
        rev = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL).stdout.decode().strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode().strip()
        return (rev or "?") + (" + uncommitted changes" if dirty else "")
    except Exception:
        return "?"


def usage():
    print("usage: python3 tests/run.py               all parts except usertests")
    print("       python3 tests/run.py <part> ...    only these parts\n")
    print("parts:")
    for name, (cpus, cmds, _, what) in PARTS.items():
        print("  %-10s %s" % (name, what))


def main(argv):
    names = [n for a in argv for n in re.split(r"[,\s]+", a) if n]
    if any(n in ("-h", "--help", "help", "list") for n in names):
        usage()
        return 0
    bad = [n for n in names if n not in PARTS]
    if bad:
        print("unknown part: %s\n" % " ".join(bad))
        usage()
        return 2
    names = names or DEFAULT
    if sys.version_info < (3, 6):
        print("tests/run.py needs Python 3.6 or newer")
        return 2

    log = open(LOG, "w", encoding="utf-8")
    log.write("tests/run.py %s\ncommit: %s\ndate: %s\n" % (" ".join(names), git_state(), time.ctime()))
    results = []
    machines = {}
    t0 = time.time()
    try:
        if not build(log):
            print("\nlog: tests/last-run.log")
            return 1
        expected = p1test_checks(os.path.join(ROOT, "user", "p1test.c"))
        for name in names:
            cpus, cmds, progs, what = PARTS[name]
            header("%s: %s" % (name, what))
            todo, problems = missing_programs(progs)
            if name in TOOL_CHECKS:
                total = len(TOOL_CHECKS[name]({}))
            else:
                total = len(expected.get(name, [])) or 1
            if todo or problems:
                for p in todo:
                    skip(p)
                for p in problems:
                    fail(p)
                results.append((name, 0, total, not problems))
                continue
            if cpus not in machines:
                for other in machines.values():             # one QEMU at a time
                    other.stop()
                machines = {cpus: Xv6(cpus, log)}
            xv6 = machines[cpus]
            if xv6.boot_failed:
                skip("not run: xv6 did not boot (see above)")
                results.append((name, 0, total, False))
                continue
            if name in TOOL_CHECKS:
                got, total, todo = run_tool_part(name, xv6, cmds)
            elif name == "smp":
                got, total, todo = run_smp_part(xv6)
            elif name == "usertests":
                got, total, todo = run_usertests(xv6)
            else:
                got, total, todo = run_p1test_part(name, xv6, expected.get(name, []))
            results.append((name, got, total, todo))
    except KeyboardInterrupt:
        print("\nstopped.")
        return 130
    finally:
        for m in machines.values():
            m.stop()
        log.close()

    print("\n" + paint("1", "== summary") + paint("2", "  (%.0fs)" % (time.time() - t0)))
    for name, got, total, todo in results:
        if got == total:
            mark = paint("32", "ok  ")
        elif todo:
            mark = paint("33", "todo")
        else:
            mark = paint("31;1", "FAIL")
        print("  %s %-10s %d/%d" % (mark, name, got, total))
    passed = all(got == total for _, got, total, _ in results)
    if passed:
        print(paint("32;1", "\n  all of these pass.") +
              " The grader also runs hidden tests on the same things, so test the edge cases yourself.")
    print("  log: tests/last-run.log")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
