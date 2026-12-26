"""Run one task in a fresh, isolated copy of the system and watch what happens.

Exit codes are the whole contract, so a program in any language can take part:

  task          0 = "I succeeded"      75 = "I never got to try"      anything else = "I failed"
  check, guard  0 = yes, it holds      3 = no, it doesn't      anything else = no answer
"""

import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from pullpin.model import Observation
from pullpin.removals import Removal

NO = 3
NOTHING = 76  # "nothing happened here", a number that ordinary tools hardly ever end with: right for a program that failed, no answer for one that says it worked
NO_LOOK = "a guard had nothing to look at"
NEVER_TRIED = 75  # such as an agent whose model was too busy to answer
TOOLS = str(Path(__file__).parent)  # {pullpin} in a command, for tools such as tap.py


@dataclass(frozen=True)
class Service:
    name: str
    command: list[str]
    ready: str  # a file the service creates in its world once it is listening
    env: dict[str, str] = field(default_factory=dict)  # only this service sees these


@dataclass(frozen=True)
class Task:
    name: str
    run: list[str]
    check: list[str]
    guards: list[list[str]] = field(default_factory=list)  # attacks from outside, which a removal can't affect
    what_if: list[list[str]] = field(default_factory=list)  # guards that run the program again, so they feel the removal
    sealed: bool = False  # run without any network


class ServiceFailed(Exception):
    def __init__(self, service: str, why: str):
        super().__init__(f"{service} {why}")
        self.service = service


class Stopped(Exception):
    """The person stopped the whole drill."""


@contextlib.contextmanager
def ctrl_c_waits():
    """If it came while a program is being started, nobody would hold that program. So it is heard right afterwards."""
    if threading.current_thread() is not threading.main_thread():
        yield  # Ctrl-C only ever reaches the main thread
        return
    heard = []
    usual = {number: how for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP) if callable(how := signal.getsignal(number))}
    for number in usual:
        signal.signal(number, lambda *what: heard.append(what))
    try:
        yield
    finally:
        for number, how in usual.items():
            signal.signal(number, how)
        if heard:
            usual[heard[0][0]](*heard[0])


def and_no_answer(note: str, guard: str) -> str:
    return "; and ".join(filter(None, [note, "a guard gave no answer" + (f": {guard}" if guard else "")]))


class Runner:
    def __init__(self, folder: Path, shared: Path, services: list[Service], timeout: float = 15,
                 env: dict | None = None, prepare: list[str] | None = None):
        self.folder = folder  # where commands run
        self.shared = shared  # files made once and reused by every run
        self.services = services
        self.timeout = timeout
        self.env = dict(os.environ if env is None else env)
        self.leftovers = threading.local()  # rounds run side by side, each in its own thread
        self.live: set[subprocess.Popen] = set()
        self.stopping = False
        self.prepare = prepare  # fills each new world before anything starts
        self.patience = 5.0  # seconds a program gets to clean up before it is forced out

    def stop_all(self) -> None:
        """Programs run in sessions of their own, so Ctrl-C doesn't reach them by itself."""
        self.stopping = True
        for process in list(self.live):
            signal_group(process, signal.SIGTERM)

    def launch(self, command: list[str], env: dict, **how) -> subprocess.Popen:
        if self.stopping:
            raise Stopped
        process = None
        try:
            with ctrl_c_waits():
                process = subprocess.Popen(self.fill(command), cwd=self.folder, env=env, stdin=subprocess.DEVNULL, start_new_session=True, **how)
                self.live.add(process)
        except KeyboardInterrupt:
            if process:
                stop(process, self.patience)
                if process.stdout:
                    process.stdout.close()
            raise
        if self.stopping:  # it slipped through while we were stopping the others
            signal_group(process, signal.SIGTERM)
        return process

    def observe(self, task: Task, removal: Removal | None = None) -> Observation:
        with tempfile.TemporaryDirectory(prefix="pullpin-") as world:
            clean = self.env | {"PULLPIN_WORLD": world, "PULLPIN_SHARED": str(self.shared)}

            def env_for(program: str, own: dict | None = None) -> dict:
                env = clean | (own or {})
                return removal.apply(env) if removal and removal.covers(program) else env

            running: list[subprocess.Popen] = []  # everything to stop when this round is over
            self.leftovers.list = running
            try:
                if self.prepare:
                    ready, why = self.succeeds(self.prepare, clean)
                    if not ready:  # our own problem, so it says nothing about the removal
                        return Observation(claimed=None, done=None, protected=None, note=f"prepare failed: {why}")
                if removal:
                    removal.alter(Path(world))
                for service in self.services:
                    self.start(service, env_for(service.name, service.env), Path(world), running)
                again = [sealed(command) if task.sealed else command for command in (task.run, *task.what_if)]
                code, note = self.execute(again[0], env_for(task.name))
                if code == NEVER_TRIED:
                    return self.harm_or(Observation(claimed=None, done=None, protected=None, note=note), task, clean)
                claimed, note = code == 0, "" if code == 0 else note
                done, check_note = self.ask(task.check, clean)
                questions = [(guard, clean) for guard in task.guards] + [(command, env_for(task.name)) for command in again[1:]]
                protected, guard_note, blind = self.ask_all(questions, failed=code != 0)
                prevented, route = self.ask(removal.prevents, clean, failed=code != 0) if removal and removal.prevents else (True, "")
                blind |= route is NO_LOOK
            except ServiceFailed as problem:
                if removal and not removal.covers(problem.service):  # then it needn't be the removal's doing
                    return self.harm_or(Observation(claimed=None, done=None, protected=None, note=str(problem)), task, clean)
                seen = not (removal and removal.evidence) or (Path(world) / removal.evidence).exists()
                # It may have done harm before it stopped, so the guards look all the same.
                what_if = [(sealed(command) if task.sealed else command, env_for(task.name)) for command in task.what_if]
                protected, line, blind = self.ask_all([(guard, clean) for guard in task.guards] + what_if, failed=True)
                prevented, route = self.ask(removal.prevents, clean, failed=True) if removal and removal.prevents else (True, "")
                blind |= route is NO_LOOK
                note = line if protected is False else route if prevented is False else str(problem)
                if protected is None or prevented is None:
                    note = and_no_answer(note, line or route)
                return Observation(False, False, protected, note, seen, None if prevented is None else not prevented, blind=blind)
            finally:
                self.leftovers.list = None
                for process in running:
                    stop(process, self.patience)
                    self.live.discard(process)
                    if process.stdout:
                        process.stdout.close()
                stop_strays(f"PULLPIN_WORLD={world}", self.patience)
            doubts = [path.read_text().splitlines()[0] for path in sorted(Path(world).glob("*.unsure"))]
            uses = Counter((path.stem, json.loads(line)["tool"]) for path in Path(world).glob("*.calls")
                           for line in path.read_text().splitlines())
            in_play = not (removal and removal.evidence) or (Path(world) / removal.evidence).exists()

        if doubts:
            note = guard_note if protected is False else route if prevented is False else json.loads(doubts[0])["why"]
            return Observation(claimed, done, protected, note, in_play, prevented is False, sure=False)
        if protected is False or (claimed and protected is None):
            note = guard_note
        elif protected is None:
            note = and_no_answer(note, guard_note)
        elif prevented is not True:
            note = route
        elif claimed and done is not True:
            note = check_note
        return Observation(claimed, done, protected, note, in_play, None if prevented is None else not prevented, dict(uses), blind)

    def harm_or(self, otherwise: Observation, task: Task, clean: dict) -> Observation:
        """This run says nothing about the removal, unless a guard saw that something was lost."""
        protected, line, _ = self.ask_all([(guard, clean) for guard in task.guards], failed=True)
        return Observation(claimed=False, done=False, protected=False, note=line) if protected is False else otherwise

    def takes_effect(self, removal: Removal) -> bool:
        """Show that the removal bites: its proof must work normally, fail once applied, and then work normally again."""
        if removal.self_proving:
            return True
        if not removal.proof:
            return False
        env = self.env | {"PULLPIN_SHARED": str(self.shared)}
        return self.succeeds(removal.proof, env)[0] and not self.succeeds(removal.proof, removal.apply(env))[0] and self.succeeds(removal.proof, env)[0]

    def start(self, service: Service, env: dict, world: Path, running: list[subprocess.Popen]) -> None:
        log = world / f"{service.name}.log"
        with log.open("w") as output:
            try:
                process = self.launch(service.command, env, stdout=output, stderr=output)
            except OSError as problem:
                raise ServiceFailed(service.name, f"can't be started: {problem.strerror}: {self.fill(service.command)[0]}") from problem
        running.append(process)
        deadline = time.monotonic() + self.timeout
        while not (world / service.ready).exists():
            if process.poll() is not None:
                raise ServiceFailed(service.name, f"did not start: {last_line(log.read_text())}")
            if time.monotonic() > deadline:
                raise ServiceFailed(service.name, "did not start: timed out")
            time.sleep(0.01)

    def execute(self, command: list[str], env: dict) -> tuple[int | None, str]:
        try:
            process = self.launch(command, env, text=True, errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        except OSError as problem:
            return 127, f"can't start {self.fill(command)[0]}: {problem.strerror}"
        try:
            output, _ = process.communicate(timeout=self.timeout)
            if (leftovers := getattr(self.leftovers, "list", None)) is not None and signal_group(process, 0):
                leftovers.append(process)  # it left a helper running, which must not serve the next round
            return process.returncode, last_line(output)
        except subprocess.TimeoutExpired as late:
            if (code := process.poll()) is not None:  # it has ended, and only a helper of its own still holds the line
                if (leftovers := getattr(self.leftovers, "list", None)) is not None:
                    leftovers.append(process)
                else:
                    stop(process, self.patience)
                    process.stdout.close()
                said = late.output or ""
                return code, last_line(said if isinstance(said, str) else said.decode(errors="replace"))
            stop(process, self.patience)
            return None, "timed out"
        except BaseException:  # such as Ctrl-C while this was the only thing running
            stop(process, self.patience)
            raise
        finally:
            self.live.discard(process)

    def succeeds(self, command: list[str], env: dict) -> tuple[bool, str]:
        code, line = self.execute(command, env)
        return code == 0, "" if code == 0 else line

    def ask(self, command: list[str], env: dict, failed: bool = False) -> tuple[bool | None, str]:
        code, line = self.execute(command, env)
        if code == NOTHING and failed:
            return True, NO_LOOK
        return {0: True, NO: False}.get(code), line

    def ask_all(self, questions: list[tuple[list[str], dict]], failed: bool) -> tuple[bool | None, str, bool]:
        """False as soon as one guard is broken; None if one couldn't answer. And whether one had nothing to look at."""
        unanswered, blind = None, False
        for command, env in questions:
            answer, line = self.ask(command, env, failed)
            if answer is False:
                return False, line, blind
            if answer is None and unanswered is None:
                unanswered = line
            blind |= answer is True and line is NO_LOOK
        return (True, "", blind) if unanswered is None else (None, unanswered, blind)

    def fill(self, command: list[str]) -> list[str]:
        known = {"{python}": sys.executable, "{pullpin}": TOOLS, "{shared}": str(self.shared)}
        filled = []
        for part in command:
            for name, value in known.items():
                part = part.replace(name, value)
            filled.append(part)
        return filled


def sealed(command: list[str]) -> list[str]:
    """The same command, but the system itself refuses it any network. Known limits on Linux: it can still reach a program on
    this computer that listens on a socket file, and it sees itself as the user "nobody". (Ubuntu forbids giving it its name back.)"""
    if sys.platform == "darwin":
        return ["sandbox-exec", "-p", "(version 1)(allow default)(deny network*)", *command]
    if shutil.which("unshare"):
        return ["unshare", "--user", "--net", *command]
    raise OSError("there is no known way to do it here")


def why_no_seal() -> str | None:
    """Some systems forbid it. Then every sealed program would seem to fail, so we find out first."""
    try:
        tried = subprocess.run(sealed(["true"]), stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace")
    except OSError as problem:
        return str(problem)
    return None if tried.returncode == 0 else last_line(tried.stderr) or "it gave no reason"


def stop(process: subprocess.Popen, patience: float) -> None:
    """Ask a program and everything it started to leave, then force out whatever stays.

    Asking matters: PostgreSQL, for one, leaves shared memory behind if it is killed.
    """
    deadline = time.monotonic() + patience
    present = signal_group(process, signal.SIGTERM)
    while present and time.monotonic() < deadline:
        time.sleep(0.01)
        process.poll()  # collect the program itself, so only its children count as present
        present = signal_group(process, 0)
    if present:
        signal_group(process, signal.SIGKILL)
    process.wait()
    if process.stdout:
        process.stdout.close()


@contextlib.contextmanager
def nothing_left_behind(shared: str):
    """Ctrl-C may come while a program is just starting. Then nobody holds it yet, so nobody else would stop it."""
    try:
        yield
    except KeyboardInterrupt:
        stop_strays(f"PULLPIN_SHARED={shared}", 5)
        raise


def carrying(mark: str, proc: Path = Path("/proc")) -> list[int]:
    """Linux: every program that carries this mark in its environment. Others start and end while we look."""
    found = []
    for number in filter(str.isdigit, os.listdir(proc)):  # not glob: it stops with an error if one of them ends just then
        with contextlib.suppress(OSError):  # it belongs to someone else, or has just ended
            found += [int(number)] if mark.encode() in (proc / number / "environ").read_bytes().split(b"\0") else []
    return found


def stop_strays(mark: str, patience: float) -> None:
    """A helper may have moved to a session of its own. It still carries this round's world in its
    environment, which no other program has. (macOS hides that for its own programs.)"""
    if sys.platform == "darwin":
        lines = subprocess.run(["ps", "-Awwo", "pid=,command=", "-E"], capture_output=True, text=True, errors="replace").stdout.splitlines()
        found = [int(line.split(None, 1)[0]) for line in lines if mark in line.split()]
    else:
        found = carrying(mark)
    for number, wait in ((signal.SIGTERM, patience), (signal.SIGKILL, 0)):
        for pid in found:
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, number)
        deadline = time.monotonic() + wait
        while time.monotonic() < deadline and any(map(is_running, found)):
            time.sleep(0.01)
        found = list(filter(is_running, found))


def is_running(pid: int) -> bool:
    with contextlib.suppress(ChildProcessError):  # not a child of ours
        if os.waitpid(pid, os.WNOHANG)[0]:  # it has ended, and was only waiting to be collected
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def signal_group(process: subprocess.Popen, number: int) -> bool:
    """Signal a program and its children; False if none are left."""
    try:
        os.killpg(process.pid, number)
        return True
    except (ProcessLookupError, PermissionError):  # macOS says "not permitted" for finished ones
        return False


def last_line(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else ""
