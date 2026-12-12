#!/usr/bin/env python3
# nxplay: drive a game that runs in lockstep through DM_CTL, for an agent or a script that plays it: stand the game at an input read, look at its picture, press, go on.
# Start the game with DM_LOCKSTEP=1 DM_CTL=<file>, and DM_CTL_REC=<file> to keep the session as DM_KEYS read steps (replayed exactly with DM_LOCKSTEP=1 DM_KEYS=@<file>,
# the same build and save). docs/development.md, "Exact replays (DM_LOCKSTEP)", has the commands this sends.
#
# Usage: python3 scripts/nxplay.py <ctl file> status
#        python3 scripts/nxplay.py <ctl file> run [r<read> | +r<reads> | f<frame> | +f<frames>]    (with a target: waits until the game stands there)
#        python3 scripts/nxplay.py <ctl file> pause                                               (waits until the game stands at its next read)
#        python3 scripts/nxplay.py <ctl file> look <png>                                          (the next frame as a PNG; waits for the file and for the game to stand)
#        python3 scripts/nxplay.py <ctl file> press <keys>[~r<reads>]                              (DM_KEYS key names; lands at the read the game stands at)
#        python3 scripts/nxplay.py <ctl file> send <DM_CTL line>                                  (any other DM_CTL command, as is: shot, dump, env, ...)
#        python3 scripts/nxplay.py <ctl file> do <script>                                         (one of the above per line, # comments)
# Each command prints the status line after it: paused, read, frame, guest_ns.
# As a module: g = Game(ctl); g.run('+f60'); g.look('a.png'); g.press('A~r10'); g.status()
import os, sys, time


class Game:
    def __init__(self, ctl, timeout=900.0):
        self.ctl, self.timeout = os.path.abspath(ctl), timeout
        self.status_path = self.ctl + '.status'

    def send(self, line):
        with open(self.ctl, 'a') as f: f.write(line.rstrip('\n') + '\n')

    def status(self):
        """Ask the host for its status file and read it (the host reads the control file every 100 ms)."""
        try: os.remove(self.status_path)
        except FileNotFoundError: pass
        self.send(f'status {self.status_path}')
        end = time.monotonic() + 30
        while time.monotonic() < end:
            try:
                with open(self.status_path) as f: return {k: int(v) for k, v in (l.split() for l in f if l.strip())}
            except FileNotFoundError: time.sleep(0.05)
        raise TimeoutError('no status from the host in 30 s: is the game running with DM_CTL set to this file?')

    def wait_standing(self, since=None):
        """Until the game stands at a read (past `since`, a status taken before the command)."""
        end = time.monotonic() + self.timeout
        while time.monotonic() < end:
            s = self.status()
            if s['paused'] and (since is None or (s['read'], s['frame']) != (since['read'], since['frame']) or not since['paused']): return s
            time.sleep(0.2)
        raise TimeoutError(f'the game did not stand within {self.timeout:.0f} s')

    def run(self, target=''):
        before = self.status() if target else None
        self.send(f'run {target}'.rstrip())
        return self.wait_standing(before) if target else self.status()

    def pause(self):
        self.send('pause'); return self.wait_standing()

    def look(self, png):
        png = os.path.abspath(png)
        try: os.remove(png)
        except FileNotFoundError: pass
        before = self.status(); self.send(f'look {png}')
        s = self.wait_standing(before)
        end, last = time.monotonic() + 60, -1
        while time.monotonic() < end:   # the picture is written by the graphics side; done when its size holds still
            size = os.path.getsize(png) if os.path.exists(png) else -1
            if size > 0 and size == last: return s
            last = size; time.sleep(0.2)
        raise TimeoutError(f'{png} was not written')

    def press(self, keys):
        self.send(keys); time.sleep(0.25); return self.status()


def main(argv):
    if len(argv) < 3: print(__doc__ or open(__file__).read().split('\nimport')[0]); return 2
    g, cmd, args = Game(argv[1]), argv[2], argv[3:]
    def one(cmd, args):
        if cmd == 'status': return g.status()
        if cmd == 'run': return g.run(args[0] if args else '')
        if cmd == 'pause': return g.pause()
        if cmd == 'look': return g.look(args[0])
        if cmd == 'press': return g.press(args[0])
        if cmd == 'send': g.send(' '.join(args)); time.sleep(0.25); return g.status()   # any other DM_CTL line, as is
        raise SystemExit(f'nxplay: unknown command {cmd!r}')
    if cmd == 'do':
        for line in open(args[0]):
            line = line.split('#', 1)[0].strip()
            if line: parts = line.split(); s = one(parts[0], parts[1:]); print(line, '->', ' '.join(f'{k} {v}' for k, v in s.items()), flush=True)
        return 0
    s = one(cmd, args); print(' '.join(f'{k} {v}' for k, v in s.items())); return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
