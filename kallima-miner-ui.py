#!/usr/bin/env python3
"""
Kallima Miner UI: a small panel that shows your own Kallima (SYNTH testnet) miner.

You have a miner running from the Kallima quickstart. This shows its stats on your computer:
mining or not, speed, balance, wins and server health, in three retro looks and a modern dashboard.

What it needs
  Python 3.8 or newer on the computer you want to see it on.
  A name to show on screen: any nickname (--name). It is only used by the panel.
  The miner: either on this computer (Linux), or on a server you can reach with SSH.
  For a server: its IP address. The server login username and SSH key are looked for in this
  computer's login history for that address (run with just --host IP), and asked for if not found.
  The username is the account the miner runs under. Kallima does not run as root, so it is not
  root, even if the server provider's email says root.
  If you only have a password, a key can be added; the password is typed in your own terminal.

Running it
  python3 kallima-miner-ui.py                                   asks for what it needs
  python3 kallima-miner-ui.py --local                           miner is on this computer
  python3 kallima-miner-ui.py --host IP --user NAME --key KEY   miner is on a server
  python3 kallima-miner-ui.py --update                          new version over an old one, same settings
  Optional: --port SSHPORT  --name PLAYER  --uninstall      (Windows: py instead of python3)

What it does
  Installs to ~/.kallima-miner-ui, adds a desktop icon and a kallima-miner-ui command, and opens in your
  browser on this computer only. It reads from your miner.
  It adds one thing there: a speed recorder (~/.kallima-speed, run once a minute by cron) so the speed
  chart fills while the panel is closed. Skip it with --no-recorder; --uninstall removes it.
  It can also add your public key to your server, if you choose that.

Keep private
  Private keys, passwords, invite words and recovery words. It never needs the last two.

Unofficial. Tested on Mac only. The whole program is in this file as plain text. MIT, (c) 2026 MouseTech.
"""
import argparse, os, re, shutil, struct, subprocess, sys, time, urllib.request, webbrowser, zlib
from pathlib import Path

HOME = Path.home()
DEST = HOME / '.kallima-miner-ui'
APP = DEST / 'app'
WINDOWS, MAC = os.name == 'nt', sys.platform == 'darwin'

def shortcuts():
    desktop = HOME / 'Desktop'
    if WINDOWS:
        return [DEST / 'kallima-miner-ui.bat', desktop / 'Kallima Miner UI.bat']
    found = [HOME / '.local/bin/kallima-miner-ui']
    if MAC:
        return found + [desktop / 'Kallima Miner UI.command']
    return found + [HOME / '.local/share/applications/kallima-miner-ui.desktop', desktop / 'kallima-miner-ui.desktop']

def install_files():
    APP.mkdir(parents=True, exist_ok=True)
    for name, text in FILES.items():
        (APP / name).write_text(text, encoding='utf-8')

ICON = [
    '................',
    '...........SSSS.',
    '..GG.YYYY.GG.NSS',
    '.GPPGYWWYGPPGN.S',
    '.GPPYYYYYYPPGN..',
    '..GGGGGGGGGG.N..',
    '..GKKGGGGKKGN...',
    '..GKKGGGGKKGN...',
    '.W.GGGPPGGG.N...',
    '..W.GGPPGG.WN...',
    '....GGGGGGGGN...',
    '...GGWWWWGGNN...',
    '...GGWWWWGGG....',
    '...GGGGGGGG.....',
    '....GG..GG......',
    '................']
INKS = {'S': (205, 214, 222), 'N': (150, 96, 46), 'G': (190, 190, 204), 'P': (255, 150, 180),
        'Y': (255, 210, 63), 'W': (255, 248, 222), 'K': (20, 20, 28)}

def write_icon(path, size=512):
    """Draws the mining mouse as a PNG, so no picture file has to be downloaded."""
    cell, radius, rows = size // 16, size // 5, []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            dx, dy = max(radius - x, x - (size - 1 - radius), 0), max(radius - y, y - (size - 1 - radius), 0)
            if dx * dx + dy * dy > radius * radius:
                row += bytes(4)
            else:
                row += bytes(INKS.get(ICON[y // cell][x // cell], (16, 36, 58))) + b'\xff'
        rows.append(bytes(row))
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0))
                     + chunk(b'IDAT', zlib.compress(b''.join(rows), 9)) + chunk(b'IEND', b''))

def mac_icon(target, picture):
    """Asks macOS to show the picture as that file's icon. If it cannot, the plain icon stays."""
    script = ('ObjC.import("AppKit");function run(a){var i=$.NSImage.alloc.initWithContentsOfFile(a[0]);'
              'return $.NSWorkspace.sharedWorkspace.setIconForFileOptions(i,a[1],0)}')
    try:
        subprocess.run(['osascript', '-l', 'JavaScript', '-e', script, str(picture), str(target)],
                       capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        pass

def add_shortcuts():
    py, app = sys.executable, APP / 'app.py'
    picture = DEST / 'icon.png'
    write_icon(picture)
    for path in shortcuts():
        if path.parent.name == 'Desktop' and not path.parent.is_dir():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        if WINDOWS:
            text = '@echo off\n"%s" "%s"\npause\n' % (py, app)
        elif path.suffix == '.desktop':
            text = '[Desktop Entry]\nType=Application\nName=Kallima Miner UI\nExec="%s" "%s"\nIcon=%s\nTerminal=true\n' % (py, app, picture)
        else:
            text = '#!/bin/sh\nexec "%s" "%s" "$@"\n' % (py, app)
        path.write_text(text, encoding='utf-8')
        if not WINDOWS:
            path.chmod(0o755)
        if MAC and path.parent.name == 'Desktop':
            mac_icon(path, picture)

def running_url():
    """The panel already open from an earlier run, if there is one."""
    try:
        url = re.findall(r'http://127\.0\.0\.1:\d+/', (DEST / 'panel.log').read_text())[-1]
        page = urllib.request.urlopen(url, timeout=2).read().decode('utf-8', 'replace')
    except (OSError, IndexError, ValueError):
        return None, None
    token = re.search(r"TOKEN='([0-9a-f]+)'", page)
    return (url, token[1]) if token and 'MouseTech' in page else (None, None)

def stop_panel():
    url, token = running_url()
    if url:
        try:
            urllib.request.urlopen(urllib.request.Request(url + 'api/quit', data=b'', headers={'X-Token': token}), timeout=5)
            time.sleep(1)
        except OSError:
            pass

def start_panel(show):
    """Starts the panel on its own, so whoever ran this gets their terminal back."""
    stop_panel()
    log = DEST / 'panel.log'
    with open(log, 'w') as out:
        extra = {'creationflags': 0x00000008} if WINDOWS else {'start_new_session': True}
        subprocess.Popen([sys.executable, '-u', str(APP / 'app.py'), '--no-browser'],
                         stdin=subprocess.DEVNULL, stdout=out, stderr=out, **extra)
    for _ in range(50):
        url, _token = running_url()
        if url:
            if show:
                webbrowser.open(url)
            print('Panel open at ' + url + '  (close it with SHUTDOWN in the panel)')
            return
        time.sleep(0.2)
    print('The panel did not start. Run kallima-miner-ui.py again.')

def main():
    parser = argparse.ArgumentParser(description='Set up Kallima Miner UI.')
    where = parser.add_mutually_exclusive_group()
    where.add_argument('--host', help='IP address of the server your miner is on')
    where.add_argument('--local', action='store_true', help='the miner is on this computer')
    parser.add_argument('--user', help='server login username (the word before the @), not a nickname')
    parser.add_argument('--port', type=int, default=22, help='SSH port, only if your server does not use 22')
    parser.add_argument('--key', default='', help='name or path of the SSH key for that server')
    parser.add_argument('--name', default='MINER')
    parser.add_argument('--rent', default='', help=argparse.SUPPRESS)  # no longer used, still accepted
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--no-recorder', action='store_true', help='do not add the speed recorder to the miner')
    parser.add_argument('--uninstall', action='store_true')
    parser.add_argument('--update', action='store_true', help='reinstall over an existing install, keeping its settings')
    args = parser.parse_args()
    if sys.version_info < (3, 8):
        sys.exit('Python 3.8 or newer is needed.')
    if args.uninstall:
        stop_panel()
        install_files()
        sys.path.insert(0, str(APP))
        sys.dont_write_bytecode = True
        import common
        saved = common.load()
        if saved and not common.ask_miner(saved, 'recorder-off').get('error'):
            print('Speed recorder removed from your miner.')
        elif saved:
            print('Could not reach your miner. To remove the recorder there: delete its line with "crontab -e", and ~/.kallima-speed')
        for path in shortcuts():
            if path.is_file():
                path.unlink()
        shutil.rmtree(DEST, ignore_errors=True)
        print('Removed. Your miner and any SSH keys were left alone.')
        return 0
    if args.local and not sys.platform.startswith('linux'):
        sys.exit('--local is for a miner on this computer, which needs Linux. For a server use --host.')
    install_files()
    sys.path.insert(0, str(APP))
    sys.dont_write_bytecode = True
    import common, setup
    if args.update:
        config = common.load()
        if not config:
            print('Nothing installed to update yet. Run it without --update.')
            return 2
        print('Updating, keeping your settings. Testing the connection, this can take a minute...')
        result = common.ask_miner(config, 'status')
        if result.get('error'):
            print('Updated, but the miner could not be reached: ' + result['error'])
        elif not args.no_recorder:
            common.add_recorder(config)
        add_shortcuts()
        start_panel(not args.no_browser)
        return 0
    if not (args.host or args.local):
        if not sys.stdin.isatty():
            sys.exit('Say where the miner is: --local, or --host ADDRESS --user USERNAME')
        code = setup.main()
        if code == 0:
            add_shortcuts()
            start_panel(not args.no_browser)
        return code
    config = {'mode': 'local' if args.local else 'ssh'}
    if args.host:
        if not common.HOST_RE.fullmatch(args.host):
            sys.exit('That does not look like a server address.')
        if not args.user:
            past = setup.past_login(args.host)
            if past:
                print('Login history for this address shows username "%s"%s.' % (past[0], ' and key "%s"' % Path(past[1]).name if past[1] else ''))
                print('To use it, add: --user %s%s' % (past[0], ' --key ' + Path(past[1]).name if past[1] else ''))
            else:
                print('No earlier login to this address was found. --user is needed: the server login username,')
                print('the account on the server that the miner runs under. It is not a nickname. Kallima does not')
                print('run as root, so it is not root, even if the server provider\'s email says root.')
            if not args.key:
                keys = setup.key_files()
                print('--key is also needed. Keys on this computer: ' + (', '.join(k.name for k in keys) if keys else 'none yet'))
            return 3
        if not common.USER_RE.fullmatch(args.user):
            sys.exit('Usernames are lower case letters, numbers, - or _.')
        if not 0 < args.port < 65536:
            sys.exit('The SSH port is a number from 1 to 65535.')
        config.update(host=args.host, user=args.user, port_ssh=args.port)
        keys = setup.key_files()
        if args.key:
            config['key'] = setup.named_key(args.key)
            if not config['key']:
                sys.exit('No key called %s. Use a name from ~/.ssh or a full path, not the .pub file.' % args.key)
        elif keys:
            print('A server needs --key. Keys on this computer:')
            for key in keys:
                print('  ' + key.name)
            return 3
        else:
            print('No SSH key on this computer yet. Running this file with no options, in a terminal, makes one.')
            return 2
    config['name'] = re.sub(r'[^A-Za-z0-9 _-]', '', args.name)[:16] or 'MINER'
    config['port'] = 8790
    print('Testing the connection, this can take a minute...')
    result = common.ask_miner(config, 'status')
    if result.get('error'):
        if result['error'] == 'Could not reach your miner' and config['mode'] == 'ssh':
            common.save(config)
            print('That key could not log in. Check the address, username and key. Running this file with no options can add one.')
            return 2
        print('Not working yet: ' + result['error'])
        return 1
    common.save(config)
    if not args.no_recorder:
        common.add_recorder(config)
    add_shortcuts()
    print('Connected. Node %s, wallet %s, miner %s.' % tuple('running' if result.get(k) else 'not running' for k in ('node', 'wallet', 'miner')))
    start_panel(not args.no_browser)
    return 0

# ----------------------------- BUNDLED FILES -----------------------------
FILES = {}

FILES['common.py'] = r'''# Settings and the one way of talking to the miner, shared by setup and the app.
import json, os, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = Path.home() / '.kallima-miner-ui' / 'config.json'
HOST_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9.:-]{0,252}')
USER_RE = re.compile(r'[a-z_][a-z0-9_-]{0,31}')

def load():
    try:
        return json.loads(CONFIG.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None

def save(config):
    CONFIG.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(config, indent=2), encoding='utf-8')
    try:
        os.chmod(CONFIG, 0o600)
    except OSError:
        pass

def ssh_base(config):
    return ['ssh', '-i', config['key'], '-o', 'IdentitiesOnly=yes', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10',
            '-o', 'StrictHostKeyChecking=accept-new', '-p', str(config.get('port_ssh', 22)), '-l', config['user'], config['host']]

def add_recorder(config):
    r = ask_miner(config, 'recorder')
    if r.get('recorder'):
        print('Speed recorder added on your miner: ~/.kallima-speed, one scheduled task a minute. --uninstall removes it.')
    else:
        print('Speed recorder not added (%s). The panel still works.' % r.get('error', 'no answer'))

def ask_miner(config, action):
    script = (HERE / 'remote.py').read_text(encoding='utf-8')
    if config['mode'] == 'local':
        cmd = [sys.executable, '-I', '-', action]
    else:
        cmd = ssh_base(config) + ['python3 -I - ' + action]
    try:
        r = subprocess.run(cmd, input=script, capture_output=True, text=True, timeout=960)
        return json.loads(r.stdout)
    except FileNotFoundError:
        return {'error': 'SSH is not installed on this computer'}
    except (subprocess.TimeoutExpired, ValueError, OSError):
        return {'error': 'Could not reach your miner'}
'''

FILES['remote.py'] = r'''# Runs on the machine that mines. It only reads, apart from one thing: the optional speed recorder
# (action 'recorder' adds it, 'recorder-off' removes it). It never touches the miner, node or wallet.
# Sent over SSH, or run directly if the miner is on this computer.
import base64, hashlib, json, os, re, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

HOME = Path.home()
TOOLS = HOME / '.local/share/synth-tools/kallima'
KITS = HOME / '.local/share/synth-downloads/kallima'

def processes():
    found = []
    for entry in os.listdir('/proc'):
        if not entry.isdigit():
            continue
        try:
            if os.stat('/proc/' + entry).st_uid != os.getuid():
                continue
            args = Path('/proc/%s/cmdline' % entry).read_bytes().split(b'\0')
            found.append([a.decode('utf-8', 'replace') for a in args if a])
        except OSError:
            continue
    return found

def release(procs):
    """The installed release in use: the one running, otherwise the newest complete one."""
    for args in procs:
        for arg in args:
            m = re.search(r'synth-tools/kallima/([0-9a-f]{64})/', arg)
            if m and (KITS / m[1]).is_dir():
                return m[1]
    if not TOOLS.is_dir():
        return None
    done = [p for p in TOOLS.iterdir() if re.fullmatch('[0-9a-f]{64}', p.name) and (KITS / p.name).is_dir()]
    return max(done, key=lambda p: p.stat().st_mtime).name if done else None

def launcher(digest):
    """The quickstart's own launcher, with the same checks before anything runs."""
    kit = KITS / digest
    manifest = kit / 'manifest.json'
    install = kit / 'miner-source/participant/join/install.py'
    raw = manifest.read_bytes()
    if hashlib.sha256(raw).hexdigest() != digest or json.loads(raw)['installer'] != hashlib.sha256(install.read_bytes()).hexdigest():
        raise ValueError('release check failed')
    return ['/usr/bin/python3', '-IB', str(install), '--network', 'kallima', '--manifest', str(manifest), '--sha256', digest]

def run(cmd, timeout=90):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ''

def js(text):
    try:
        return json.loads(text.splitlines()[-1])
    except (ValueError, IndexError):
        return None

def network(procs):
    """Network speed and block time, asked of your own node on its local-only port."""
    try:
        cfg = next(a[i + 1] for a in procs if a and 'zebrad-kallima' in a[0] for i, v in enumerate(a[:-1]) if v == '-c')
        rpc = Path(cfg).read_text().split('[rpc]')[1].split('\n[')[0]
        port = int(re.search(r'^listen_addr *= *"127\.0\.0\.1:(\d+)"', rpc, re.M)[1])
        cookie = Path(re.search(r'^cookie_dir *= *"([^"]+)"', rpc, re.M)[1], '.cookie').read_bytes().strip()
        head = {'Authorization': 'Basic ' + base64.b64encode(cookie).decode(), 'Content-Type': 'application/json'}
        local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        def call(method, *params):
            body = json.dumps({'id': 1, 'method': method, 'params': list(params)}).encode()
            with local.open(urllib.request.Request('http://127.0.0.1:%d' % port, body, head), timeout=10) as r:
                return json.load(r)['result']
        info = call('getmininginfo')
        height = info['blocks']
        back = min(100, height - 1)
        span = call('getblock', str(height), 1)['time'] - call('getblock', str(height - back), 1)['time']
        return {'speed': info['networksolps'], 'block_seconds': span / back}
    except Exception:
        return None

def last_find():
    # the miner saves a receipt when the pool accepts a find; only the file's time is read
    try:
        newest = max(p.stat().st_mtime for p in (Path.home() / '.local/share/kallima-miner/proof-receipts').glob('*.json'))
        return max(0, round(time.time() - newest)), int(newest)
    except ValueError:
        return None, 0  # no finds yet
    except OSError:
        return None, None

MARK = '# kallima-miner-ui speed recorder'
RECORDER = """# Added by Kallima Miner UI. Once a minute: notes the mining speed, keeps the last 24 hours.
import json, time
from pathlib import Path
status = Path.home() / '.local/share/kallima-miner/status.json'
out = Path.home() / '.kallima-speed/samples.csv'

def read():
    s = json.loads(status.read_text())
    return s['job'], int(s['hashes']), float(s['at'])

for attempt in range(2):  # a new block can arrive in the middle of a reading
    try:
        a = read()
        time.sleep(20)
        b = read()
    except (OSError, ValueError, KeyError, TypeError):
        break
    if a[0] == b[0] and b[1] > a[1] and b[2] > a[2]:
        rate = min(60.0, (b[1] - a[1]) / (b[2] - a[2]))
        lines = out.read_text().splitlines() if out.exists() else []
        lines.append('%d,%.1f' % (time.time(), rate))
        out.write_text('\\n'.join(lines[-1440:]) + '\\n')
        break
"""

def recorder(on):
    folder = HOME / '.kallima-speed'
    try:
        have = subprocess.run(['crontab', '-l'], capture_output=True, text=True, timeout=30)
        if have.returncode and 'no crontab' not in have.stderr:
            return {'error': 'could not read the scheduled tasks, so nothing was changed'}
        lines = [l for l in (have.stdout.splitlines() if not have.returncode else []) if MARK not in l]
        if on:
            folder.mkdir(mode=0o700, exist_ok=True)
            (folder / 'record.py').write_text(RECORDER)
            lines.append('* * * * * /usr/bin/python3 -I "$HOME/.kallima-speed/record.py" >/dev/null 2>&1 ' + MARK)
        done = subprocess.run(['crontab', '-'], input=''.join(l + '\n' for l in lines), capture_output=True, text=True, timeout=30)
        if done.returncode:
            return {'error': 'could not save the scheduled task'}
        if not on:
            shutil.rmtree(str(folder), ignore_errors=True)
        return {'recorder': on}
    except (OSError, subprocess.TimeoutExpired):
        return {'error': 'this machine has no crontab, so nothing was added'}

def history():
    # [seconds ago, speed] from the recorder, oldest first
    try:
        now, found = time.time(), []
        for line in (HOME / '.kallima-speed/samples.csv').read_text().splitlines():
            at, rate = line.split(',')
            if now - float(at) < 86400:
                found.append([max(0, round(now - float(at))), float(rate)])
        return found
    except (OSError, ValueError):
        return []

def main():
    action = sys.argv[1] if len(sys.argv) > 1 else 'status'
    if not Path('/proc').is_dir():
        return {'error': 'The miner needs Linux, and this machine is not running it'}
    if action in ('recorder', 'recorder-off'):
        return recorder(action == 'recorder')
    procs = processes()
    digest = release(procs)
    if not digest:
        return {'error': 'No Kallima install found for this user. Finish the quickstart first and check the username'}
    try:
        base = launcher(digest)
    except (OSError, ValueError, KeyError):
        return {'error': 'The installed release did not pass its own check'}
    home = str(HOME / 'kallima-wallet')
    for args in procs:
        for arg in args:
            if arg.startswith('-d=') and arg.endswith('/wallet'):
                home = arg[3:-len('/wallet')]
    wallet = base + ['wallet', '--home', home]
    if action == 'wins':
        return {'wins': js(run(base + ['join', 'history', '--wallet-home', home], 900))}  # slower with every win
    if action == 'address':
        return {'address': (js(run(wallet + ['address'])) or {}).get('receiver')}
    miner = any(any(a.endswith('/miner/client.py') for a in p) and 'start' in p for p in procs)
    def up(name):
        return any(p and name in p[0] for p in procs)
    found, found_at = last_find()
    total, used, _ = shutil.disk_usage(str(HOME))
    mem = {l.split(':')[0]: int(l.split()[1]) for l in open('/proc/meminfo')}
    return {
        'network': 'kallima', 'paused': False, 'net': network(procs), 'found': found, 'found_at': found_at, 'history': history(),
        'node': up('zebrad-kallima'), 'wallet': up('zallet-kallima'), 'miner': miner,
        'mining': run(base + ['miner', 'status']) if miner else '',
        'sync': js(run(wallet + ['status'])),
        'balance': js(run(wallet + ['balance'])),
        'disk': round(used * 100 / total),
        'cpu': min(100, round(os.getloadavg()[0] * 100 / os.cpu_count())),
        'mem': round(100 - mem['MemAvailable'] * 100 / mem['MemTotal']),
        'uptime': float(open('/proc/uptime').read().split()[0]),
    }

print(json.dumps(main()))
'''

FILES['setup.py'] = r'''#!/usr/bin/env python3
"""Walkthrough: asks where your miner is, saves the answers on this computer, and tests them."""
import re, shutil, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import common

def ask(question, default=''):
    answer = input(question + (' [%s]' % default if default else '') + ': ').strip()
    return answer or default

def yes(question, default=False):
    answer = input(question + (' [Y/n]: ' if default else ' [y/N]: ')).strip().lower()
    return default if not answer else answer.startswith('y')

def past_login(host):
    """How this computer has logged in to that address before. Looks only at history lines naming it."""
    found = []
    for name in ('.zsh_history', '.bash_history'):
        try:
            text = (Path.home() / name).read_text(encoding='utf-8', errors='replace')
        except OSError:
            continue
        for line in text.splitlines():
            if host not in line:
                continue
            command = re.sub(r'^: \d+:\d+;', '', line).strip()
            words = [w.strip('"').strip("'") for w in command.split()]
            if not words or words[0] != 'ssh':
                continue
            for i, word in enumerate(words[1:], 1):
                user, at, address = word.partition('@')
                if at and address == host and common.USER_RE.fullmatch(user):
                    key = named_key(words[words.index('-i') + 1]) if '-i' in words[:-1] else ''
                    found.append((user, key))
    if not found:
        return None
    # an ordinary account is more likely to be the miner than root; then the latest, then one with a key
    ordinary = [f for f in found if f[0] != 'root'] or found
    return ([f for f in ordinary if f[1]] or ordinary)[-1]

def key_files():
    """Names of the keys on this computer. Only file names are read, never their contents."""
    ssh_dir = Path.home() / '.ssh'
    if not ssh_dir.is_dir():
        return []
    return sorted(p.with_suffix('') for p in ssh_dir.glob('*.pub') if p.with_suffix('').is_file())

def named_key(text):
    """A key typed as a name from the list, or a full path."""
    for candidate in (Path(text).expanduser(), Path.home() / '.ssh' / text):
        if candidate.suffix != '.pub' and candidate.is_file():
            return str(candidate)
    return ''

def choose_key(old):
    keys = key_files()
    print('\nHow do you log in to that server?')
    print('If you use a password, or are not sure, choose n. A password is not the same as a key.')
    print('If you already use an SSH key, choose it by name. Only its location is saved.')
    for n, key in enumerate(keys, 1):
        print('  %d. %s' % (n, key.name))
    print('  n. I use a password (make a key for me)')
    while True:
        pick = ask('n, a number, or the path to a key', old or ('' if keys else 'n'))
        if pick.isdigit() and 0 < int(pick) <= len(keys):
            return str(keys[int(pick) - 1])
        if pick.lower() == 'n':
            return new_key()
        if named_key(pick):
            return named_key(pick)
        print('That is not one of the choices.')

def new_key():
    ssh_dir = Path.home() / '.ssh'
    key = ssh_dir / 'kallima_rig'
    if not key.exists():
        ssh_dir.mkdir(mode=0o700, exist_ok=True)
        print('Making a key just for this panel. It has no passphrase, so keep this computer locked.')
        subprocess.run(['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-C', 'kallima-rig', '-f', str(key)], check=True)
    return str(key)

def add_key(config):
    public = Path(config['key'] + '.pub')
    if not public.is_file():
        print('No matching .pub file for that key.')
        return
    target = config['user'] + '@' + config['host']
    port = str(config['port_ssh'])
    print('\nYou may be asked for that machine\'s password. Type it here, in this window.')
    print('It stays hidden as you type, and this program never sees or saves it.')
    if shutil.which('ssh-copy-id'):
        subprocess.run(['ssh-copy-id', '-p', port, '-i', str(public), target])
    else:
        remote = 'umask 077; mkdir -p ~/.ssh; cat >> ~/.ssh/authorized_keys'
        subprocess.run(['ssh', '-p', port, target, remote], input=public.read_text(encoding='ascii'), text=True)
    print('If that did not work, add this line to ~/.ssh/authorized_keys on the miner yourself:')
    print('  ' + public.read_text(encoding='ascii').strip())
    input('Press Enter when done. ')

def main():
    old = common.load() or {}
    print('\nKallima Miner UI setup\n-------------------')
    print('This panel only watches your own miner. Your answers stay on this computer.')
    print('It will never ask for invite words or recovery words. Do not type them into it.\n')
    print('Where is your miner running?')
    print('  1. On this computer (it must be Linux)')
    print('  2. On another machine, such as a rented server')
    mode = ask('1 or 2', '1' if old.get('mode') == 'local' else '2')
    config = {'mode': 'local' if mode == '1' else 'ssh'}
    if config['mode'] == 'ssh':
        while True:
            config['host'] = ask('\nIP address of that server', old.get('host', ''))
            if common.HOST_RE.fullmatch(config['host']):
                break
            print('That does not look like an address.')
        past = past_login(config['host'])
        if past and yes('\nYou have logged in to it from here as "%s"%s. Use that?' % (past[0], ' with the key ' + Path(past[1]).name if past[1] else ''), True):
            old = dict(old, user=past[0], key=past[1] or old.get('key', ''))
        else:
            past = None
        while not past:
            print('\nThis is the account on the server that your miner runs under, not a nickname.')
            print('Kallima does not run as root, so it is not root, even if your server email says root.')
            config['user'] = ask('Server login username', old.get('user', ''))
            if common.USER_RE.fullmatch(config['user']):
                break
            print('Usernames are lower case letters, numbers, - or _.')
        if past:
            config['user'] = past[0]
        while True:
            port = ask('SSH port (just press Enter unless you were given a different one)', str(old.get('port_ssh', 22)))
            if port.isdigit() and 0 < int(port) < 65536:
                config['port_ssh'] = int(port)
                break
            print('That is a number, usually 22.')
        config['key'] = past[1] if past and past[1] else choose_key(old.get('key', ''))
    name = re.sub(r'[^A-Za-z0-9 _-]', '', ask('\nName to show on screen (any nickname)', old.get('name', 'MINER')))[:16]
    config['name'] = name or 'MINER'
    config['port'] = old.get('port', 8790)
    common.save(config)
    print('\nTesting the connection, this can take a minute...')
    result = common.ask_miner(config, 'status')
    if result.get('error') == 'Could not reach your miner' and config['mode'] == 'ssh' and yes('Could not log in yet. Add a key to the server now?', True):
        add_key(config)
        result = common.ask_miner(config, 'status')
    if result.get('error'):
        print('\nNot working yet: ' + result['error'])
        print('Your answers are saved. Fix the problem and run kallima-miner-ui.py again.')
        return 1
    print('\nConnected. Node %s, wallet %s, miner %s.' % tuple('running' if result.get(k) else 'not running' for k in ('node', 'wallet', 'miner')))
    print('\nThe speed chart can keep filling while the panel is closed. This adds a small recorder to your miner.')
    if yes('Add it?', True):
        common.add_recorder(config)
    return 0

if __name__ == '__main__':
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        sys.exit('\nSetup stopped. Nothing else was changed.')
'''

FILES['app.py'] = r'''#!/usr/bin/env python3
"""The panel. Listens on this computer only, and only reads from your miner."""
import http.server, json, secrets, sys, threading, webbrowser
from datetime import date
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common

TOKEN = secrets.token_hex(16)
LOCKS = {a: threading.Lock() for a in ('status', 'wins', 'address')}  # one of each at a time
CONFIG = common.load()

def page():
    c = CONFIG
    shown = {'name': c['name'],
             'login': 'ssh -i "%s" -p %d %s@%s' % (c['key'], c.get('port_ssh', 22), c['user'], c['host']) if c['mode'] == 'ssh' else ''}
    text = (HERE / 'index.html').read_text(encoding='utf-8')
    text = text.replace('__DASH__', (HERE / 'dash.html').read_text(encoding='utf-8'))
    return text.replace('__TOKEN__', TOKEN).replace('__CONFIG__', json.dumps(shown).replace('<', '\\u003c'))

class Handler(http.server.BaseHTTPRequestHandler):
    def reply(self, code, body, kind='application/json'):
        try:
            self.send_response(code)
            self.send_header('Content-Type', kind)
            self.send_header('Cache-Control', 'no-store')
            self.end_headers()
            self.wfile.write(body)
        except ConnectionError:
            pass  # the tab was closed or reloaded before the answer arrived

    def allowed_host(self):
        port = self.server.server_address[1]
        return self.headers.get('Host') in ('127.0.0.1:%d' % port, 'localhost:%d' % port)

    def do_GET(self):
        if not self.allowed_host():
            return self.reply(403, b'{}')
        if self.path != '/':
            return self.reply(404, b'{}')
        self.reply(200, page().encode(), 'text/html; charset=utf-8')

    def do_POST(self):
        action = self.path[len('/api/'):]
        if (not self.allowed_host() or self.headers.get('X-Token') != TOKEN
                or action not in ('status', 'wins', 'address', 'quit')):
            return self.reply(403, b'{}')
        if action == 'quit':
            self.reply(200, b'{"ok": true}')
            threading.Thread(target=self.server.shutdown).start()
            return
        with LOCKS[action]:
            result = common.ask_miner(CONFIG, action)
        self.reply(200, json.dumps(result).encode())

    def log_message(self, *args):
        pass

def main():
    if not CONFIG:
        sys.exit('Not set up yet. Run kallima-miner-ui.py first.')
    first = CONFIG.get('port', 8790)
    for port in range(first, first + 10):
        try:
            server = http.server.ThreadingHTTPServer(('127.0.0.1', port), Handler)
            break
        except OSError:
            continue
    else:
        sys.exit('No free port. Is the panel already open?')
    url = 'http://127.0.0.1:%d/' % server.server_address[1]
    print('Kallima Miner UI at %s  (Ctrl+C to close; your miner is not affected)' % url)
    if '--no-browser' not in sys.argv:
        threading.Timer(0.5, webbrowser.open, [url]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass

if __name__ == '__main__':
    main()
'''

FILES['index.html'] = r'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kallima Miner UI</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{height:100vh;overflow:hidden;background:#008080;font:14px/1.35 "SF Mono",Menlo,Consolas,monospace}
#wall{position:absolute;inset:0;background:linear-gradient(#0a8f8f,#006d6d 68%,#8a5a34 68%,#6d4425)}
#scene{position:absolute;left:50%;top:50%;width:1120px;height:880px;transform-origin:center}
.beige{background:linear-gradient(160deg,#e8e0c8,#c8bd9f 60%,#aea284)}
/* monitor */
.monitor{position:absolute;left:150px;top:10px;width:820px;height:550px;border-radius:26px;padding:30px 34px 56px;
 box-shadow:14px 14px 0 #9a8f73,16px 16px 0 #8b8065,30px 40px 50px #0007,inset 3px 3px 0 #fffb,inset -4px -4px 0 #0003}
.bezel{height:100%;background:#3b382f;border-radius:18px;padding:14px;box-shadow:inset 5px 5px 12px #000b,0 2px 0 #fff9}
.screen{position:relative;height:100%;border-radius:30px/24px;overflow:hidden;background:radial-gradient(ellipse at center,#0a2416,#010603 90%);
 color:#59ff9a;text-shadow:0 0 6px #59ff9a99;padding:18px 24px;display:flex;flex-direction:column}
.screen::after{content:"";position:absolute;inset:0;pointer-events:none;background:repeating-linear-gradient(#0000 0 2px,#0006 2px 4px),radial-gradient(ellipse at 30% 15%,#fff1,#0000 45%);box-shadow:inset 0 0 70px #000}
.head{display:flex;justify-content:space-between;color:#1f9d5c}
.big{font-size:38px;font-weight:700;letter-spacing:3px}.warn{color:#ffcc55}.bad{color:#ff7b6b}
.bar{white-space:pre;overflow:hidden;height:19px}
.grid{display:grid;grid-template-columns:1fr 1fr;column-gap:28px;margin:8px 0}
.grid div{display:flex;justify-content:space-between;border-bottom:1px dashed #1f8f5555}
#term{flex:1;overflow-y:auto;white-space:pre-wrap;word-break:break-all;border-top:1px solid #1f8f55;padding-top:6px;min-height:0}
.cur{animation:b 1s steps(1) infinite}@keyframes b{50%{opacity:0}}
.badge{position:absolute;left:52px;bottom:18px;font:italic 700 16px Georgia,serif;color:#6d654e}
.power{position:absolute;right:60px;bottom:18px;display:flex;gap:10px;align-items:center;color:#6d654e;font-size:11px}
.led{width:12px;height:12px;border-radius:50%;background:#666;box-shadow:inset 0 0 3px #000}
.led.on{background:#3ce06a;box-shadow:0 0 10px #3ce06a}.led.amber{background:#ffb52e;box-shadow:0 0 10px #ffb52e}
.neck{position:absolute;left:460px;top:560px;width:200px;height:34px;background:linear-gradient(#8b8065,#c8bd9f)}
.foot{position:absolute;left:390px;top:590px;width:340px;height:20px;border-radius:40px 40px 6px 6px;box-shadow:0 10px 14px #0006}
/* keyboard */
.kbd{position:absolute;left:40px;top:622px;width:850px;padding:14px 16px 18px;border-radius:14px;
 box-shadow:0 12px 0 #8b8065,0 24px 28px #0007,inset 2px 2px 0 #fffb}
.row{display:flex;gap:6px;margin-top:6px;justify-content:center}
button.key{font:700 13px "SF Mono",Menlo,monospace;height:34px;min-width:46px;padding:0 6px;border:0;border-radius:6px;cursor:pointer;color:#2b281f;
 background:linear-gradient(#fbf6e6,#ded5bb);box-shadow:0 5px 0 #8f856a,0 6px 3px #0005}
button.key:active,button.key.down{transform:translateY(4px);box-shadow:0 1px 0 #8f856a}
button.fn{flex:1;background:linear-gradient(#b9b3a2,#958e7b);font-size:11px;height:38px}
button.fn.go{background:linear-gradient(#9be08f,#5fb356)}button.fn.stop{background:linear-gradient(#ffac97,#e0654b)}
button:disabled{opacity:.5;cursor:default}
/* mouse */
.mat{position:absolute;left:915px;top:620px;width:196px;height:220px;border-radius:14px;background:linear-gradient(135deg,#27306b,#161b45);box-shadow:0 8px 14px #0006}
.mouse{position:absolute;left:54px;top:48px;width:90px;height:138px;border-radius:45px 45px 40px 40px;box-shadow:6px 10px 10px #0008,inset 2px 2px 0 #fffb,inset -4px -6px 8px #0003}
.mouse::before{content:"";position:absolute;left:44px;top:-48px;width:3px;height:50px;background:#d8d0b8;border-radius:3px}
.mb{position:absolute;top:8px;height:50px;width:37px;border:0;cursor:pointer;background:#0000;box-shadow:inset 0 0 0 1px #0004}
.mb:active{background:#0002}.ml{left:7px;border-radius:38px 4px 4px 4px}.mr{right:7px;border-radius:4px 38px 4px 4px}
@media (prefers-reduced-motion:reduce){.cur{animation:none}}

.monitor{background:linear-gradient(150deg,#f3ecd6,#d6ccae 45%,#b3a788)}
.tower{position:absolute;left:988px;top:262px;width:118px;height:336px;border-radius:10px;padding:16px 12px;box-shadow:inset 3px 3px 0 #fffb,inset -4px -4px 0 #0003}
.drive{height:24px;margin-bottom:10px;border-radius:3px;background:#bdb296;box-shadow:inset 0 2px 4px #0007;position:relative}
.drive::after{content:"";position:absolute;left:14px;right:14px;top:10px;height:4px;background:#2c2a24}
.hdd{width:9px;height:9px;border-radius:50%;background:#553;margin:14px auto}.hdd.on{background:#ff5a3c;box-shadow:0 0 9px #ff5a3c}
.vent{height:110px;margin-top:26px;background:repeating-linear-gradient(#0000 0 6px,#0004 6px 9px);border-radius:4px}
/* room */
#scene{width:1400px}
.monitor{left:340px}.neck{left:650px}.foot{left:580px}
.kbd{left:325px;width:860px;padding:12px 14px 16px}
.mat{left:1196px}
.tower{left:1215px}
.board{position:absolute;left:14px;top:14px;width:300px;height:556px;border:14px solid #6b4423;border-radius:6px;
 background:radial-gradient(#8a5a2b55 1px,#0000 1.6px) 0 0/7px 7px,radial-gradient(#e2b77a66 1px,#0000 1.6px) 3px 4px/11px 11px,#b98850;
 box-shadow:inset 0 0 18px #0006,6px 10px 18px #0007}
.card{position:absolute;box-shadow:3px 7px 9px #0006;color:#2a2a55}
.card::before{content:"";position:absolute;left:50%;top:-7px;width:15px;height:15px;margin-left:-7px;border-radius:50%;background:radial-gradient(circle at 35% 30%,#ff9b8f,#c22b1f 65%);box-shadow:2px 4px 4px #0007}
.cmds{left:14px;top:18px;width:244px;padding:18px 12px 10px;transform:rotate(-1.5deg);background:repeating-linear-gradient(#fdfbf2 0 19px,#cfe0f0 19px 20px)}
.cmds b{display:block;text-align:center;font:700 17px "Marker Felt","Comic Sans MS",cursive;margin-bottom:6px}
.cmds dl{display:grid;grid-template-columns:66px 1fr;font-size:11px;line-height:20px}.cmds dt{font-weight:700}
.note{width:124px;height:150px;top:376px;padding:18px 9px 8px;font:14px/1.25 "Bradley Hand","Marker Felt","Comic Sans MS",cursive;font-weight:700}
.note.y{left:8px;transform:rotate(-4deg);background:linear-gradient(175deg,#fff59a,#f7e45c)}
.note.p{left:140px;top:390px;transform:rotate(5deg);background:linear-gradient(175deg,#ffc2dd,#ff9fc8)}
.mug{position:absolute;left:118px;top:648px;width:142px;height:158px;border-radius:12px 12px 34px 34px;padding:30px 8px 0;text-align:center;color:#1c1c1c;
 font:400 21px/1.08 Impact,"Arial Narrow",sans-serif;letter-spacing:.5px;background:linear-gradient(90deg,#b9b9b4,#fffffb 32%,#eeeee8 68%,#9d9d98);box-shadow:0 16px 16px #0007}
.mug small{display:block;font-size:13px;margin:3px 0}
.mug::before{content:"";position:absolute;left:0;top:-13px;width:142px;height:28px;border-radius:50%;background:radial-gradient(#4a2a16 58%,#f4f4ef 61%)}
.mug::after{content:"";position:absolute;right:-36px;top:34px;width:38px;height:70px;border:13px solid #d9d9d3;border-left:0;border-radius:0 36px 36px 0}
.row{gap:4px;margin-top:5px}
button.key{flex:1 1 0;min-width:0;height:29px;padding:0;font-size:11px;white-space:nowrap;overflow:hidden}
button.mod{background:linear-gradient(#d3ccb8,#b7af99)}
button.fn{font-size:9px;height:29px}
.desk{position:absolute;left:0;top:590px;width:1400px;height:290px}
.desk .kbd{top:36px}.desk .mat{top:34px}
#intro{position:absolute;inset:0;background:#031008;padding:18px 26px 0;z-index:1}
.frame{position:relative;padding:12px 14px 8px}
.frame::before,.frame::after{content:"";position:absolute;width:30px;height:30px;border:2px solid currentColor}
.frame::before{left:0;top:0;border-width:2px 0 0 2px}.frame::after{right:0;bottom:0;border-width:0 2px 2px 0}
.hello{font-size:16px;font-weight:700}
#splash,#runner{font:14px/1.15 Menlo,"SF Mono",Consolas,monospace;white-space:pre;overflow:hidden}
.art{display:flex;align-items:center;justify-content:space-between;height:160px;margin:6px 0 2px}#splash{text-align:left}#mascot{width:176px;height:154px}#runner{display:block;width:100%;margin-top:8px}
#splash i{font-style:normal;opacity:.45}
.tag{text-align:center;font-size:14px;opacity:.8}
.blurb{margin-top:8px;font-size:14px}.blurb .dot{display:inline-block;width:10px;height:10px;border-radius:50%;background:currentColor}
.prompt{margin-top:10px;border:1px solid currentColor;border-radius:6px;padding:8px 12px;font-size:16px}
.t-neon #intro{background:#0a0420}
.off{margin-left:10px;width:26px;height:26px;border-radius:50%;border:0;cursor:pointer;color:#7a1f16;font:700 14px monospace;background:linear-gradient(#fbf6e6,#c9bfa3);box-shadow:0 3px 0 #8f856a}
#safe{position:fixed;inset:0;z-index:20;background:#000;color:#ffb52e;display:flex;align-items:center;justify-content:center;text-align:center;padding:30px;font:700 24px/1.8 "SF Mono",Menlo,monospace}
#safe[hidden],#intro[hidden]{display:none}
.cmds dl{line-height:17px}
/* theme switcher */
#themes{position:fixed;top:10px;right:10px;z-index:10;display:flex;gap:6px}
#themes button{font:700 12px "SF Mono",Menlo,monospace;padding:7px 12px;border:2px solid #0005;border-radius:6px;background:#e9e2cc;color:#222;cursor:pointer;opacity:.75}
#themes button.on{opacity:1;border-color:#fff}
/* NEON 84 */
.t-neon #wall{background:linear-gradient(#0000 67.6%,#ff3fd1 67.8%,#0000 68.2%),repeating-linear-gradient(90deg,#0000 0 78px,#ff3fd166 78px 80px),
 linear-gradient(#12002b,#3b0764 45%,#8b1a6b 67.8%,#0c0020 68%)}
.t-neon #wall::before{content:"";position:absolute;left:50%;top:4%;width:620px;height:620px;margin-left:-310px;border-radius:50%;
 background:linear-gradient(#ffe259,#ff7a59 45%,#ff2fa0 75%);-webkit-mask:repeating-linear-gradient(#000 0 26px,#0000 26px 33px);mask:repeating-linear-gradient(#000 0 26px,#0000 26px 33px);opacity:.8}
.t-neon .beige,.t-neon .monitor{background:#140a2e;border:2px solid #29f3ff}
.t-neon .screen{background:#0a0420;color:#7ffaff;text-shadow:0 0 8px #29f3ffaa;border-radius:8px}
.t-neon .head,.t-neon #term{color:#ff6ee0;border-color:#ff3fd1}
.t-neon .big{color:#ff6ee0;text-shadow:0 0 14px #ff3fd1}
.t-neon .bezel{background:#05010f}
.t-neon button.key{background:#1d0f45;color:#7ffaff;border:1px solid #29f3ff;box-shadow:0 4px 0 #0b6f78,0 0 10px #29f3ff66}
.t-neon button.fn{color:#ff9be8;border-color:#ff3fd1;box-shadow:0 4px 0 #7a1a66,0 0 10px #ff3fd166}
.t-neon .badge,.t-neon .power{color:#ff9be8}
.t-neon .board{border-color:#ff3fd1;background:#0c0424cc;box-shadow:0 0 22px #ff3fd188}
.t-neon .card{background:#12083a;color:#d9fdff;border:1px solid #29f3ff;box-shadow:0 0 12px #29f3ff66}
.t-neon .mug{background:linear-gradient(90deg,#2a0f5e,#7a2bd6 35%,#2a0f5e);color:#fff}.t-neon .mug::after{border-color:#5a1fa8}
.t-neon .mat{background:#0c0424;border:2px solid #ff3fd1}
/* WINDOWS 95 */
#modern{display:none;position:fixed;inset:0;overflow:hidden;background:#008080;color:#000;font:13px/1.45 Tahoma,Verdana,sans-serif;z-index:5;user-select:none}
.t-modern #modern{display:block}.t-modern #scene,.t-modern #wall{display:none}
#modern button,.win,.taskbar,#startMenu{font-family:inherit;background:#c0c0c0;color:#000;border:2px solid;border-color:#dfdfdf #000 #000 #dfdfdf;box-shadow:inset 1px 1px 0 #fff,inset -1px -1px 0 #808080}
#modern button{padding:5px 14px;cursor:pointer;font-size:13px}#modern button:active{border-color:#000 #fff #fff #000;box-shadow:inset 1px 1px 0 #808080}
#desktop{position:absolute;left:0;top:0;right:0;bottom:36px}
.pi{display:inline-block;width:16px;height:16px;flex:none}.pi.big{width:40px;height:40px}.pi svg{display:block;width:100%;height:100%;shape-rendering:crispEdges}
.icons{position:absolute;left:6px;top:8px;width:92px;display:flex;flex-direction:column;gap:8px;max-height:100%}
#modern .icon{background:none;border:0;box-shadow:none;color:#fff;padding:2px;display:flex;flex-direction:column;align-items:center;gap:3px;font-size:12px;line-height:1.2}
#modern .icon:focus span,#modern .icon:hover span{background:#000080;outline:1px dotted #fff}
.brand95{position:absolute;right:22px;bottom:14px;text-align:right;color:#fff9;font:italic 700 34px Georgia,serif}.brand95 b{color:#fff;margin-left:6px}.brand95 small{display:block;font:12px Tahoma,sans-serif}
.win{position:absolute;display:flex;flex-direction:column;padding:2px;min-width:240px}.win[hidden]{display:none}
.tb{display:flex;align-items:center;gap:3px;background:#808080;color:#dfdfdf;font-weight:700;padding:2px 2px 2px 4px;cursor:move;touch-action:none}
.win.active .tb{background:linear-gradient(90deg,#000080,#1084d0);color:#fff}.tb span{flex:1;margin-left:3px;white-space:nowrap;overflow:hidden}
#modern .tb button{width:18px;height:16px;padding:0;font:700 11px/11px Tahoma,sans-serif}
.wb{flex:1;min-height:0;overflow:auto;padding:12px 14px;display:flex;flex-direction:column}
.row1{display:flex;justify-content:space-between;gap:10px}
#mState{font-size:clamp(30px,4.4vw,58px);line-height:1.1;margin:8px 0 0;color:#000080}#mSub{min-height:20px;font-variant-numeric:tabular-nums}
.pill{font-weight:700;padding:1px 10px;background:#fff;border:1px solid;border-color:#808080 #fff #fff #808080}.pill.ok{color:#006400}.pill.warn{color:#8a5a00}.pill.bad{color:#a00000}
#mAdvice{margin-top:10px;padding:8px 10px;background:#ffffe1;border:1px solid #000;font-weight:700}
#mBar{display:flex;gap:2px;flex:0 0 26px;margin:12px 0;padding:3px;background:#fff;border:2px solid;border-color:#808080 #fff #fff #808080}#mBar i{flex:1;background:#000080;visibility:hidden}#mBar i.on{visibility:visible}
.btns{display:flex;gap:8px;flex-wrap:wrap}
.wb dl{display:grid;grid-template-columns:1fr auto;gap:3px 10px;align-content:start;flex:1;background:#fff;padding:8px 10px;border:2px solid;border-color:#808080 #fff #fff #808080}.wb dd{text-align:right;font-weight:700}
.graph{flex:1;min-height:60px;background:#000 repeating-linear-gradient(#0000 0 19px,#0a4d0a 19px 20px);border:2px solid;border-color:#808080 #fff #fff #808080}
.graph svg{display:block;width:100%;height:100%;background:repeating-linear-gradient(90deg,#0000 0 23px,#0a4d0a 23px 24px)}#mChart{fill:none;stroke:#3f3;stroke-width:2;vector-effect:non-scaling-stroke}
.cmdbox{flex:1;min-height:60px;display:flex;flex-direction:column;background:#000;color:#c0c0c0;font:12px/1.5 "Courier New",monospace;padding:8px;user-select:text}
#mTerm{flex:1;min-height:0;overflow:auto;white-space:pre-wrap;word-break:break-all;font:inherit}
.drives{flex:1;display:flex;flex-wrap:wrap;gap:16px;align-content:flex-start;background:#fff;padding:14px;border:2px solid;border-color:#808080 #fff #fff #808080}
.drive95{width:104px;display:flex;flex-direction:column;align-items:center;text-align:center;gap:3px;word-break:break-word}.drive95 small{color:#555}
.status95{margin-top:8px;padding:3px 8px;border:1px solid;border-color:#808080 #fff #fff #808080;font-size:12px}
.wb h3{font-size:30px;color:#000080;margin:2px 0 6px}.wb h3+p{margin-bottom:12px}
.taskbar{position:absolute;left:0;right:0;bottom:0;height:36px;display:flex;align-items:center;gap:5px;padding:0 4px;z-index:9000}
#modern #startBtn{display:flex;align-items:center;gap:5px;font-weight:700;padding:3px 9px}
#tasks{flex:1;display:flex;gap:4px;min-width:0;overflow:hidden}
#modern #tasks button{display:flex;align-items:center;gap:5px;flex:0 1 160px;min-width:0;white-space:nowrap;overflow:hidden;padding:3px 7px}
#modern #tasks button.on{border-color:#000 #fff #fff #000;box-shadow:inset 1px 1px 0 #808080;background:#dfdfdf;font-weight:700}
#tbClock{padding:4px 12px;border:1px solid;border-color:#808080 #fff #fff #808080}
#startMenu{position:absolute;left:2px;bottom:36px;display:flex;z-index:9001;padding:2px}#startMenu[hidden]{display:none}
.rail{writing-mode:vertical-rl;transform:rotate(180deg);background:linear-gradient(#1084d0,#000080);color:#fff;font:italic 700 20px Georgia,serif;padding:10px 4px}.rail b{margin-top:6px}
.items{display:flex;flex-direction:column;width:200px}
#modern #startMenu button{display:flex;align-items:center;gap:10px;border:0;box-shadow:none;text-align:left;padding:8px 12px}#modern #startMenu button:hover{background:#000080;color:#fff}
/* real 95 touches */
.menu{display:flex;padding:1px 2px;border-bottom:1px solid #808080}.m{position:relative}
#modern .menu button{border:0;box-shadow:none;padding:2px 8px}#modern .menu .m button:hover{background:#000080;color:#fff}
.dd{position:absolute;left:0;top:100%;z-index:20;display:flex;flex-direction:column;min-width:160px;background:#c0c0c0;border:2px solid;border-color:#dfdfdf #000 #000 #dfdfdf;box-shadow:2px 2px 0 #0006}.dd[hidden]{display:none}
#modern .dd button{text-align:left;padding:4px 18px}
.toolbar{display:flex;gap:2px;padding:4px;border-top:1px solid #fff;border-bottom:1px solid #808080}
#modern .toolbar button{display:flex;flex-direction:column;align-items:center;gap:2px;min-width:58px;padding:4px 6px;font-size:11px;border-color:#c0c0c0;box-shadow:none}
#modern .toolbar button:hover{border-color:#fff #808080 #808080 #fff}#modern .toolbar button:active{border-color:#808080 #fff #fff #808080}
.pi.mid{width:24px;height:24px}
.row2{display:flex;align-items:center;gap:14px}.row2 div{flex:1}.row2 #mState{font-size:28px;margin:0}
.sbar{display:flex;gap:3px;padding:2px;font-size:12px}.sbar span{flex:1;padding:2px 7px;white-space:nowrap;overflow:hidden;border:1px solid;border-color:#808080 #fff #fff #808080}
.tabs{display:flex;padding:8px 10px 0}#modern .tabs button{position:relative;padding:2px 14px;border:2px solid;border-color:#fff #404040 #c0c0c0 #fff;border-bottom:0;box-shadow:none}#modern .tabs button.on{padding:5px 14px 3px;margin-top:-3px;z-index:1;font-weight:700}.tabs{align-items:flex-end;flex-wrap:wrap}
.sheet{display:flex;gap:18px;align-items:flex-start}.sheet[hidden]{display:none}.sheet>div{flex:1;min-width:0}
.sheet h4{font-size:13px;padding-bottom:8px;margin-bottom:10px;border-bottom:1px solid #808080;box-shadow:0 1px 0 #fff}
#w-props dl{background:none;border:0;padding:0;flex:none;grid-template-columns:106px 1fr;gap:7px 10px}#w-props dt::after{content:":"}#w-props dd{text-align:left;font-weight:400}
#modern #propsOk{align-self:flex-end;min-width:76px;margin:0 10px 10px}
#w-props .wb{padding:18px 18px 12px;margin:-2px 10px 8px;border:2px solid;border-color:#fff #404040 #404040 #fff}
#dlg{position:absolute;left:50%;top:38%;width:360px;margin-left:-180px;z-index:8000;align-items:center}#dlg[hidden]{display:none}
#dlg .tb{align-self:stretch;cursor:default}
.dbody{display:flex;gap:14px;align-items:center;padding:16px 18px 10px}.xicon{flex:none;width:32px;height:32px;border-radius:50%;background:#d02020;color:#fff;font:700 22px/30px Arial;text-align:center}
#modern #dlgOk{min-width:80px;margin-bottom:12px;outline:1px dotted #000;outline-offset:-5px}
/* neon mouse */
.t-neon .mat{box-shadow:0 0 14px #ff3fd1aa,inset 0 0 22px #ff3fd133!important}
.t-neon .mouse{box-shadow:0 0 16px #29f3ffaa,inset 0 0 18px #29f3ff33}
.t-neon .mouse::before{background:#29f3ff;box-shadow:0 0 8px #29f3ff}
.t-neon .mb{box-shadow:inset 0 0 0 2px #ff3fd1,inset 0 0 10px #ff3fd166,0 0 8px #ff3fd188}
.t-neon .mb:active{background:#ff3fd166}
.t-neon .mouse::after{content:"";position:absolute;left:8px;right:8px;top:64px;bottom:12px;border-radius:6px 6px 30px 30px;pointer-events:none;
 border:2px solid #29f3ff;box-shadow:0 0 8px #29f3ff;
 background:linear-gradient(#ffe259,#ffe259) 50% 0/2px 100% no-repeat,repeating-linear-gradient(#0000 0 9px,#ff3fd1aa 9px 11px)}
/* theme buttons: the same corner in every look */
#themes{position:fixed;top:auto;right:5px;bottom:4px;left:auto;z-index:9500;display:flex;gap:4px}
#themes button{width:66px;height:27px;padding:0;font:700 11px Tahoma,Verdana,sans-serif;border:2px solid;border-color:#fff #404040 #404040 #fff;border-radius:0;background:#c0c0c0;color:#000;opacity:1;cursor:pointer}
#themes button.on{border-color:#404040 #fff #fff #404040;background:#fff}
#tbThemes{width:278px;flex:none}
/* start-up screen */
#boot{position:absolute;inset:0;z-index:9400;background:#000;color:#c0c0c0;cursor:pointer}#boot[hidden],#splash95[hidden]{display:none}
#bios{padding:28px;font:15px/1.7 "Courier New",monospace;white-space:pre-wrap}
#splash95{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;
 background:radial-gradient(60px 34px at 16% 24%,#fff 60%,#fff0),radial-gradient(90px 46px at 21% 26%,#fff 60%,#fff0),radial-gradient(70px 36px at 27% 25%,#fff 55%,#fff0),
  radial-gradient(80px 40px at 74% 17%,#fff 60%,#fff0),radial-gradient(110px 52px at 80% 20%,#fff 58%,#fff0),radial-gradient(130px 56px at 58% 78%,#fffc 58%,#fff0),
  radial-gradient(90px 44px at 66% 80%,#fffc 58%,#fff0),linear-gradient(#2a6fd6,#7fb8f2 60%,#cfe6fb)}
.logo95{display:flex;align-items:center;gap:18px;transform:translateY(-4%)}.logo95 .pi{width:110px;height:110px}
.logo95 h1{font:italic 900 76px/1 "Arial Black",Impact,sans-serif;color:#111;text-shadow:3px 3px 0 #fff}.logo95 b{font-weight:400;color:#c4261d;margin-left:10px}
.slide{position:absolute;left:0;right:0;bottom:0;height:20px;background:linear-gradient(90deg,#000080,#1084d0,#7fd0ff,#1084d0,#000080) 0 0/420px 100%;animation:slide95 1.1s linear infinite}
@keyframes slide95{to{background-position:420px 0}}
@media (prefers-reduced-motion:reduce){.slide{animation:none}}
/* task manager */
.meters{flex:1;min-height:0;display:flex;gap:8px}.meters fieldset{display:flex;flex-direction:column;align-items:center;gap:4px;padding:4px 8px 6px;border:1px solid #808080;box-shadow:1px 1px 0 #fff;min-width:74px}
.meters .wide{flex:1;align-items:stretch;min-width:0}.meters legend{padding:0 4px;font-size:12px}
.vbar{flex:1;width:40px;min-height:60px;position:relative;background:#000}
.vbar i{position:absolute;left:4px;right:4px;bottom:0;height:0;background:repeating-linear-gradient(#0000 0 2px,#3f3 2px 5px)}
.barlabel{display:block;margin-top:10px;color:#444}
/* side screen above the tower */
#mini{position:absolute;left:1180px;top:14px;width:208px;height:232px;text-align:center;display:flex;flex-direction:column}
#mini::after{content:"";position:absolute;left:50%;top:100%;width:30px;height:17px;margin-left:-15px}
#mini .body{flex:1;min-height:0;overflow:hidden;display:flex;flex-direction:column;padding:4px 9px 7px}
#miniState{font-size:20px;font-weight:700}
.mrow{display:flex;justify-content:space-between;gap:6px;font-size:12px;line-height:20px;white-space:nowrap;border-bottom:1px dashed #8886}
#mini small{display:block;margin-top:6px;font-size:10px;text-align:left}#mini b{font-variant-numeric:tabular-nums}
.pair{display:flex;justify-content:space-between;gap:6px}.pair>div{flex:1}.pair b{font-size:17px!important}
#meter{flex:1;min-height:0;position:relative;margin-top:2px;border:1px solid currentColor}#meter svg{position:absolute;left:0;top:0;width:100%;height:100%}
#meter polyline{fill:none;stroke:currentColor;stroke-width:2;vector-effect:non-scaling-stroke}
#miniFoot{font-size:11px;margin-top:5px;min-height:16px}
/* 80s: a small beige terminal */
.t-pc #mini{background:#0a1a0f;color:#59ff9a;border:10px solid #d6ccae;border-radius:14px;box-shadow:6px 8px 14px #0007,inset 0 0 26px #000;text-shadow:0 0 6px #59ff9a88;font-family:"SF Mono",Menlo,monospace}
.t-pc #miniTitle{font-size:11px;text-align:left;padding:3px 8px;border-bottom:1px solid #1f8f55}
.t-pc #mini::after{background:#8b8065;top:calc(100% + 9px)}

/* neon: arcade cabinet screen */
.t-neon #mini{background:#05010f;color:#7ffaff;border:3px solid #29f3ff;border-radius:14px 14px 8px 8px;box-shadow:0 0 18px #29f3ff88,inset 0 0 30px #000;text-shadow:0 0 8px #29f3ffaa;overflow:visible}
.t-neon #miniTitle{background:linear-gradient(#ffe259,#ff2fa0);color:#1a0433;text-shadow:none;font:italic 900 19px Impact,"Arial Black",sans-serif;letter-spacing:3px;padding:3px;border-radius:10px 10px 0 0}
.t-neon #mini::after{background:#140a2e;border:2px solid #29f3ff;border-top:0}
.t-neon #miniState{color:#ff6ee0;text-shadow:0 0 12px #ff3fd1;letter-spacing:2px}
.t-neon #mini.live #miniState{animation:blink 1.2s steps(1) infinite}@keyframes blink{60%{opacity:.35}}
.t-neon #mini small,.t-neon .mrow span{color:#ffe259}.t-neon #mini b{font-family:"Courier New",monospace}

@media (prefers-reduced-motion:reduce){.t-neon #mini.live #miniState{animation:none}}
#advice{font-weight:700;margin:2px 0}#advice.act{color:#ffcc55}#advice:not(.act){display:none}
#mAdvice{margin-top:8px;padding:7px 10px;background:#ffffe1;border:1px solid #000;font-weight:700}
.cmds{height:354px}.tips{margin-top:8px;padding-top:6px;border-top:2px dashed #2a2a5566;font-size:12px;line-height:19px}.tips p{margin-bottom:3px}
.t-neon .tips{border-color:#29f3ff88}
@media (max-height:760px){.icons{flex-wrap:wrap;height:100%;gap:2px}#modern .icon{font-size:11px}.pi.big{width:30px;height:30px}}
#bootart{display:flex;align-items:center;justify-content:flex-start;gap:40px;flex-wrap:wrap;padding:0 28px;color:#c0c0c0}#bootart[hidden]{display:none}
#bootlogo{font:clamp(9px,1.4vw,18px)/1.15 Menlo,"SF Mono",Consolas,monospace}
#clock{display:none}
.grid div[hidden]{display:none}
/* stats screen */
#statsScreen{position:absolute;inset:0;z-index:1;background:#04130a;padding:16px 24px;display:flex;flex-direction:column}
#statsScreen[hidden]{display:none}.t-neon #statsScreen{background:#0a0420}
.stats{flex:1;min-height:0;display:flex;flex-direction:column;gap:8px}
.tiles{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px}
.tile{border:1px solid currentColor;border-radius:4px;padding:6px 8px}.tile b{display:block;font-size:24px;line-height:1.2;white-space:nowrap}.tile small{display:block;font-size:11px;line-height:1.3}
.stats p{font-size:12px}
.plot{flex:1;min-height:50px;border:1px solid currentColor;border-radius:4px}.plot svg{display:block;width:100%;height:100%}
.plot polyline{fill:none;stroke:currentColor;stroke-width:2;vector-effect:non-scaling-stroke}
#w-stats .wb{background:#c0c0c0}#w-stats .tile{background:#fff;border:2px solid;border-color:#808080 #fff #fff #808080;border-radius:0}
#w-stats .tile b{color:#000080}#w-stats .plot{background:#000;color:#3f3;border-radius:0}
/* 95 windows: contents follow the window size */
.win .wb{container-type:inline-size}.win .wb>*{flex-shrink:0}
#w-miner #mState{font-size:clamp(26px,9cqi,62px)}#w-miner #mBar{margin:4px 0 0}#w-miner .barlabel{margin-top:14px}#mAdvice[hidden]{display:none}
.cols{flex:1 0 auto;display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:8px;align-items:stretch}
.cols fieldset{display:flex;flex-direction:column;border:1px solid #808080;box-shadow:1px 1px 0 #fff;padding:4px 6px 6px;min-width:0}.cols legend{padding:0 4px;font-size:12px}
.wb dd{white-space:nowrap}.wb dl.short{flex:0 0 auto;margin-bottom:10px}
#w-perf .meters{flex:1 0 130px}.graph{position:relative}.graph svg{position:absolute;left:0;top:0}
.graph polyline{fill:none;stroke:#3f3;stroke-width:2;vector-effect:non-scaling-stroke}
.facts{margin-top:8px;display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));column-gap:16px;background:#fff;padding:6px 10px;border:2px solid;border-color:#808080 #fff #fff #808080}
.facts div{display:flex;justify-content:space-between;gap:8px;white-space:nowrap}
#w-stats .stats{flex:1 0 auto}#w-stats .tiles{grid-template-columns:repeat(auto-fit,minmax(150px,1fr))}#w-stats .plot{flex:1 0 90px}
#w-list .cmdlist{flex:1 0 auto;background:#fff;border:2px solid;border-color:#808080 #fff #fff #808080;padding:4px}
#modern .cmdlist button{display:grid;grid-template-columns:96px 1fr;width:100%;text-align:left;background:none;border:0;box-shadow:none;padding:3px 8px}
#modern .cmdlist button:hover,#modern .cmdlist button:focus{background:#000080;color:#fff}
.plot,.graph,#meter{position:relative}
.plot svg,.graph svg,#meter svg{position:absolute;left:24px;top:0;width:calc(100% - 24px);height:100%}
.yhi,.ylo{position:absolute;left:0;width:21px;text-align:right;font-size:10px;line-height:12px}.yhi{top:1px}.ylo{bottom:1px}
.graph .yhi,.graph .ylo{color:#3f3}
/* resize handles: every edge and corner, with the old grip bottom right */
.rs{position:absolute;touch-action:none;z-index:5}
.rs.n,.rs.s{left:10px;right:10px;height:6px;cursor:ns-resize}.rs.e,.rs.w{top:10px;bottom:10px;width:6px;cursor:ew-resize}
.rs.n{top:-2px}.rs.s{bottom:-2px}.rs.e{right:-2px}.rs.w{left:-2px}
.rs.nw,.rs.ne,.rs.sw,.rs.se{width:12px;height:12px}.rs.nw{left:-2px;top:-2px;cursor:nwse-resize}.rs.ne{right:-2px;top:-2px;height:6px;cursor:nesw-resize}.rs.sw{left:-2px;bottom:-2px;cursor:nesw-resize}
.rs.se{right:1px;bottom:1px;width:13px;height:13px;cursor:nwse-resize;background:linear-gradient(135deg,#0000 45%,#808080 45% 55%,#fff 55% 63%,#0000 63% 70%,#808080 70% 80%,#fff 80% 88%,#0000 88%)}
.win.full .rs{display:none}
</style>
</head>
<body>
<div id="wall"></div>
<div id="safe" hidden><div>It is now safe to close this window.<br><small>Your miner is not affected.</small></div></div>
<div id="themes"><button data-theme="pc">80s DOS</button><button data-theme="modern">RETRO 95</button><button data-theme="neon">NEON 84</button><button data-theme="dash">MODERN</button></div>
<main id="modern"><div id="boot" hidden><pre id="bios"></pre><div id="bootart" hidden><pre id="bootlogo" role="img" aria-label="MOUSE"></pre><canvas id="bootmouse" width="176" height="154" role="img" aria-label="A mouse in a mining helmet"></canvas></div><div id="splash95" hidden><div class="logo95"><i class="pi" data-pi="mouse"></i><h1>MouseTech<b>95</b></h1></div><div class="slide"></div></div></div><div id="desktop"><div class="icons"><button class="icon" data-open-win="readme"><i class="pi big" data-pi="note"></i><span>Read Me</span></button><button class="icon" data-open-win="computer"><i class="pi big" data-pi="pc"></i><span>My Computer</span></button><button class="icon" data-open-win="miner"><i class="pi big" data-pi="pick"></i><span>Kallima Miner</span></button><button class="icon" data-open-win="wallet"><i class="pi big" data-pi="bag"></i><span>Wallet</span></button><button class="icon" data-open-win="perf"><i class="pi big" data-pi="chart"></i><span>Performance</span></button><button class="icon" data-open-win="stats"><i class="pi big" data-pi="chart"></i><span>Statistics</span></button><button class="icon" data-open-win="cmd"><i class="pi big" data-pi="term"></i><span>Command Prompt</span></button><button class="icon" data-open-win="list"><i class="pi big" data-pi="file"></i><span>Command List</span></button><button class="icon" data-cmd="guide"><i class="pi big" data-pi="help"></i><span>Guide</span></button><button class="icon" data-open-win="bin"><i class="pi big" data-pi="bin"></i><span>Recycle Bin</span></button></div><div class="brand95">MouseTech<b>95</b><small>Closing this window does not stop mining.</small></div><section class="win " id="w-readme" data-title="Read Me" data-icon="note" data-open="0" hidden><div class="tb"><i class="pi" data-pi="note"></i><span>Read Me</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="wb"><div class="drives" style="display:block"><p style="margin-bottom:8px">Type commands in the terminal, or click one, then press Enter.</p><p style="margin-bottom:8px">This panel only watches. Closing it changes nothing: your miner keeps going.</p><p style="margin-top:8px">Drag a window by its title bar. Drag an edge or corner to resize it. Double-click the title bar to fill the screen. View, then Tidy windows, puts everything back.</p></div></div></section><section class="win " id="w-miner" data-title="Kallima Miner" data-icon="pick" data-open="1" hidden><div class="tb"><i class="pi" data-pi="pick"></i><span>Kallima Miner</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="menu"><div class="m"><button class="mh">File</button><div class="dd" hidden><button data-cmd="status">Refresh</button><button data-cmd="shutdown">Shut Down...</button></div></div><div class="m"><button class="mh">Mining</button><div class="dd" hidden><button data-cmd="wins">Check wins</button></div></div><div class="m"><button class="mh">View</button><div class="dd" hidden><button data-open-win="props">Properties</button><button data-open-win="perf">Performance</button><button data-open-win="cmd">Command Prompt</button><button data-tidy>Tidy windows</button></div></div><div class="m"><button class="mh">Help</button><div class="dd" hidden><button data-open-win="list">Command List</button><button data-cmd="guide">Online guide</button></div></div></div><div class="toolbar"><button data-cmd="status"><i class="pi mid" data-pi="sync"></i>Refresh</button><button data-cmd="wins"><i class="pi mid" data-pi="bag"></i>Wins</button><button data-cmd="stats"><i class="pi mid" data-pi="chart"></i>Stats</button></div><div class="wb"><div class="row2"><i class="pi big" data-pi="pick"></i><div><h2 id="mState">Booting</h2><p id="mSub"></p></div><span class="pill" id="mPill">Connecting</span></div><small class="barlabel" id="mBarLabel">next update</small><div id="mBar" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div><p id="mAdvice" hidden></p></div><div class="sbar"><span id="mChecked">not checked yet</span><span>This panel only watches</span></div></section><section class="win " id="w-props" data-title="Properties" data-icon="gear" data-open="1" hidden><div class="tb"><i class="pi" data-pi="gear"></i><span>Properties</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="tabs" role="tablist"><button role="tab" data-tab="0" aria-selected="true" class="on">Miner</button><button role="tab" data-tab="1" aria-selected="false">Server</button><button role="tab" data-tab="2" aria-selected="false">Chain</button><button role="tab" data-tab="3" aria-selected="false">Wins</button></div><div class="wb"><div class="sheet" data-page="0"><i class="pi big" data-pi="pick"></i><div><h4>Kallima miner</h4><dl><dt>Node</dt><dd data-from="node"></dd><dt>Wallet</dt><dd data-from="wallet"></dd><dt>Miner</dt><dd data-from="miner"></dd><dt>Pool peer</dt><dd data-from="peer"></dd></dl></div></div><div class="sheet" data-page="1" hidden><i class="pi big" data-pi="pc"></i><div><h4>Rented server</h4><dl><dt>Server up</dt><dd data-from="uptime"></dd><dt>Processor</dt><dd data-from="load"></dd><dt>Memory</dt><dd data-from="memVal"></dd><dt>Disk used</dt><dd data-from="disk"></dd></dl></div></div><div class="sheet" data-page="2" hidden><i class="pi big" data-pi="globe"></i><div><h4>The chain</h4><dl><dt>Block</dt><dd data-from="height"></dd><dt>Block time</dt><dd data-from="blocktime"></dd><dt>Network speed</dt><dd data-from="mNet"></dd></dl></div></div><div class="sheet" data-page="3" hidden><i class="pi big" data-pi="bag"></i><div><h4>Your wins</h4><dl><dt>Wins</dt><dd data-from="wins"></dd><dt>Last find</dt><dd data-from="found"></dd><dt>Wins paid</dt><dd data-from="paid"></dd><dt>Wins waiting</dt><dd data-from="owed"></dd><dt>Balance</dt><dd data-from="balance"></dd></dl></div></div></div><button id="propsOk">OK</button></section><section class="win " id="w-perf" data-title="Performance" data-icon="chart" data-open="1" hidden><div class="tb"><i class="pi" data-pi="chart"></i><span>Performance</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="wb"><div class="meters"><fieldset><legend>Processor</legend><div class="vbar"><i id="cpuFill"></i></div><b id="cpuVal">-</b></fieldset><fieldset><legend>Memory</legend><div class="vbar"><i id="memFill"></i></div><b id="memVal">-</b></fieldset><fieldset class="wide"><legend>My speed, past hour</legend><div class="graph"><span class="yhi"></span><span class="ylo"></span><svg id="mChart" viewBox="0 0 300 60" preserveAspectRatio="none" role="img" aria-label="Your speed over the past hour"></svg></div></fieldset></div><div class="facts"><div><span>Network</span><b id="mNet">-</b></div><div><span>My speed</span><b id="mSpeed">-</b></div><div><span>Best 24h</span><b id="mBest">-</b></div><div><span>Win rate</span><b id="mRate">-</b></div><div><span>Win every</span><b id="mEvery">-</b></div></div></div></section><section class="win " id="w-stats" data-title="Statistics" data-icon="chart" data-open="1" hidden><div class="tb"><i class="pi" data-pi="chart"></i><span>Statistics</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="wb"><div class="stats" id="mStats"></div></div></section><section class="win " id="w-cmd" data-title="Command Prompt" data-icon="term" data-open="1" hidden><div class="tb"><i class="pi" data-pi="term"></i><span>Command Prompt</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="menu"><div class="m"><button class="mh">File</button><div class="dd" hidden><button data-cmd="cls">Clear screen</button></div></div><div class="m"><button class="mh">Edit</button><div class="dd" hidden><button data-cmd="login">Copy login</button><button data-cmd="address">Show address</button></div></div></div><div class="wb"><div class="cmdbox"><pre id="mTerm"></pre><div>C:\MOUSETECH&gt; <span id="mLine"></span><span class="cur">_</span></div></div></div></section><section class="win " id="w-list" data-title="Command List" data-icon="file" data-open="0" hidden><div class="tb"><i class="pi" data-pi="file"></i><span>Command List</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="wb"><div class="cmdlist" id="mList"></div><p class="status95">Type commands in the terminal, or click one, then press Enter.</p></div></section><section class="win " id="w-computer" data-title="My Computer" data-icon="pc" data-open="0" hidden><div class="tb"><i class="pi" data-pi="pc"></i><span>My Computer</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="wb"><div class="drives"><div class="drive95"><i class="pi big" data-pi="disk"></i><b>Server (C:)</b><small><span data-from="disk"></span> full</small></div><div class="drive95"><i class="pi big" data-pi="pick"></i><b>Miner</b><small><span data-from="miner"></span></small></div><div class="drive95"><i class="pi big" data-pi="bag"></i><b>Wallet</b><small><span data-from="wallet"></span></small></div><div class="drive95"><i class="pi big" data-pi="globe"></i><b>Node</b><small><span data-from="node"></span></small></div></div><p class="status95">Server up <span data-from="uptime"></span>.</p></div></section><section class="win " id="w-wallet" data-title="Wallet" data-icon="bag" data-open="0" hidden><div class="tb"><i class="pi" data-pi="bag"></i><span>Wallet</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="wb"><small>Balance</small><h3 data-from="balance"></h3><dl class="short"><dt>Wins</dt><dd data-from="wins"></dd><dt>Wins paid</dt><dd data-from="paid"></dd><dt>Wins waiting</dt><dd data-from="owed"></dd></dl><div class="btns"><button data-cmd="address">Show address</button><button data-cmd="wins">Check wins</button></div><p class="status95">Your recovery words are not stored in this panel.</p></div></section><section class="win " id="w-bin" data-title="Recycle Bin" data-icon="bin" data-open="0" hidden><div class="tb"><i class="pi" data-pi="bin"></i><span>Recycle Bin</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="wb"><div class="drives"></div><p class="status95">0 object(s)</p></div></section></div><div id="startMenu" hidden><div class="rail">MouseTech<b>95</b></div><div class="items"><button data-open-win="miner"><i class="pi" data-pi="pick"></i>Kallima Miner</button><button data-open-win="props"><i class="pi" data-pi="gear"></i>Properties</button><button data-cmd="stats"><i class="pi" data-pi="chart"></i>Statistics</button><button data-cmd="login"><i class="pi" data-pi="key"></i>Copy login</button><button data-cmd="address"><i class="pi" data-pi="bag"></i>Wallet address</button><button data-open-win="list"><i class="pi" data-pi="file"></i>Command List</button><button data-cmd="help"><i class="pi" data-pi="help"></i>Help</button><button data-tidy><i class="pi" data-pi="pc"></i>Tidy windows</button><button data-cmd="eco"><i class="pi" data-pi="gear"></i>Eco mode</button><button data-cmd="shutdown"><i class="pi" data-pi="off"></i>Shut Down...</button></div></div><div id="dlg" class="win active" role="alertdialog" aria-labelledby="dlgText" hidden><div class="tb"><span>Kallima Miner</span><button id="dlgX" aria-label="Close">x</button></div><div class="dbody"><i class="xicon">x</i><p id="dlgText"></p></div><button id="dlgOk">OK</button></div><nav class="taskbar"><button id="startBtn"><i class="pi" data-pi="mouse"></i>Start</button><span id="tasks"></span><span id="tbClock"></span><span id="tbThemes"></span></nav></main>
<div id="scene">
  <div id="mini">
    <div id="miniTitle">mining.exe</div>
    <div class="body">
      <div class="mrow"><span id="miniL1">network</span><b id="miniNet">-</b></div>
      <div class="mrow"><span id="miniL2">my speed</span><b id="miniSpeed">-</b></div>
      <div class="mrow"><span id="miniL3">best 24h</span><b id="miniBest">-</b></div>
      <div class="mrow"><span id="miniL4">win rate</span><b id="miniRate">-</b></div>
      <div class="mrow"><span id="miniL5">win every</span><b id="miniEvery">-</b></div>
      <small>my speed, past hour</small>
      <div id="meter"><span class="yhi"></span><span class="ylo"></span><svg viewBox="0 0 300 60" preserveAspectRatio="none" role="img" aria-label="Your speed over the past hour, highest and lowest marked on the left"></svg></div>
    </div>
  </div>
  <div class="neck"></div><div class="foot beige"></div>
  <div class="monitor beige">
    <div class="bezel"><div class="screen">
      <div id="intro">
        <div class="frame">
          <div class="hello">Welcome to MouseTech, <b id="who"></b></div>
          <div class="art"><pre id="splash" role="img" aria-label="MOUSE"></pre><canvas id="mascot" width="176" height="154" role="img" aria-label="A mouse in a mining helmet"></canvas></div>
          <div class="tag">mining console</div>
        </div>
        <p class="blurb">Watching your SYNTH miner. Type a command or type HELP.</p>
        <p class="blurb"><span class="dot"></span> Player 1: <b id="who2"></b></p>
        <div class="prompt">&gt; <span id="introline"></span><span class="cur">&#9608;</span></div>
        <canvas id="runner" width="660" height="54" aria-hidden="true"></canvas>
      </div>
      <div id="statsScreen" hidden>
        <div class="head"><span>STATS.EXE</span><span>ESC to go back</span></div>
        <div class="stats" id="statsBody"></div>
      </div>
      <div class="head"><span>MOUSETECH-DOS 3.3  (testnet)</span><span id="clock"></span></div>
      <div class="big" id="state">BOOTING</div>
      <div id="sub">dialling the server...</div>
      <div id="advice">checking...</div>
      <div class="bar" id="bar"></div>
      <div class="grid">
        <div><span>node</span><span id="node">-</span></div><div><span>block</span><span id="height">-</span></div>
        <div><span>wallet</span><span id="wallet">-</span></div><div><span>block time</span><span id="blocktime">-</span></div>
        <div><span>miner</span><span id="miner">-</span></div><div><span>wins</span><span id="wins">checking...</span></div>
        <div><span>pool peer</span><span id="peer">-</span></div><div><span>last find</span><span id="found">-</span></div>
        <div><span>server up</span><span id="uptime">-</span></div><div><span>wins paid</span><span id="paid">-</span></div>
        <div><span>processor</span><span id="load">-</span></div><div><span>wins waiting</span><span id="owed">-</span></div>
        <div><span>disk used</span><span id="disk">-</span></div><div><span>balance</span><span id="balance">-</span></div>
      </div>
      <span hidden><span id="speed">measuring...</span></span>
      <div id="term" aria-live="polite"></div>
      <div>C:\MOUSETECH&gt; <span id="line"></span><span class="cur">_</span></div>
    </div></div>
    <div class="badge">MouseTech 8086</div>
    <div class="power">TURBO <span class="led amber" id="busyled"></span> ONLINE <span class="led" id="led"></span><button class="off" id="off" title="Shut down" aria-label="Shut down">&#9211;</button></div>
  </div>
  <div class="board">
    <div class="card cmds"><b>COMMANDS</b><dl>
      <dt>HELP</dt><dd>list commands</dd><dt>STATUS</dt><dd>read the server</dd>
      <dt>WINS</dt><dd>blocks you won</dd><dt>STATS</dt><dd>odds and speed</dd>
      <dt>BALANCE</dt><dd>what you have</dd><dt>ADDRESS</dt><dd>your wallet address</dd>
      <dt>LOGIN</dt><dd>copy the SSH line</dd><dt>GUIDE</dt><dd>open their guide</dd><dt>CLS</dt><dd>clear the screen</dd><dt>SHUTDOWN</dt><dd>close this panel</dd><dt>THEME</dt><dd>change the look</dd><dt>ECO</dt><dd>save miner CPU</dd>
    </dl><div class="tips"><p>Type commands in the terminal, or click one, then press Enter.</p></div></div>
    <div class="card note y">This panel only watches. Closing it changes nothing: your miner keeps going.</div>
    <div class="card note p">Never type recovery words or invite words into this thing.</div>
  </div>
  <div class="tower beige" id="tower"><div class="drive"></div><div class="drive"></div><div class="drive"></div><div class="hdd" id="hdd"></div><div class="vent"></div></div>
  <div class="mug">STAY CALM<small>AND</small>KEEP<br>MINING</div>
  <div class="desk">
  <div class="kbd beige">
    <div id="keys"></div>
  </div>
  <div class="mat"><div class="mouse beige" id="mouse">
    <button class="mb ml" id="ml" title="Left click: refresh" aria-label="Refresh"></button>
    <button class="mb mr" id="mr" title="Right click: help" aria-label="Help"></button>
  </div></div>
  </div>
</div>
<script>
const TOKEN='__TOKEN__', $=id=>document.getElementById(id), set=(id,v)=>$(id).textContent=v;
const CFG=__CONFIG__;
const LOGIN=CFG.login;
let booting=true, pausedNow=false, readAt=0, prev=null, mining=false, reading=false, working=false, typed='';
const api=async a=>{const r=await fetch('/api/'+a,{method:'POST',headers:{'X-Token':TOKEN}});
  if(r.status===403){let last=0;try{last=+sessionStorage.getItem('rig-reload')}catch(e){}
    if(Date.now()-last>30000){try{sessionStorage.setItem('rig-reload',Date.now())}catch(e){}location.reload()}
    return{error:'this page is out of date, reload it'}}
  return r.json()};
const wait=ms=>new Promise(r=>setTimeout(r,ms));
function say(text){const t=$('term');t.textContent+=text+'\n';t.scrollTop=t.scrollHeight}
function state(text,cls,sub){set('state',text);$('state').className='big '+cls;set('sub',sub)}
// one plain sentence on what is wrong and what to do about it
let tries={job:'',n:0,since:0};
function diagnose(s){
  if(!s)return[1,'The panel has stopped. Open Kallima Miner UI again.'];
  if(/out of date/.test(s.error))return[1,'Reload this page.'];
  if(s.error)return[1,'Cannot read your miner. Check it is switched on and you are online, then run setup again.'];
  const msg=s.mining||'',y=s.sync;
  if(!s.node||!s.wallet)return[1,(!s.node?'Node':'Wallet')+' is not running. Start it on your miner, as in the quickstart.'];
  if(!y)return[1,'The wallet is not answering. Wait 2 minutes, then check it on your miner.'];
  if(!y.approved_peer_connected)return[1,'No link to the pool peer. Wait 10 minutes, then ask whoever invited you.'];
  if(!y.synchronized&&y.head_age_seconds>900)return[0,'Catching up with the chain. Nothing to do, just wait.'];
  if(!s.miner)return[1,'The miner is not running. Start it on your miner, as in the quickstart.'];
  if(/refused|expired|identity|withdrawn/i.test(msg))return[1,'The pool is refusing your miner. Ask whoever invited you, and do not ask for new words yet.'];
  if(/disconnected|connecting/i.test(msg))return[1,'Reconnecting to the pool. Wait 5 minutes, then ask whoever invited you.'];
  const m=msg.match(/^Hashing (\S+) (\d+)/);
  if(m){if(tries.job!==m[1]||tries.n!==+m[2])tries={job:m[1],n:+m[2],since:Date.now()};
    else if(Date.now()-tries.since>180000)return[1,'Attempts are not moving. Restart the miner on your miner machine.']}
  if(y.head_age_seconds>3600)return[1,'No new block for over an hour. The chain may have stalled.'];
  if(s.disk>85)return[1,'The disk on your miner is nearly full.'];
  return[0,'All good. Nothing to do.']}
function advise(s){const[bad,text]=diagnose(s);set('advice',(bad?'DO THIS: ':'')+text);$('advice').className=bad?'act':''}
async function refresh(){
  if(reading)return; reading=true; $('busyled').className='led amber';
  try{
    const s=await api('status');advise(s);
    if(s.error){state('NO SIGNAL','bad',s.error);$('led').className='led';mining=false;return}
    $('led').className='led on';readAt=Date.now();
    const m=(s.mining||'').match(/^Hashing (\S+) (\d+)/);
    // between jobs the miner is healthy, just waiting for the next block
    const between=!!(s.miner&&/^(Waiting for fresh work|Frozen|Work received|Round finished|Proof recorded)/.test(s.mining||''));
    mining=!!(s.miner&&m)||between;pausedNow=s.paused;
    if(s.paused)state('PAUSED','warn','paused on the miner');
    else if(between&&!m)state('MINING','','between blocks, waiting for new work');
    else if(mining)state('MINING','','job '+m[1]+', '+Number(m[2]).toLocaleString()+' attempts');
    else if(s.miner)state('WAITING','warn',s.mining||'miner is starting');
    else state('NOT MINING','bad','start the miner on your miner machine');
    const y=s.sync;net=s.net||null;
    if(s.history&&s.history.length){const now=Date.now(),hist=s.history.map(([ago,r])=>[now-ago*1000,r]);recorded=true;
      samples=samples.filter(p=>p[0]<hist[0][0]-60000).concat(hist)}
    set('blocktime',net?span(net.block_seconds):'-');set('load',s.cpu!==undefined?s.cpu+'%':'-');
    set('node',s.node?'running':'STOPPED');
    set('wallet',!s.wallet?'STOPPED':y&&y.synchronized?'synced':'syncing');
    set('miner',s.miner?'running':'stopped');
    set('peer',y&&y.approved_peer_connected?'connected':'not connected');
    set('height',y?y.height.toLocaleString():'-');
    findAge=typeof s.found==='number'?s.found:null;if(typeof s.found_at==='number')findStamp=s.found_at;set('found',typeof s.found==='number'?span(s.found)+' ago':'-');
    if(s.balance)set('balance',(s.balance.confirmed_unspent_zat/1e8).toFixed(4)+' SYNTH');
    set('disk',s.disk+'%');
    for(const k of ['cpu','mem'])if(s[k]!==undefined){$(k+'Fill').style.height=s[k]+'%';set(k+'Val',s[k]+'%')}
    set('uptime',Math.floor(s.uptime/86400)+'d '+Math.floor(s.uptime%86400/3600)+'h');
    if(m){const n={job:m[1],n:+m[2],t:Date.now()};
      const age=(s.mining.match(/updated (\d+) s ago/)||[0,0])[1];n.t-=age*1000;
      if(prev&&prev.job===n.job&&n.n>prev.n&&n.t>prev.t){const r=(n.n-prev.n)*1000/(n.t-prev.t);set('speed',Math.round(r)+' / sec');live=r;liveAt=n.t;sample(n.t,r)}
      prev=n}
  }catch(e){
    mining=false;$('led').className='led';
    if(e instanceof TypeError&&/fetch|load failed|network/i.test(e.message)){advise(null);state('NO SIGNAL','bad','the local app is not running')}
    else{console.error(e);state('PAGE ERROR','bad',String(e.message));set('advice','DO THIS: Reload the page. Still the same? Screenshot it for whoever shared this. Your miner is not affected.');$('advice').className='act'}}
  finally{reading=false;if(!working)$('busyled').className='led'}
}
async function job(intro,fn){
  if(working){say('still busy, hang on...');return}
  working=true;$('busyled').className='led amber';document.querySelectorAll('.fn').forEach(b=>b.disabled=true);say(intro);
  try{await fn()}catch(e){say('that did not work. is the app still running?')}
  finally{working=false;$('busyled').className='led';document.querySelectorAll('.fn').forEach(b=>b.disabled=false)}
}
const need=r=>{if(r.error)throw new Error(r.error);return r};
let net=null,won=null,samples=[],findAge=null,findStamp=null; // seconds since the miner's last find, and the miner's own time for it
try{samples=(JSON.parse(localStorage.getItem('rig-samples'))||[]).filter(p=>Date.now()-p[0]<864e5)}catch(e){}
let live=0,liveAt=0; // the latest reading, for 'my speed'
let recorded=false; // true once the miner's own recorder is answering
function sample(t,r){if(recorded)return;samples.push([t,Math.round(r*10)/10]);if(samples.length>4400)samples.shift();/* a full day at one every 20s */try{localStorage.setItem('rig-samples',JSON.stringify(samples))}catch(e){}}
function winsNow(w){won=w;set('wins',String(w.n));const g=figures().groups;set('paid',String(g.paid||0));set('owed',String(g['waiting to be paid']||0))}
const NAMES={paid:'paid',reserved:'waiting to be paid','mature-unreserved':'waiting to be paid','held-predecessor-attribution':'held','awaiting-local-inclusion-check':'being checked'};
const span=sec=>sec<90?Math.round(sec)+' sec':sec<5400?Math.round(sec/60)+' min':sec<172800?Math.round(sec/3600)+' hours':Math.round(sec/86400)+' days';
const tile=(label,value,line)=>'<div class="tile"><small>'+label+'</small><b>'+value+'</b><small>'+line+'</small></div>';
// one plain sentence under each number; anything not known yet shows as a dash
// best and worst 10 minutes of the last 24 hours: single readings jump about too much to mean anything
function extremes(){const now=Date.now(),blocks={};
  for(const[t,r]of samples)if(now-t<864e5)(blocks[Math.floor(t/6e5)]||=[]).push(r);
  const all=Object.values(blocks),means=all.filter(b=>b.length>=5).map(b=>b.reduce((a,v)=>a+v,0)/b.length);
  return{best:means.length?Math.round(Math.max(...means)):0,worst:means.length?Math.round(Math.min(...means)):0,recorded:all.length*10}}
function figures(){
  const now=Date.now(),hour=samples.filter(p=>now-p[0]<36e5),avg=hour.length?hour.reduce((a,p)=>a+p[1],0)/hour.length:0;
  const speed=avg&&mining?avg:0,total=net&&Number(net.speed),every=net&&Number(net.block_seconds),share=speed&&total?Math.min(1,speed/total):0;
  const groups={};if(won)for(const[k,v]of Object.entries(won.states||{})){const n=NAMES[k]||'other';groups[n]=(groups[n]||0)+Number(v)}
  // the newest reading for display; the hour's average above still drives the odds, which would jump about otherwise
  const last=samples[samples.length-1],current=!mining?0:now-liveAt<18e4?live:last&&now-last[0]<18e4?last[1]:0;
  return{now,speed,current,total,every,share,groups}}
// a break in the line is time the panel was not open
// never zoom closer than 4/sec, or ordinary wobble looks like cliffs
function bounds(points){if(!points.length)return null;let lo=Math.floor(Math.min(...points.map(p=>p[1]))),hi=Math.ceil(Math.max(...points.map(p=>p[1])));
  while(hi-lo<4){hi++;if(hi-lo<4&&lo>0)lo--}return[lo,hi]}
const axis=y=>'<span class="yhi">'+(y?y[1]:'')+'</span><span class="ylo">'+(y?y[0]:'')+'</span>';
function plot(points,first,wide,y){const runs=[[]];let last=0;
  for(const[t,r]of points){if(last&&t-last>18e4)runs.push([]);runs[runs.length-1].push(((t-first)/wide*300).toFixed(1)+','+(58-(r-y[0])/(y[1]-y[0])*56).toFixed(1));last=t}
  return runs.map(l=>'<polyline points="'+l.join(' ')+'"/>').join('')}
function drawStats(){
  const{now,current,total,every,share,groups}=figures();
  const waiting=(groups['waiting to be paid']||0),rest=Object.entries(groups).filter(([k])=>k!=='paid'&&k!=='waiting to be paid').map(([k,v])=>v+' '+k);
  const y=bounds(samples),first=samples.length?samples[0][0]:now,wide=Math.max(1,(samples.length?samples[samples.length-1][0]:now)-first);
  const lines=plot(samples,first,wide,y);
  const x=extremes(),kept=x.recorded<60?x.recorded+' min':Math.round(x.recorded/60)+' hours';
  const range=x.best?'Last 24 hours: best '+x.best+'/sec, worst '+x.worst+'/sec (10 minute averages, '+kept+' recorded).':'Best and worst: needs a few minutes of readings first.';
  const html='<div class="tiles">'
    +tile('YOUR SPEED',current?Math.round(current)+'/sec':'-','right now. The limit is 60.')
    +tile('A BLOCK ABOUT EVERY',share&&every?span(every/share):'-','on average. It is luck, so often sooner or later.')
    +tile('YOUR SHARE',share?(share*100).toFixed(1)+'%':'-','of all the mining on the network.')
    +tile('PAID',won?(groups.paid||0):'-','wins already in your wallet.')
    +tile('WAITING',won?waiting:'-',rest.length?'wins to come. Also '+rest.join(', ')+'.':'wins still to be paid.')
    +tile('NETWORK',total?Math.round(total)+'/sec':'-',every?'everyone together. A block every '+span(every)+'.':'everyone together.')
    +'</div><p>'+range+'</p><p>'+(samples.length>1?'Your speed since '+new Date(first).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})+(recorded?', recorded on your miner.':', while this panel was open.'):'Speed chart: collecting readings, give it a minute.')+'</p>'
    +'<div class="plot">'+axis(y)+'<svg viewBox="0 0 300 60" preserveAspectRatio="none" role="img" aria-label="Your mining speed over time">'+lines+'</svg></div>';
  for(const id of['statsBody','mStats'])if($(id).dataset.was!==html){$(id).dataset.was=html;$(id).innerHTML=html}}
setInterval(drawStats,1000);
const showStats=on=>{$('statsScreen').hidden=!on;if(on)drawStats()};
let eco=false,ecoAsk=false;try{eco=!!localStorage.getItem('rig-eco')}catch(e){}
let timer=0,turn=0,nextAt=0;
function schedule(){clearTimeout(timer);const mine=++turn;nextAt=Date.now()+(eco?60000:20000);timer=setTimeout(async()=>{await refresh();if(mine===turn)schedule()},eco?60000:20000)}
function setEco(on){eco=on;ecoAsk=false;try{localStorage.setItem('rig-eco',on?'1':'')}catch(e){}schedule()}
const CMDS={
  help:()=>say('STATUS  STATS  WINS  BALANCE  ADDRESS\nLOGIN  GUIDE  THEME  ECO  CLS  SHUTDOWN\nType commands in the terminal, or click one, then press Enter.'),
  stats:()=>{drawStats();if(theme==='modern'){openWin('stats');say('statistics window opened.')}else showStats(true)},
  status:()=>job('reading the server...',async()=>{await refresh();say('done.')}),
  balance:()=>job('counting the pennies...',async()=>{await refresh();say('balance: '+$('balance').textContent)}),
  wins:()=>job('asking the pool...',async()=>{const r=need(await api('wins'));if(!r.wins)return say('could not check, try later.');winsNow({n:r.wins.recorded_awards,states:r.wins.states});say(r.wins.recorded_awards?'WINS: '+r.wins.recorded_awards+'  '+JSON.stringify(r.wins.states):'no wins yet. keep digging.')}),
  address:()=>job('fetching your address...',async()=>{const r=need(await api('address'));if(!r.address)return say('could not read it, try later.');const t=$('term'),before=t.textContent;say(r.address+'\n(private. hides in 60 seconds)');setTimeout(()=>{t.textContent=t.textContent.replace(r.address,'[address hidden]')},60000)}),
  login:()=>{if(!LOGIN)return say('your miner is on this computer, no login needed.');say('in Terminal:\n'+LOGIN);navigator.clipboard&&navigator.clipboard.writeText(LOGIN).then(()=>say('(copied)'),()=>{})},
  guide:()=>{window.open('https://synthetics.money/docs/mining/kallima','_blank','noopener')},
  eco:()=>{ecoAsk=true;say(eco?'Turn eco mode off and check every 20 seconds again?\nPress ENTER to confirm.':'Enter eco mode to save CPU on your miner?\nPress ENTER to confirm.')},
  cls:()=>set('term',''),
  theme:()=>{const next=THEMES[(THEMES.indexOf(theme)+1)%THEMES.length];setTheme(next);say('look: '+{pc:'80s DOS',modern:'RETRO 95',neon:'NEON 84',dash:'MODERN'}[next])},
  shutdown:()=>job('shutting down...',async()=>{need(await api('quit'));await wait(600);$('safe').hidden=false;mining=false;window.close()})
};
const past=[];let at=0,typing=0;
async function autotype(word){const mine=++typing;typed='';set('line','');
  for(const ch of word.toUpperCase()){if(mine!==typing)return;const cap=caps[ch];if(cap){cap.classList.add('down');setTimeout(()=>cap.classList.remove('down'),90)}
    typed+=ch;set('line',typed);await wait(70)}
  if(mine===typing)say('press ENTER to run '+word.toUpperCase())}
function recall(step){at=Math.max(0,Math.min(past.length,at+step));typed=past[at]||'';set('line',typed)}
function complete(){const m=Object.keys(CMDS).filter(c=>c.startsWith(typed.toLowerCase()));
  if(m.length===1){typed=m[0].toUpperCase();set('line',typed)}else if(typed&&m.length)say(m.join('  ').toUpperCase())}
function press(k){
  typing++;
  if(!$('statsScreen').hidden){if(k==='ESC'||k==='ENTER'){typed='';set('line','');showStats(false)}return}
  if(k==='ENTER'){const c=typed.trim().toLowerCase();if(c)past.push(typed);at=past.length;typed='';set('line','');if(!c){if(ecoAsk){setEco(!eco);say(eco?'ECO MODE ON. Checking every 60 seconds. Type ECO to turn it off.':'ECO MODE OFF. Checking every 20 seconds again.')}return}if(c!=='eco')ecoAsk=false;say('> '+c.toUpperCase());Object.hasOwn(CMDS,c)?CMDS[c]():say('Bad command or file name. Type HELP.');return}
  if(k==='BKSP')typed=typed.slice(0,-1);else if(k==='ESC')typed='';else if(typed.length<24)typed+=k==='SPACE'?' ':k;
  set('line',typed);
}
const caps={};
function key(parent,label,fn,cls,units){const b=document.createElement('button');b.className='key '+(cls||'');b.textContent=label;b.style.flexGrow=units||1;
  b.onclick=()=>{b.blur();fn()};parent.appendChild(b);return b}
const newRow=()=>{const r=document.createElement('div');r.className='row';$('keys').appendChild(r);return r};
const fnKeys=newRow();
caps.ESC=key(fnKeys,'Esc',()=>press('ESC'),'mod');
[['HELP','help'],['STATUS','status'],['STATS','stats'],['WINS','wins'],['BALANCE','balance'],['ADDRESS','address'],['LOGIN','login'],['GUIDE','guide'],['THEME','theme'],['CLS','cls']]
  .forEach(([l,c,x])=>{const b=key(fnKeys,l,()=>autotype(c),'fn '+(x||''));b.title=c.toUpperCase()});
// [label, key it sends, width in units]; no key sent means it is only there for looks
const L=t=>[...t].map(c=>[c,c]);
[[...L('`1234567890-='),['Backspace','BKSP',2]],
 [['Tab','TAB',1.5],...L('QWERTYUIOP[]'),['\\','\\',1.5]],
 [['Caps','',1.75],...L("ASDFGHJKL;'"),['Enter','ENTER',2.25]],
 [['Shift','',2.25],...L('ZXCVBNM,./'),['Shift','',2.75]],
 [['Ctrl','',1.25],['Win','',1.25],['Alt','',1.25],['','SPACE',6.25],['Alt','',1.25],['\u2190',''],['\u2191','UP'],['\u2193','DOWN'],['\u2192','']]
].forEach(spec=>{const r=newRow();spec.forEach(([label,k,u])=>{
  const b=key(r,label,()=>{if(k==='TAB')complete();else if(k==='UP'||k==='DOWN')recall(k==='UP'?-1:1);else if(k)press(k)},label.length===1&&k?'':'mod',u);
  if(k)caps[k]=b})});
const MAP={Enter:'ENTER',Backspace:'BKSP',Escape:'ESC',' ':'SPACE'};
function endIntro(){booting=false;$('intro').hidden=true}
// welcome screen: ASCII art prints from the top down, then a mouse scurries across
const BIG=String.raw`
███╗   ███╗ ██████╗ ██╗   ██╗███████╗███████╗
████╗ ████║██╔═══██╗██║   ██║██╔════╝██╔════╝
██╔████╔██║██║   ██║██║   ██║███████╗█████╗
██║╚██╔╝██║██║   ██║██║   ██║╚════██║██╔══╝
██║ ╚═╝ ██║╚██████╔╝╚██████╔╝███████║███████╗
╚═╝     ╚═╝ ╚═════╝  ╚═════╝ ╚══════╝╚══════╝`.slice(1).split('\n');
const MASCOT=['.....YYYYYY.....','.GG.YYYYYYYY.GG.','GPPGYYYWWYYYGPPG','GPPGYYYWWYYYGPPG','GPPYYYYYYYYYYPPG','.GGGGGGGGGGGGGG.','..GGGGGGGGGGGG..',
  '..GGKKGGGGKKGG..','..GGKKGGGGKKGG..','.WGGGGGGGGGGGGW.','..WWGGGPPGGGWW..','.W..GGGPPGGG..W.','.....GGWWGG.....','......GGGG......'];
const RUNNER=[['.........GG...','........GPPG..','..GGGGGGGGGGG.','.GGGGGGGGGGKGG','PGGGGGGGGGGGGP','P.GGGGGGGGGG..','P..P.....P....','PPP.......P...'],
              ['.........GG...','........GPPG..','..GGGGGGGGGGG.','.GGGGGGGGGGKGG','PGGGGGGGGGGGGP','P.GGGGGGGGGG..','P....P..P.....','PPP...........']];
const PAINT={G:'#b9b9c6',P:'#ff9fb8',Y:'#ffd23f',W:'#fff6d0',K:'#111111'};
// DOS and neon draw the mouse as lines: only the edges of each shape, plus the eyes
function sprite(pen,rows,x,y,size,only){
  const neon=theme==='neon',at=(r,i)=>(rows[r]||'')[i]||'.',t=Math.max(2,Math.round(size/4));
  rows.forEach((row,r)=>{if(only!==undefined&&r!==only)return;[...row].forEach((c,i)=>{if(c==='.')return;
    const ink=neon?(c==='Y'?'#ffe259':c==='P'?'#ff3fd1':'#29f3ff'):theme==='modern'?'#c0c0c0':'#59ff9a',px=x+i*size,py=y+r*size;
    pen.fillStyle=ink;pen.shadowColor=ink;pen.shadowBlur=neon?10:theme==='modern'?0:4;
    if(c==='K'){pen.fillRect(px,py,size,size);return}
    const edge=(rr,ii)=>at(rr,ii)!==c;
    if(edge(r-1,i))pen.fillRect(px,py,size,t);if(edge(r+1,i))pen.fillRect(px,py+size-t,size,t);
    if(edge(r,i-1))pen.fillRect(px,py,t,size);if(edge(r,i+1))pen.fillRect(px+size-t,py,t,size)})})}
const INK={pc:'#14603a',neon:'#ff3fd1'};
async function drawSplash(){const pen=$('mascot').getContext('2d'),out=[];
  for(let r=0;r<MASCOT.length&&booting;r++){
    if(r<BIG.length){out.push(BIG[r]);set('splash',out.join('\n'))}
    sprite(pen,MASCOT,0,0,11,r);await wait(80)}}
async function scurry(){const pen=$('runner').getContext('2d');
  for(let x=-84,f=0;x<660&&booting;x+=7,f++){pen.clearRect(0,0,660,54);
    pen.fillStyle=INK[theme];for(let d=1;d<5;d++)pen.fillRect(x-d*16,44,6,3);
    sprite(pen,RUNNER[(f>>1)%2],x,4,6);await wait(17)}
  pen.clearRect(0,0,660,54)}
async function intro(){await wait(300);await drawSplash();await wait(500);const cmd='RUN MINING.EXE';
  for(let i=1;i<=cmd.length&&booting;i++){set('introline',cmd.slice(0,i));const cap=caps[cmd[i-1]];if(cap){cap.classList.add('down');setTimeout(()=>cap.classList.remove('down'),90)}await wait(80)}
  await wait(250);await scurry();await wait(300);endIntro()}
$('intro').onclick=endIntro;
addEventListener('keydown',e=>{if(e.metaKey||e.ctrlKey||e.altKey||theme==='dash')return;if(booting){e.preventDefault();endIntro();return}
  if(e.key==='ArrowUp'||e.key==='ArrowDown'){e.preventDefault();caps[e.key==='ArrowUp'?'UP':'DOWN'].click();return}
  if(e.key==='Tab'&&typed){e.preventDefault();complete();return}
  const k=MAP[e.key]||e.key.toUpperCase();if(!Object.hasOwn(caps,k))return;
  e.preventDefault();caps[k].classList.add('down');setTimeout(()=>caps[k].classList.remove('down'),90);press(k)});
$('off').onclick=()=>autotype('shutdown');
$('ml').onclick=()=>CMDS.status();
$('mr').onclick=()=>CMDS.help();
$('mr').oncontextmenu=e=>{e.preventDefault();CMDS.help()};
function fit(){$('scene').style.transform='translate(-50%,calc(-50% - 17px)) scale('+Math.min(innerWidth/1420,(innerHeight-36)/890)+')'}
addEventListener('resize',fit);fit();
// thickness: a stack of darker shadows under each object
function extrude(el,depth,hue,sat,light){const layers=[];for(let z=1;z<=depth;z++)layers.push(Math.round(z*.5)+'px '+z+'px 0 hsl('+hue+' '+sat+'% '+Math.round(light-z/depth*16)+'%)');
  layers.push((depth/2+6)+'px '+(depth+16)+'px 26px #0007');el.style.boxShadow='inset 3px 3px 0 #fff9,'+layers.join(',')}
setInterval(()=>{const every=eco?60:20,left=Math.max(0,Math.ceil((nextAt-Date.now())/1000)),busy=reading||!left;
  const n=busy?30:Math.max(0,Math.min(30,Math.round((every-left)/every*30)));
  set('bar','['+'\u2588'.repeat(n)+'\u2591'.repeat(30-n)+'] '+(busy?'checking...':(eco?'ECO: ':'')+'next update in '+left+'s (every '+every+'s)'))},250);
setInterval(()=>{set('clock',(eco?'ECO: every 60s':'every 20s')+'  |  '+(readAt?'checked '+Math.round((Date.now()-readAt)/1000)+'s ago':'not checked yet'))},1000);
say('MouseTech BIOS v1.0   640K OK\nType HELP, or click a key.');
extrude(document.querySelector('.mat'),6,232,45,22);
setInterval(()=>$('hdd').classList.toggle('on',(reading||working||mining)&&Math.random()>.5),130);
const THEMES=['pc','modern','neon','dash'];let theme='pc';
async function boot95(){const box=$('boot'),run=String(+(box.dataset.run||0)+1);box.dataset.run=run;
  const on=()=>box.dataset.run===run&&!box.hidden;box.hidden=false;$('splash95').hidden=true;$('bootart').hidden=true;$('bios').hidden=false;set('bios','');
  // 1. the startup checks type themselves out
  for(const line of ['MOUSETECH BIOS v4.51','CPU: Pentium 90 MHz','Memory test: 16384K OK','Detecting server ... found','','C:\\MOUSETECH> WIN']){
    for(const ch of line){if(!on())return;$('bios').textContent+=ch;await wait(14)}
    $('bios').textContent+='\n';await wait(70)}
  // 2. the DOS art draws in
  await wait(200);if(!on())return;$('bootart').hidden=false;set('bootlogo','');
  const art=$('bootmouse').getContext('2d'),lines=[];art.clearRect(0,0,176,154);
  for(let r=0;r<MASCOT.length&&on();r++){if(r<BIG.length){lines.push(BIG[r]);set('bootlogo',lines.join('\n'))}sprite(art,MASCOT,0,0,11,r);await wait(60)}
  await wait(1000);if(!on())return;
  // 3. flick to the MouseTech 95 screen, then the desktop
  $('splash95').hidden=false;await wait(1000);if(on())box.hidden=true}
function setTheme(name){showStats(false);theme=THEMES.includes(name)?name:'pc';document.body.className='t-'+theme;
  document.querySelectorAll('#themes button').forEach(b=>b.className=b.dataset.theme===theme?'on':'');
  try{localStorage.setItem('rig-theme',theme)}catch(e){}
  if(theme==='modern'||theme==='dash')endIntro();if(theme!=='modern')$('boot').hidden=true;
  const m=document.querySelector('.monitor'),k=document.querySelector('.kbd');
  if(theme==='pc'){extrude(m,16,43,22,62);extrude($('tower'),14,43,22,60);extrude(k,13,43,22,56)}
  else if(theme==='neon'){extrude(m,16,265,70,26);extrude($('tower'),14,265,70,26);extrude(k,13,265,70,26)}}
document.querySelectorAll('#themes button').forEach(b=>b.onclick=()=>{b.blur();setTheme(b.dataset.theme)});
let saved;try{saved=localStorage.getItem('rig-theme')}catch(e){}
setTheme(saved==='mine'?'modern':saved);
if(theme==='modern')boot95(); // start-ups play on page load only, never on switching
// the modern view mirrors the same readings and runs the same commands
document.querySelectorAll('#modern [data-cmd]').forEach(b=>b.onclick=()=>{b.blur();const c=b.dataset.cmd;say('> '+c.toUpperCase());CMDS[c]()});
function mirror(){
  const state=$('state').textContent,nice=state.charAt(0)+state.slice(1).toLowerCase();
  set('mState',nice);set('mAdvice',$('advice').textContent);set('mSub',$('sub').textContent);set('mChecked',$('clock').textContent);
  const tone=state==='MINING'?'ok':state==='PAUSED'||state==='WAITING'?'warn':state==='BOOTING'?'':'bad';
  $('mPill').className='pill '+tone;set('mPill',tone==='ok'?'Live':tone==='warn'?'Holding':tone?'Attention':'Connecting');
  const bar=$('bar').textContent,done=(bar.split('\u2588').length-1)/30;
  set('mBarLabel',bar.split('] ')[1]||'next update');document.querySelectorAll('#mBar i').forEach((c,n)=>{c.className=n<Math.round(done*26)?'on':''});
  $('mAdvice').hidden=$('advice').className!=='act';
  document.querySelectorAll('#modern [data-from]').forEach(n=>{const v=$(n.dataset.from).textContent;n.textContent=/^(type|checking|measuring)/.test(v)?'-':v.replace(' / sec','')});
  const t=$('mTerm');if(t.textContent!==$('term').textContent){t.textContent=$('term').textContent;t.scrollTop=t.scrollHeight}
  set('mLine',$('line').textContent);
  side(state);
}
setInterval(mirror,250);
setInterval(()=>set('tbClock',new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})),1000);
// side screen: how you are doing. The meter is your speed out of the limit of 60.
function side(state){
  const arcade=theme==='neon',f=figures();
  set('miniTitle',arcade?'KALLIMA':'mining.exe');
  set('miniL1',arcade?'all players':'network');set('miniL2',arcade?'you':'my speed');set('miniL3',arcade?'high score':'best 24h');
  const x=extremes();
  set('miniNet',f.total?Math.round(f.total)+'/sec':'-');
  set('miniSpeed',f.current?Math.round(f.current)+'/sec':'-');
  set('miniBest',x.best?x.best+'/sec':'-');
  set('miniRate',f.share?'1 in '+Math.max(1,Math.round(1/f.share)):'-');
  set('miniEvery',f.share&&f.every?span(f.every/f.share):'-');
  const svg=$('meter').querySelector('svg'),hour=samples.filter(p=>f.now-p[0]<36e5),y=bounds(hour),line=plot(hour,f.now-36e5,36e5,y);
  for(const b of[$('meter'),$('mChart').parentNode]){b.querySelector('.yhi').textContent=y?y[1]:'';b.querySelector('.ylo').textContent=y?y[0]:''}
  if(svg.dataset.was!==line){svg.dataset.was=line;svg.innerHTML=line}
  $('mini').className=mining?'live':'';
  for(const[a,b]of[['mNet','miniNet'],['mSpeed','miniSpeed'],['mBest','miniBest'],['mRate','miniRate'],['mEvery','miniEvery']])set(a,$(b).textContent);
  if($('mChart').dataset.was!==line){$('mChart').dataset.was=line;$('mChart').innerHTML=line}}

// ---- the Windows 95 desktop: pixel icons, and windows that open, move, shrink and grow
const INKS={k:'#000000',w:'#ffffff',g:'#c0c0c0',d:'#808080',b:'#000080',c:'#00c0c0',y:'#ffd800',o:'#b8860b',r:'#d02020',n:'#8b5a2b',e:'#108010'};
const ICONS={
 play:['................','................','....ee..........','....eeee........','....eeeeee......','....eeeeeeee....','....eeeeeeeeee..','....eeeeeeee....','....eeeeee......','....eeee........','....ee..........','................','................','................','................','................'],
 pause:['................','................','...rrr...rrr....','...rrr...rrr....','...rrr...rrr....','...rrr...rrr....','...rrr...rrr....','...rrr...rrr....','...rrr...rrr....','...rrr...rrr....','................','................','................','................','................','................'],
 sync:['................','.....bbbbb......','...bbbbbbbbb.b..','..bbb.....bbbb..','..bb......bbbb..','.bb......bbbbb..','.bb.............','................','.............bb.','..bbbbb......bb.','..bbbb......bb..','..bbbb.....bbb..','..b.bbbbbbbbb...','......bbbbb.....','................','................'],
 pc:['..kkkkkkkkkkkk..','..kggggggggggk..','..kgkkkkkkkkgk..','..kgkbbbbbbkgk..','..kgkbcbbbbkgk..','..kgkbbbbbbkgk..','..kgkkkkkkkkgk..','..kggggggggegk..','..kkkkkkkkkkkk..','.....kggggk.....','...kkkkkkkkkk...','..kgggggggggdk..','..kgkgkgkgkgdk..','..kggggggggggk..','..kkkkkkkkkkkk..','................'],
 pick:['................','....kkkkkk......','..kkggggggkk....','.kggkkkkkggdk...','.kkk....knkdk...','.........nkkgk..','........nnk.kk..','.......nnk......','......nnk.......','.....nnk........','....nnk.........','...nnk..........','..nnk....yy.....','.nnk....yyoy.yy.','.kk....yooooyooy','................'],
 bag:['................','......nnnn......','.....knnnnk.....','......kkkk......','.....knnnnk.....','....knnnnnnk....','...knnnyynnnk...','..knnnyoonnnnk..','..knnnyyyynnnk..','..knnnnnoynnnk..','..knnnyyyynnnk..','..knnnnyynnnnk..','...knnnnnnnnk...','....kkkkkkkk....','................','................'],
 chart:['................','.kkkkkkkkkkkkkk.','.kkkkkkkkkkkkkk.','.kkkkkkkkkkekkk.','.kkkkkkkkkekekk.','.kkkkekkkkekkkk.','.kkkekekkekkkkk.','.kkekkkeekkkkkk.','.kekkkkkkkkkkkk.','.kkkkkkkkkkkkkk.','.kkkkkkkkkkkkkk.','.gggggggggggggg.','................','................','................','................'],
 term:['................','kkkkkkkkkkkkkkkk','kbbbbbbbbbbbbbbk','kkkkkkkkkkkkkkkk','kkwkkkkkkkkkkkkk','kkkwkkkkkkkkkkkk','kkkkwkkkkkkkkkkk','kkkwkkkkkkkkkkkk','kkwkkwwwwkkkkkkk','kkkkkkkkkkkkkkkk','kkkkkkkkkkkkkkkk','kkkkkkkkkkkkkkkk','kkkkkkkkkkkkkkkk','................','................','................'],
 note:['................','...kkkkkkkk.....','...kwwwwwwkk....','...kwwwwwwkwk...','...kwkkkkwkkkk..','...kwwwwwwwwwk..','...kwkkkkkkkwk..','...kwwwwwwwwwk..','...kwkkkkkkkwk..','...kwwwwwwwwwk..','...kwkkkkkwwwk..','...kwwwwwwwwwk..','...kwwwwwwwwwk..','...kkkkkkkkkkk..','................','................'],
 help:['................','.....yyyyyy.....','...yyyyyyyyyy...','..yyyybbbbyyyy..','..yyybbyybbyyy..','..yyyyyyybbyyy..','..yyyyyybbyyyy..','..yyyyybbyyyyy..','..yyyyybbyyyyy..','..yyyyyyyyyyyy..','...yyyybbyyyy...','....yyybbyyy....','.....yyyyyy.....','................','................','................'],
 bin:['................','.....kkkkkk.....','..kkkkddddkkkk..','..kggggggggggk..','..kkkkkkkkkkkk..','...kwgdgdgdgk...','...kwgdgdgdgk...','...kwgdeegdgk...','...kwgeggegdk...','...kwgdeeedgk...','...kwgdgdgdgk...','...kwgdgdgdgk...','...kwgdgdgdgk...','....kkkkkkkk....','................','................'],
 gear:['................','......kk........','...kk.kgk.kk....','...kgkkggkgk....','....kggggggk....','..kkkggkkggkkk..','..kgggk..kgggk..','..kkkggkkggkkk..','....kggggggk....','...kgkkggkgk....','...kk.kgk.kk....','......kk........','................','................','................','................'],
 disk:['................','................','................','................','.kkkkkkkkkkkkkk.','.kgggggggggggdk.','.kgwwwwwwwwwgdk.','.kgggggggggggdk.','.kggggggggegedk.','.kdddddddddddddk','.kkkkkkkkkkkkkk.','................','................','................','................','................'],
 globe:['................','.....kkkkkk.....','...kkcceecckk...','..kccceeecccck..','..kceeeeccceck..','.kcceeecccceeck.','.kccceccccceeck.','.kcccccccccceck.','.kccccceecccck..','..kcccceeecccck.','..kccccceecck...','...kkcccecckk...','.....kkkkkk.....','................','................','................'],
 file:['................','...kkkkkkkk.....','...kwwwwwwkk....','...kwwwwwwkgk...','...kwwwwwwkkkk..','...kwwwwwwwwwk..','...kwwrwwwrwwk..','...kwwwrwrwwwk..','...kwwwwrwwwwk..','...kwwwrwrwwwk..','...kwwrwwwrwwk..','...kwwwwwwwwwk..','...kwwwwwwwwwk..','...kkkkkkkkkkk..','................','................'],
 key:['................','................','................','..yyyy..........','.yooooy.........','.yo..oy.........','.yo..oyyyyyyyyy.','.yo..oyoooooooy.','.yooooy....y.y..','..yyyy.....y.y..','................','................','................','................','................','................'],
 off:['................','.......rr.......','.......rr.......','....rr.rr.rr....','...rr..rr..rr...','..rr...rr...rr..','..rr...rr...rr..','..rr........rr..','..rr........rr..','...rr......rr...','....rrr..rrr....','......rrrr......','................','................','................','................'],
 mouse:['................','..kkk.....kkk...','.kgggk...kgggk..','.kgrgk...kgrgk..','.kgggkkkkkgggk..','..kkgyyyyyggk...','...kyyywwyyk....','..kggggggggggk..','..kgkkgggkkggk..','..kgkkgggkkggk..','...kggggggggk...','....kggrrggk....','.....kggggk.....','......kkkk......','................','................'],
 cheese:['................','................','..........yyy...','......yyyyyyyy..','..yyyyyyyyyyyy..','.yyyyyyyyyyyyy..','.ooooooooooooo..','.oyyoyyyyyoyyo..','.oyyyyyoyyyyyo..','.oyyyyyyyyyyyo..','.oyoyyyyyoyyyo..','.ooooooooooooo..','................','................','................','................']};
const pixels=rows=>'<svg viewBox="0 0 16 16" aria-hidden="true">'+rows.map((r,y)=>[...r].map((c,x)=>INKS[c]?'<rect x="'+x+'" y="'+y+'" width="1" height="1" fill="'+INKS[c]+'"/>':'').join('')).join('')+'</svg>';
document.querySelectorAll('[data-pi]').forEach(e=>e.innerHTML=pixels(ICONS[e.dataset.pi]||ICONS.file));
document.querySelectorAll('#w-props [data-tab]').forEach(t=>t.onclick=()=>{t.blur();
  document.querySelectorAll('#w-props [data-tab]').forEach(o=>{const on=o===t;o.className=on?'on':'';o.setAttribute('aria-selected',on)});
  document.querySelectorAll('#w-props [data-page]').forEach(d=>{d.hidden=d.dataset.page!==t.dataset.tab})});
$('propsOk').onclick=()=>$('w-props').querySelector('[data-act="close"]').click();
document.querySelectorAll('.cmds dt').forEach(dt=>{const b=document.createElement('button'),n=document.createElement('b'),t=document.createElement('span');
  n.textContent=dt.textContent;t.textContent=dt.nextElementSibling.textContent;b.append(n,t);
  b.onclick=()=>{b.blur();openWin('cmd');autotype(dt.textContent.toLowerCase())};$('mList').appendChild(b)});
const winEls=[...document.querySelectorAll('#desktop .win')];let topZ=10,moved=false;
const isOpen=w=>w.dataset.open==='1';
function tasks(){const bar=$('tasks');bar.innerHTML='';winEls.filter(isOpen).forEach(w=>{const b=document.createElement('button');
  b.innerHTML='<i class="pi">'+pixels(ICONS[w.dataset.icon])+'</i>'+w.dataset.title;b.className=w.classList.contains('active')&&!w.hidden?'on':'';
  b.onclick=()=>{if(w.classList.contains('active')&&!w.hidden){w.hidden=true;tasks()}else front(w)};bar.appendChild(b)})}
function front(w){w.dataset.open='1';w.hidden=false;w.style.zIndex=++topZ;winEls.forEach(o=>o.classList.toggle('active',o===w));tasks()}
const openWin=id=>front($('w-'+id));
function place(w,x,y,wd,h){Object.assign(w.style,{left:x+'px',top:y+'px',width:wd+'px',height:h?h+'px':''})}
// where you leave a window is remembered; Tidy windows goes back to this layout
let layout={};try{layout=JSON.parse(localStorage.getItem('rig-win95'))||{}}catch(e){}
function keep(w){moved=true;layout[w.id]=[w.offsetLeft,w.offsetTop,w.offsetWidth,w.offsetHeight];try{localStorage.setItem('rig-win95',JSON.stringify(layout))}catch(e){}}
function arrange(){const big=innerHeight-36,kx=Math.max(.7,Math.min(innerWidth/1470,1.6)),ky=Math.max(.7,Math.min(big/887,1.5)),
  put=(id,x,y,wd,h)=>{const el=$('w-'+id),mine=layout[el.id];el.restore=null;el.classList.remove('full');
    const wide=Math.min(mine?mine[2]:Math.round(wd*kx),innerWidth),tall=Math.min(mine?mine[3]:Math.round(h*ky),big);
    place(el,Math.max(0,Math.min(mine?mine[0]:Math.round(x*kx),innerWidth-wide)),Math.max(0,Math.min(mine?mine[1]:Math.round(y*ky),big-tall)),wide,tall)};
  put('miner',121,14,582,343);put('props',302,356,430,310);put('stats',726,9,635,396);put('perf',778,413,660,395);put('cmd',225,536,487,238);
  put('list',330,90,380,440);put('computer',200,120,520,320);put('readme',260,160,400,320);put('wallet',560,180,380,340);put('bin',420,240,500,300)}
function tidy(){layout={};moved=false;try{localStorage.removeItem('rig-win95')}catch(e){}arrange()}
document.querySelectorAll('[data-tidy]').forEach(b=>b.addEventListener('click',tidy));
function sizable(w){for(const d of['n','s','e','w','nw','ne','sw','se']){const h=document.createElement('div');h.className='rs '+d;h.setAttribute('aria-hidden','true');w.appendChild(h);
  h.addEventListener('pointerdown',e=>{if(w.restore||e.button)return;e.preventDefault();const x=w.offsetLeft,y=w.offsetTop,wd=w.offsetWidth,ht=w.offsetHeight,sx=e.clientX,sy=e.clientY;
    const move=m=>{let dx=m.clientX-sx,dy=m.clientY-sy,l=x,t=y,nw=wd,nh=ht;
      if(d.includes('e'))nw=Math.max(260,wd+dx);if(d.includes('s'))nh=Math.max(160,ht+dy);
      if(d.includes('w')){nw=Math.max(260,wd-dx);l=x+wd-nw}if(d.includes('n')){nh=Math.max(160,Math.min(y+ht,ht-dy));t=y+ht-nh}
      place(w,l,t,nw,nh)};
    const up=()=>{removeEventListener('pointermove',move);removeEventListener('pointerup',up);removeEventListener('pointercancel',up);keep(w)};
    addEventListener('pointermove',move);addEventListener('pointerup',up);addEventListener('pointercancel',up)})}}
winEls.forEach(w=>{
  w.hidden=!isOpen(w);
  w.addEventListener('pointerdown',()=>{if(!w.classList.contains('active'))front(w)});
  const bar=w.querySelector('.tb');
  sizable(w);
  const maximise=()=>{if(w.restore){w.style.cssText=w.restore;w.restore=null}else{w.restore=w.style.cssText;place(w,0,0,innerWidth,innerHeight-36)}w.classList.toggle('full',!!w.restore);front(w)};
  bar.addEventListener('dblclick',maximise);
  bar.addEventListener('pointerdown',e=>{if(e.target.closest('button')||w.restore)return;const dx=e.clientX-w.offsetLeft,dy=e.clientY-w.offsetTop;
    const move=m=>{moved=true;w.style.left=Math.max(-100,Math.min(innerWidth-60,m.clientX-dx))+'px';w.style.top=Math.max(0,Math.min(innerHeight-70,m.clientY-dy))+'px'};
    let went=false;const up=()=>{removeEventListener('pointermove',move);removeEventListener('pointerup',up);if(went)keep(w)};
    addEventListener('pointermove',move);addEventListener('pointermove',()=>{went=true},{once:true});addEventListener('pointerup',up)});
  w.querySelector('[data-act="min"]').onclick=()=>{w.hidden=true;w.classList.remove('active');tasks()};
  w.querySelector('[data-act="max"]').onclick=maximise;
  w.querySelector('[data-act="close"]').onclick=()=>{w.dataset.open='0';w.hidden=true;w.classList.remove('active');tasks()};
});
document.querySelectorAll('[data-open-win]').forEach(b=>b.addEventListener('click',()=>openWin(b.dataset.openWin)));
// commands print into the command prompt, so bring it up for the ones with something to say
document.querySelectorAll('#modern [data-cmd]').forEach(b=>b.addEventListener('click',()=>{if(['address','login','help','eco'].includes(b.dataset.cmd))openWin('cmd')}));
const closeMenus=()=>document.querySelectorAll('.dd').forEach(d=>d.hidden=true);
document.querySelectorAll('.mh').forEach(h=>h.onclick=e=>{e.stopPropagation();const d=h.nextElementSibling,was=d.hidden;closeMenus();d.hidden=!was});
addEventListener('click',closeMenus);
let told='';const hideDlg=()=>{$('dlg').hidden=true};$('dlgOk').onclick=hideDlg;$('dlgX').onclick=hideDlg;
setInterval(()=>{if(theme!=='modern')return;const a=$('advice');
  if(a.className!=='act'){told='';return hideDlg()}
  if(a.textContent!==told&&!false){told=a.textContent;set('dlgText',told.replace('DO THIS: ',''));$('dlg').hidden=false}},500);
$('boot').onclick=()=>{$('boot').hidden=true};
addEventListener('keydown',()=>{$('boot').hidden=true});
$('startBtn').onclick=e=>{e.stopPropagation();$('startMenu').hidden=!$('startMenu').hidden};
addEventListener('click',()=>{$('startMenu').hidden=true});
addEventListener('keydown',e=>{if(theme==='modern'&&e.key.length===1&&!e.metaKey&&!e.ctrlKey&&($('w-cmd').hidden||!$('w-cmd').classList.contains('active')))openWin('cmd')});
addEventListener('resize',()=>{if(!moved)arrange()});
arrange();for(const id of['props','stats','perf','cmd','miner'])openWin(id);

set('who',CFG.name);set('who2',CFG.name);
intro();refresh();
// check every 20 seconds, or every 60 in eco mode to save CPU on the miner
schedule();
async function quietWins(){try{
  let last;try{last=JSON.parse(localStorage.getItem('rig-wins'))}catch(e){}
  if(last&&last.states){winsNow(last);if(Date.now()-last.at<600000)return}
  const r=await api('wins');if(!r.wins)return won||set('wins','type WINS');
  const w={n:r.wins.recorded_awards,states:r.wins.states,at:Date.now()};winsNow(w);try{localStorage.setItem('rig-wins',JSON.stringify(w))}catch(e){}
}catch(e){if(!won)set('wins','type WINS')}}
quietWins();setInterval(quietWins,600000);
</script>
__DASH__
</body>
</html>
'''

FILES['dash.html'] = r'''<style>
/* MODERN: its own look and its own script, fed by the same readings as the others */
/* tones. Navy is the default; amber and green keep their meaning in every one */
.t-dash{--bg:#0d0f1c;--card:#161930;--card2:#1a1d38;--line:#272b4d;--ink:#eef0ff;--mute:#aab0d8;--a:#8b7cff;--b:#3fc9d6;--on:#0d0f1c;--faint:#ffffff12;--g1:#2a1f5e55;--g2:#0f4b5c55;--good:#3ecf8e;--warn:#f5b84b;--bad:#ff6b6b}
body[data-tone=black]{--bg:#000000;--card:#0e0e10;--card2:#141416;--line:#26262b;--ink:#f4f4f5;--mute:#a1a1aa;--a:#e4e4e7;--b:#5eead4;--on:#000000;--g1:#0000;--g2:#0000}
body[data-tone=light]{--bg:#f2f3f8;--card:#ffffff;--card2:#ffffff;--line:#dfe1ec;--ink:#161930;--mute:#565c7d;--a:#5443d6;--b:#0b7f8f;--on:#ffffff;--faint:#16193014;--g1:#5443d60d;--g2:#0b7f8f0d;--good:#0f7a4e;--warn:#9a5b00;--bad:#bd2b2b}
body[data-tone=purple]{--bg:#12081f;--card:#1e1033;--card2:#27143f;--line:#3d2463;--ink:#f6efff;--mute:#bfa9df;--a:#b26bff;--b:#ff6ad5;--on:#12081f;--g1:#7b2cbf66;--g2:#c9249a44}
body[data-tone=ocean]{--bg:#04141c;--card:#0a2330;--card2:#0d2b3a;--line:#17404f;--ink:#e8f8fb;--mute:#93bdc8;--a:#38bdf8;--b:#2dd4bf;--on:#04141c;--g1:#0ea5e933;--g2:#14b8a633}
#dash{display:none;position:fixed;inset:0;z-index:6;overflow:auto;
 background:radial-gradient(900px 500px at 15% -10%,var(--g1),#0000),radial-gradient(900px 600px at 105% 110%,var(--g2),#0000),var(--bg);
 color:var(--ink);font:14px/1.4 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,sans-serif;font-variant-numeric:tabular-nums}
.t-dash #dash{display:block}.t-dash #scene,.t-dash #wall{display:none}
.t-dash #themes button{border:1px solid var(--line);border-radius:8px;background:var(--card);color:var(--ink)}.t-dash #themes button.on{background:var(--a);border-color:var(--a);color:var(--on)}
.d-tones{display:flex;gap:7px}#dash .d-tones button{width:18px;height:18px;padding:0;border-radius:50%;border:2px solid var(--line);background:linear-gradient(135deg,var(--x) 50%,var(--y) 50%)}#dash .d-tones button.on{border-color:var(--ink);box-shadow:0 0 0 2px var(--a)}
#dash [hidden]{display:none}
.d-main{height:100%;min-height:640px;max-width:1360px;margin:0 auto;padding:12px 22px;display:flex;flex-direction:column;gap:12px}
.d-head{display:flex;align-items:center;gap:14px;flex-wrap:wrap}
.d-logo{width:36px;height:36px;border-radius:11px;background:linear-gradient(135deg,var(--a),var(--b));display:grid;place-items:center;font-weight:800;color:var(--on)}
.d-head h1{font-size:17px;letter-spacing:.2px}.d-head h1 small{display:block;color:var(--mute);font-size:12px;font-weight:400}
.d-pill{display:flex;align-items:center;gap:8px;border:1px solid var(--line);background:var(--card);border-radius:99px;padding:6px 14px;font-size:13px}
.d-dot{width:8px;height:8px;border-radius:50%;background:var(--c,var(--good));box-shadow:0 0 8px var(--c,var(--good));animation:d-pulse 1.6s ease-in-out infinite}
@keyframes d-pulse{50%{opacity:.45}}
.d-grow{flex:1}
.d-next{min-width:170px;white-space:nowrap;font-size:12px;color:var(--mute)}.d-track{height:5px;border-radius:9px;background:var(--faint);overflow:hidden;margin-top:4px}.d-track i{display:block;height:100%;border-radius:9px;background:linear-gradient(90deg,var(--a),var(--b));transition:width .5s}
#dash button{font:inherit;font-size:13px;color:var(--ink);background:var(--card);border:1px solid var(--line);border-radius:9px;padding:6px 10px;cursor:pointer}
.d-alert{border:1px solid var(--warn);color:var(--warn);border-radius:12px;padding:8px 14px;font-weight:600}
.d-card{background:linear-gradient(180deg,var(--card2),var(--card));border:1px solid var(--line);border-radius:16px;padding:14px 16px;min-width:0}
.d-label{color:var(--mute);font-size:12px}
.d-three{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.d-kpi{padding:10px 16px}.d-kpi b{display:block;font-size:34px;font-weight:650;line-height:1.15;margin:4px 0 2px;white-space:nowrap}.d-kpi b span{font-size:14px;color:var(--mute);font-weight:500;margin-left:5px}
.d-mid{flex:1 1 0;min-height:0;grid-template-rows:minmax(0,1fr)}.d-main>*:not(.d-mid){flex:none}
.d-stack{grid-column:span 2;display:flex;flex-direction:column;gap:12px;min-width:0;min-height:0}
.d-row{display:flex;justify-content:space-between;align-items:center;gap:10px}
.d-work{display:flex;flex-direction:column;flex:1 1 0;min-height:96px}.d-work canvas{display:block;width:100%;flex:1 1 0;height:0;min-height:0;margin-top:8px}
.d-work b.d-n{font-size:22px;font-weight:650;margin-right:5px}.d-work .d-gold{color:var(--warn);font-weight:700;font-size:12px}
.d-work.d-found{border-color:var(--warn);box-shadow:0 0 30px #f5b84b55}
.d-chart{display:flex;flex-direction:column;flex:1.2 1 0;min-height:130px}
#dash .d-range button{padding:3px 12px}#dash .d-range button.on{background:var(--a);border-color:var(--a);color:var(--on);font-weight:700}
#dplot{position:relative;flex:1 1 0;min-height:0;margin:12px 0 18px 30px}
#dplot svg{position:absolute;left:0;top:0;width:100%;height:100%;overflow:visible}
#dline{fill:none;stroke:var(--a);stroke-width:2;filter:drop-shadow(0 0 5px color-mix(in srgb,var(--a) 60%,transparent))}
.d-tick{position:absolute;left:-30px;width:24px;text-align:right;color:var(--mute);font-size:11px;transform:translateY(-50%)}
.d-xl{position:absolute;bottom:-19px;color:var(--mute);font-size:11px}
#dlive,#dpt{position:absolute;width:10px;height:10px;margin:-5px 0 0 -5px;border-radius:50%;background:var(--b);box-shadow:0 0 12px var(--b)}
#dlive::after{content:"";position:absolute;inset:-6px;border-radius:50%;border:2px solid var(--b);animation:d-ring 1.6s ease-out infinite}
@keyframes d-ring{from{transform:scale(.4);opacity:1}to{transform:scale(1.5);opacity:0}}
#dcross{position:absolute;top:0;bottom:0;width:1px;background:var(--mute)}
#dtip{position:absolute;top:0;background:var(--bg);border:1px solid var(--line);border-radius:8px;padding:5px 9px;font-size:12px;white-space:nowrap;pointer-events:none}
.d-speed{display:flex;flex-direction:column;align-items:center;text-align:center;justify-content:space-between;gap:8px;min-height:0;overflow:hidden}.d-speed>*:not(svg){flex:none}
.d-rev{display:block;width:100%;flex:1 1 0;height:0;min-height:0}
.d-best{display:flex;align-items:center;gap:7px;font-size:12px;color:var(--mute);margin-top:-6px}.d-best i{width:3px;height:11px;border-radius:2px;background:var(--warn)}
.d-under{width:100%;border-top:1px solid var(--line);padding-top:10px}
.d-figs{display:grid;grid-template-columns:repeat(3,1fr);margin-bottom:8px;text-align:center}
.d-block b{display:block;font-size:30px;font-weight:650;line-height:1.15}.d-block .d-label{font-size:13px}.d-figs b{display:block;font-weight:650;font-size:20px;line-height:1.3;white-space:nowrap}.d-figs .d-label{font-size:13px}
.d-chain{display:flex;align-items:flex-start;margin-top:16px}
.d-node{display:flex;flex-direction:column;align-items:center;width:64px;flex:none;text-align:center;--c:var(--good)}
.d-node span{width:46px;height:46px;border-radius:50%;display:grid;place-items:center;border:2px solid var(--c);box-shadow:0 0 14px color-mix(in srgb,var(--c) 35%,transparent)}
.d-node svg{width:24px;height:24px;fill:none;stroke:var(--ink);stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}
.d-node em{font-style:normal;font-size:12px;margin-top:7px}.d-node small{font-size:11px;color:var(--c)}
.d-link{flex:1;height:3px;margin-top:22px;background:repeating-linear-gradient(90deg,var(--b) 0 6px,#0000 6px 14px);animation:d-flow .7s linear infinite}
.d-link.off{animation:none;background:var(--line)}
@keyframes d-flow{to{background-position:14px 0}}
.d-cols{display:flex;justify-content:space-around;margin-top:10px;text-align:center}
.d-col{display:flex;flex-direction:column;align-items:center}.d-col b{margin-top:5px;font-size:15px}
.d-blocks{display:flex;flex-direction:column-reverse;gap:2px;width:34px;height:70px}
.d-blocks i{flex:1;border-radius:2px;background:var(--faint);transition:background .35s,box-shadow .35s}
.d-blocks i.on{background:var(--c);box-shadow:0 0 8px var(--c)}
#dash dl{display:grid;grid-template-columns:1fr auto;gap:5px 10px;margin-top:8px;font-size:13px}#dash dt{color:var(--mute)}#dash dd{text-align:right}
.d-btns{display:grid;grid-template-columns:1fr 1fr;gap:6px}#dash .d-btns button{padding:4px 9px;font-size:12px;white-space:nowrap}
.d-last{display:flex;align-items:center;gap:18px;margin-top:10px}
.d-ring{width:104px;height:104px;flex:none;border-radius:50%;display:grid;place-items:center;--c:var(--b);background:conic-gradient(var(--c) calc(var(--p,0)*1%),#ffffff12 0)}
.d-ring>div{width:84px;height:84px;border-radius:50%;background:var(--card);display:grid;place-content:center;text-align:center}.d-ring b{font-size:18px;line-height:1.2;white-space:nowrap}
.d-side{flex:1;display:flex;flex-direction:column;gap:7px;min-width:0;font-size:13px}.d-side>div:not(.d-btns){display:flex;justify-content:space-between;gap:8px}
.d-pop{position:fixed;inset:0;z-index:5;background:#05060dcc;display:grid;place-items:center;padding:20px}.d-pop .d-card{width:min(520px,100%)}
#daddr{font:13px/1.6 Menlo,monospace;word-break:break-all;margin:12px 0;padding:10px 12px;border:1px solid var(--line);border-radius:10px;user-select:text}
.d-foot{color:var(--mute);font-size:12px;display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;align-items:center}
.d-main{padding-bottom:6px}.d-foot{min-height:28px;padding-right:290px}
@media(max-width:900px){.d-main{height:auto}.d-mid{flex:none;grid-template-rows:none}.d-three{grid-template-columns:1fr}.d-stack{grid-column:auto;height:520px}.d-speed{height:460px}}
@media(prefers-reduced-motion:reduce){.d-dot,.d-link,#dlive::after{animation:none}}
</style>
<div id="dash"><div class="d-main">
<div class="d-head">
  <div class="d-logo">K</div>
  <h1>Kallima Miner<small id="dwho">MouseTech &middot; testnet</small></h1>
  <div class="d-pill"><i class="d-dot" id="ddot"></i><b id="dstate">Connecting</b><span class="d-label" id="dsub"></span></div>
  <div class="d-grow"></div>
  <div class="d-next"><span id="dcount">next update</span><div class="d-track"><i id="dbar" style="width:0"></i></div></div>
</div>
<div class="d-alert" id="dalert" role="status" hidden></div>

<div class="d-three">
  <div class="d-card d-kpi"><span class="d-label">Balance</span><b><i id="dbalance" style="font-style:normal">-</i><span>SYNTH</span></b><span class="d-label">confirmed</span></div>
  <div class="d-card d-kpi"><span class="d-label">Wins</span><b id="dwins">-</b><span class="d-label" id="dwinsub">&nbsp;</span></div>
  <div class="d-card d-kpi"><span class="d-label">A win about every</span><b id="devery">-</b><span class="d-label" id="dodds">&nbsp;</span></div>
</div>

<div class="d-three d-mid">
  <div class="d-card d-speed">
    <div class="d-block"><span class="d-label">Block</span><b id="dheight">-</b></div>
    <span class="d-label">Current speed</span>
    <svg class="d-rev" viewBox="0 0 220 194" role="img" aria-label="Your speed out of a limit of 60 a second">
      <defs><linearGradient id="darc" x1="0" x2="1"><stop offset="0" style="stop-color:var(--a)"/><stop offset="1" style="stop-color:var(--b)"/></linearGradient></defs>
      <path id="dtrack" fill="none" style="stroke:var(--faint)" stroke-width="12" stroke-linecap="round"/>
      <path id="dfill" fill="none" stroke="url(#darc)" stroke-width="12" stroke-linecap="round"/>
      <g id="dscale"></g><path id="dmark" style="stroke:var(--warn)" stroke-width="3"/>
      <g id="dneedle"><path d="M110 104 L113 112 L110 58 L107 112 Z" style="fill:var(--ink)"/></g>
      <circle cx="110" cy="110" r="9" style="fill:var(--card);stroke:var(--ink)" stroke-width="2"/>
      <text id="drevn" x="110" y="158" text-anchor="middle" style="fill:var(--ink)" font-size="22" font-weight="650">-</text>
      <text x="110" y="178" text-anchor="middle" style="fill:var(--mute)" font-size="7.5">a second</text>
    </svg>
    <div class="d-best"><i></i><span id="dbest">best in 24 hours: -</span></div>
    <div class="d-under">
      <div class="d-figs"><div><span class="d-label">Network</span><b id="dnet">-</b></div><div><span class="d-label">Me</span><b id="dmine">-</b></div><div><span class="d-label">My share</span><b id="dshare">-</b></div></div>
      <div class="d-track"><i id="dsharebar" style="width:0"></i></div>
    </div>
  </div>
  <div class="d-stack">
    <div class="d-card d-work" id="dwork">
      <div class="d-row"><div><b>Mining now</b> <span class="d-label">one dot is one attempt, about 20s behind</span></div>
        <div><b class="d-n" id="dtries">-</b><span class="d-label" id="dwhat">attempts at this block</span></div></div>
      <canvas id="ddots" role="img" aria-label="Attempts at the current block, one dot each"></canvas>
    </div>
    <div class="d-card d-chart">
      <div class="d-row"><div><b>My speed</b> <span class="d-label" id="davg"></span></div>
        <div class="d-range"><button data-h="1" class="on">1 hour</button> <button data-h="24">24 hours</button></div></div>
      <div id="dplot">
        <svg viewBox="0 0 1000 300" preserveAspectRatio="none" role="img" aria-label="Your speed over time">
          <defs><linearGradient id="dgrad" x1="0" y1="0" x2="0" y2="1"><stop offset="0" style="stop-color:var(--a)" stop-opacity=".45"/><stop offset="1" style="stop-color:var(--a)" stop-opacity="0"/></linearGradient></defs>
          <g id="dgrid"></g><path id="darea" fill="url(#dgrad)"/><path id="dline" vector-effect="non-scaling-stroke"/>
        </svg>
        <div id="dticks"></div><span class="d-xl" style="left:0" id="dfrom"></span><span class="d-xl" style="right:0">now</span>
        <div id="dlive" hidden></div><div id="dcross" hidden></div><div id="dpt" hidden></div><div id="dtip" hidden></div>
      </div>
    </div>
  </div>
</div>

<div class="d-three">
  <div class="d-card"><b>Miner</b><div class="d-chain" id="dchain"></div></div>
  <div class="d-card"><b>Server</b><div class="d-cols" id="dcols"></div></div>
  <div class="d-card"><b>Last find</b>
    <div class="d-last"><div class="d-ring" id="dring" role="img" aria-label="Time since your last find against the usual wait"><div><b id="dfound">-</b><span class="d-label">ago</span></div></div>
      <div class="d-side"><div><span class="d-label">Average win</span><b id="dusual">-</b></div><div><span class="d-label">Server up</span><b id="dup">-</b></div>
        <div class="d-btns"><button id="dshow">Show address</button><button id="dcopy">Copy login</button><button id="deco">Eco: off</button><button id="doff">Shut down</button></div></div></div>
  </div>
</div>
<div class="d-foot"><span>This panel only watches. Closing it changes nothing: your miner keeps going.</span><span class="d-tones" id="dtones"></span></div>
</div>
<div class="d-pop" id="dpop" hidden><div class="d-card"><b id="dpoptitle">Your wallet address</b><div id="daddr"></div><div class="d-row"><span class="d-label" id="dpopnote">private. closes in 60 seconds</span><span><button id="dpopcopy">Copy</button> <button id="dpopx">Close</button></span></div></div></div>
</div>
<script>
(()=>{
const on=()=>theme==='dash',still=matchMedia('(prefers-reduced-motion:reduce)');
const text=id=>{const v=$(id).textContent;return/^(type|checking|measuring|-)/.test(v)?'':v};
const put=(id,v)=>{if($(id).textContent!==v)$(id).textContent=v};

// the miner chain and the server columns
const NODES=[['node','Node','<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9zM4 7.5l8 4.5 8-4.5M12 12v9"/>'],
  ['wallet','Wallet','<path d="M4 7h14a2 2 0 012 2v9H4zM4 7V6a2 2 0 012-2h10v3M16 13h1"/>'],
  ['miner','Miner','<path d="M4 20L14 10M7 5c5-2 10 0 12 5M12 7l5 5"/>'],
  ['peer','Pool peer','<circle cx="12" cy="12" r="8"/><path d="M4 12h16M12 4c3 3 3 13 0 16M12 4c-3 3-3 13 0 16"/>']];
$('dchain').innerHTML=NODES.map(([id,name,icon])=>'<div class="d-node" data-id="'+id+'"><span><svg viewBox="0 0 24 24" aria-hidden="true">'+icon+'</svg></span><em>'+name+'</em><small>-</small></div>').join('<i class="d-link"></i>');
const COLS=[['load','Processor'],['memVal','Memory'],['disk','Disk']];
$('dcols').innerHTML=COLS.map(([id,name])=>'<div class="d-col"><div class="d-blocks" data-id="'+id+'">'+'<i></i>'.repeat(12)+'</div><b>-</b><span class="d-label">'+name+'</span></div>').join('');

// tone dots: remembered for next time
const TONES=[['navy','Navy','#161930','#8b7cff'],['black','Black','#000000','#5eead4'],['light','Light','#ffffff','#5443d6'],['purple','Purple','#1e1033','#ff6ad5'],['ocean','Ocean','#0a2330','#38bdf8']];
let tone='navy';try{tone=localStorage.getItem('rig-tone')||tone}catch(e){}
const wear=name=>{tone=TONES.some(t=>t[0]===name)?name:'navy';document.body.dataset.tone=tone;try{localStorage.setItem('rig-tone',tone)}catch(e){}
  [...$('dtones').children].forEach(b=>{b.className=b.dataset.tone===tone?'on':'';b.setAttribute('aria-pressed',b.className==='on')})};
TONES.forEach(([id,name,x,y])=>{const b=document.createElement('button');b.dataset.tone=id;b.title=name;b.setAttribute('aria-label',name+' colours');b.style.setProperty('--x',x);b.style.setProperty('--y',y);b.onclick=()=>{b.blur();wear(id)};$('dtones').appendChild(b)});
wear(tone);

// current speed dial: 0 to 60 over three quarters of a circle
const ang=v=>-135+v/60*270,pt=(v,r)=>{const a=ang(v)*Math.PI/180;return(110+Math.sin(a)*r).toFixed(1)+' '+(110-Math.cos(a)*r).toFixed(1)};
const sweep=v=>'M'+pt(0,88)+'A88 88 0 '+(v/60*270>180?1:0)+' 1 '+pt(Math.max(v,.01),88);
$('dtrack').setAttribute('d',sweep(60));
$('dscale').innerHTML=[0,20,40,60].map(v=>{const[x,y]=pt(v,70).split(' ');return'<text x="'+x+'" y="'+(+y+3)+'" text-anchor="middle" style="fill:var(--mute)" font-size="7.5">'+v+'</text>'}).join('');
let shown=0,target=0;

// One dot per attempt. A check takes several seconds, so this plays about 20 seconds behind: by then both
// ends of what it is drawing are known, and it can run smoothly between them without freezing or jumping.
const cv=$('ddots'),pen=cv.getContext('2d'),STEP=11;
let reads=[],rate=15,seenFind=null,nextFind=null,goldUntil=0,gold=-1,shownJob='',count=0,drawnAs='';
function take(){
  if(!prev)return;const last=reads[reads.length-1];
  if(!last||prev.t>last.t){rate=figures().current||rate;
    // a new job began when its count was zero, worked back at your speed
    const start=!last||last.job!==prev.job?Math.max(last?last.t:0,prev.t-prev.n/rate*1000):last.start;
    reads.push({job:prev.job,n:prev.n,t:prev.t,start});if(reads.length>12)reads.shift()}
  // a new find is a newer time on the miner, never a guess from when a check happened to arrive
  if(findStamp!==null&&readAt){if(seenFind!==null&&findStamp>seenFind)nextFind=readAt-(findAge||0)*1000;
    seenFind=seenFind===null?findStamp:Math.max(seenFind,findStamp)}}
// how many attempts the miner had made at a moment in the recent past
function at(when){
  let i=reads.length-1;while(i>=0&&reads[i].start>when)i--;
  if(i<0)return null;const job=reads[i].job,mine=reads.filter(r=>r.job===job),next=reads[i+1];
  let a={t:mine[0].start,n:0};
  for(const r of mine){if(r.t>=when)return{job,n:a.n+(r.n-a.n)*Math.max(0,when-a.t)/Math.max(1,r.t-a.t),working:true};a=r}
  // past the last reading of this job: carry on until the next job began, never for long
  const end=next?next.start:a.t+4e4,stop=Math.min(when,end);
  return{job,n:a.n+rate*Math.max(0,stop-a.t)/1000,working:when<end&&mining}}
function dots(){
  take();const now=Date.now(),when=now-(eco?60e3:20e3),r=at(when);
  if(!r){put('dtries','-');put('dwhat','starting, about 20s behind');return}
  if(r.job!==shownJob){shownJob=r.job;count=0;gold=-1}
  count=Math.max(count,Math.floor(r.n));
  if(nextFind!==null&&when>=nextFind){nextFind=null;goldUntil=now+6000;gold=Math.max(0,count-1)}
  const lit=now<goldUntil,W=cv.clientWidth,H=cv.clientHeight,dpr=scale();
  const as=[shownJob,count,W,H,lit,r.working,tone].join();if(!W||!pen||as===drawnAs)return;drawnAs=as;
  if(cv.width!==Math.round(W*dpr)||cv.height!==Math.round(H*dpr)){cv.width=Math.round(W*dpr);cv.height=Math.round(H*dpr)}
  pen.setTransform(dpr,0,0,dpr,0,0);pen.clearRect(0,0,W,H);
  const rows=Math.max(1,Math.floor(H/STEP)),cols=Math.floor(W/STEP),first=Math.max(0,(Math.ceil(count/rows)-cols)*rows);
  const css=getComputedStyle($('dash')),col=(n,d)=>css.getPropertyValue(n).trim()||d,ca=col('--a','#8b7cff'),cb=col('--b','#3fc9d6'),cw=col('--warn','#f5b84b');
  pen.fillStyle=col('--faint','#ffffff12');for(let c=0;c<cols;c++)for(let row=0;row<rows;row++)pen.fillRect(c*STEP+4,row*STEP+4,3,3);
  // one path per colour, and a glow only on the few newest: a glow on every dot is what made it crawl
  const batch=(from,to,colour,alpha,size)=>{if(to<=from)return;pen.fillStyle=colour;pen.globalAlpha=alpha;pen.beginPath();
    for(let i=from;i<to;i++){const k=i-first,x=Math.floor(k/rows)*STEP+5.5,y=k%rows*STEP+5.5;pen.moveTo(x+size,y);pen.arc(x,y,size,0,7)}pen.fill()};
  const fresh=r.working?Math.max(first,count-14):count,head=r.working?Math.max(first,count-4):count;
  batch(first,fresh,ca,.55,3.5);batch(fresh,head,cb,1,3.5);
  pen.shadowColor=cb;pen.shadowBlur=8;batch(head,count,cb,1,4.6);
  if(gold>=first&&gold<count){pen.shadowColor=cw;pen.shadowBlur=18;batch(gold,gold+1,cw,1,7)}
  pen.globalAlpha=1;pen.shadowBlur=0;
  $('dwork').classList.toggle('d-found',lit);
  put('dtries',count.toLocaleString());
  $('dwhat').className=lit?'d-gold':'d-label';
  put('dwhat',lit?'Found one! Sent to the pool':r.working?'attempts at this block':'attempts, waiting for the next block')}
const scale=()=>Math.min(2,devicePixelRatio||1);

// the speed chart, from the same readings as the other looks
let hours=1,drawn=[],view=null;
function chart(){
  const now=Date.now(),data=samples.filter(p=>p[0]>=now-hours*36e5),y=bounds(data);
  const first=hours===24&&data.length?Math.min(data[0][0],now-36e5):now-hours*36e5;
  const key=hours+':'+data.length+':'+(data.length?data[data.length-1][0]:0);if(drawn.key===key)return;drawn={key};
  view=y&&{data,first,span:now-first,y};
  put('dfrom',hours===1?'1 hour ago':now-first<23*36e5?'recording since '+new Date(first).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}):'24 hours ago');
  if(!y){for(const id of['dline','darea'])$(id).setAttribute('d','');$('dgrid').innerHTML=$('dticks').innerHTML='';$('dlive').hidden=true;put('davg','collecting readings');return}
  const[lo,hi]=y,px=t=>(t-first)/(now-first)*1000,py=v=>300-(v-lo)/(hi-lo)*300;
  let line='',area='',run=[];
  const close=()=>{if(!run.length)return;const d='M'+run.map(([t,v])=>px(t).toFixed(1)+' '+py(v).toFixed(1)).join('L');line+=d;area+=d+'L'+px(run[run.length-1][0]).toFixed(1)+' 300L'+px(run[0][0]).toFixed(1)+' 300Z';run=[]};
  for(const p of data){if(run.length&&p[0]-run[run.length-1][0]>18e4)close();run.push(p)}close();
  $('dline').setAttribute('d',line);$('darea').setAttribute('d',area);
  const mean=data.reduce((a,p)=>a+p[1],0)/data.length,rule=(v,more)=>'<line x1="0" x2="1000" y1="'+py(v)+'" y2="'+py(v)+'" '+more+' vector-effect="non-scaling-stroke"/>';
  $('dgrid').innerHTML=[hi,(hi+lo)/2,lo].map(v=>rule(v,'style="stroke:var(--faint)"')).join('')+rule(mean,'style="stroke:var(--b)" stroke-opacity=".6" stroke-dasharray="5 5"');
  $('dticks').innerHTML=[hi,(hi+lo)/2,lo].map(v=>'<span class="d-tick" style="top:'+(py(v)/3)+'%">'+Math.round(v)+'</span>').join('');
  const last=data[data.length-1];$('dlive').hidden=now-last[0]>18e4;$('dlive').style.left=px(last[0])/10+'%';$('dlive').style.top=py(last[1])/3+'%';
  put('davg','average '+Math.round(mean)+'/sec')}
const hover=show=>{for(const id of['dcross','dpt','dtip'])$(id).hidden=!show};
$('dplot').onpointermove=e=>{if(!view)return;const r=$('dplot').getBoundingClientRect(),t=view.first+(e.clientX-r.left)/r.width*view.span;
  const p=view.data.reduce((a,b)=>Math.abs(b[0]-t)<Math.abs(a[0]-t)?b:a),x=(p[0]-view.first)/view.span*r.width,[lo,hi]=view.y,ago=Math.round((Date.now()-p[0])/6e4);
  hover(true);$('dcross').style.left=$('dpt').style.left=x+'px';$('dpt').style.top=(1-(p[1]-lo)/(hi-lo))*r.height+'px';
  $('dtip').textContent=p[1].toFixed(1)+'/sec, '+(ago<60?ago+' min ago':Math.round(ago/60)+' h ago');$('dtip').style.left=Math.max(0,Math.min(x+8,r.width-140))+'px'};
$('dplot').onpointerleave=()=>hover(false);
document.querySelectorAll('#dash [data-h]').forEach(b=>b.onclick=()=>{b.blur();hours=+b.dataset.h;document.querySelectorAll('#dash [data-h]').forEach(o=>o.className=o===b?'on':'');chart()});

// everything else, twice a second
function render(){
  if(!on())return;
  const f=figures(),state=$('state').textContent,tone=state==='MINING'?'var(--good)':state==='PAUSED'||state==='WAITING'||state==='BOOTING'?'var(--warn)':'var(--bad)';
  put('dwho','MouseTech \u00b7 '+CFG.name);
  put('dstate',state.charAt(0)+state.slice(1).toLowerCase());const sub=$('sub').textContent;put('dsub',/^job /.test(sub)?'':sub);$('dsub').hidden=!$('dsub').textContent;$('ddot').style.setProperty('--c',tone);
  const bar=$('bar').textContent;put('dcount',bar.split('] ')[1]||'next update');$('dbar').style.width=(bar.split('\u2588').length-1)/30*100+'%';
  const bad=$('advice').className==='act';$('dalert').hidden=!bad;if(bad)put('dalert',$('advice').textContent);
  const bal=parseFloat(text('balance'));put('dbalance',isNaN(bal)?'-':Math.floor(bal).toLocaleString());
  put('dwins',text('wins')||'-');put('dwinsub',text('paid')?text('paid')+' paid \u00b7 '+text('owed')+' waiting':'checking, this takes a few minutes');
  put('devery',f.share&&f.every?span(f.every/f.share):'-');put('dodds',f.share?'1 in '+Math.max(1,Math.round(1/f.share))+' blocks, on average':'needs a speed reading first');
  target=f.current||0;put('drevn',f.current?String(Math.round(f.current)):'-');
  const best=extremes().best;put('dbest','best in 24 hours: '+(best||'-'));$('dmark').setAttribute('d',best?'M'+pt(Math.min(60,best),82)+'L'+pt(Math.min(60,best),94):'');
  put('dshare',f.share?(f.share*100).toFixed(1)+'%':'-');$('dsharebar').style.width=f.share*100+'%';
  put('dnet',f.total?Math.round(f.total)+'/sec':'-');put('dmine',f.current?Math.round(f.current)+'/sec':'-');put('dheight',text('height')||'-');
  const nodes=[...document.querySelectorAll('#dchain .d-node')],links=[...document.querySelectorAll('#dchain .d-link')];
  const ok=nodes.map(n=>{const v=text(n.dataset.id),good=/^(running|synced|connected)$/.test(v);n.querySelector('small').textContent=v?v.toLowerCase():'-';
    n.style.setProperty('--c',good?'var(--good)':!v||v==='syncing'?'var(--warn)':'var(--bad)');return good});
  links.forEach((l,i)=>l.className='d-link'+(ok[i]&&ok[i+1]?'':' off'));
  document.querySelectorAll('#dcols .d-blocks').forEach(el=>{const v=parseFloat(text(el.dataset.id)),lit=isNaN(v)?0:Math.ceil(v/100*12);
    [...el.children].forEach((c,i)=>{c.className=i<lit?'on':'';c.style.setProperty('--c',i>=10?'#f5b84b':'color-mix(in srgb,var(--b) '+Math.round(i/11*100)+'%,var(--a))')});
    el.nextElementSibling.textContent=isNaN(v)?'-':v+'%'});
  put('dup',text('uptime')||'-');
  const since=findAge===null?null:findAge+(readAt?(Date.now()-readAt)/1000:0),usual=f.share&&f.every?f.every/f.share:0,late=since!==null&&usual&&since>usual;
  put('dfound',since===null?'-':span(since));put('dusual',usual?span(usual):'-');
  $('dring').style.setProperty('--p',since!==null&&usual?Math.min(100,since/usual*100):0);$('dring').style.setProperty('--c',late?'var(--warn)':'var(--b)');put('deco','Eco: '+(eco?'on':'off'));
  chart();if(still.matches)dots()}
setInterval(render,500);
let needle=-1,drewAt=0;
function move(time){if(on()){shown+=(target-shown)*(still.matches?1:.06);
    if(Math.abs(shown-needle)>.05){needle=shown;$('dneedle').setAttribute('transform','rotate('+ang(Math.min(60,shown)).toFixed(1)+' 110 110)');$('dfill').setAttribute('d',sweep(Math.min(60,shown)))}
    if(!still.matches&&time-drewAt>50){drewAt=time;dots()}}
  requestAnimationFrame(move)}
requestAnimationFrame(move);

$('dcopy').hidden=!LOGIN;
const copy=async(value,button,label)=>{try{await navigator.clipboard.writeText(value);put(button,'Copied')}catch(e){put(button,'Select and copy')}setTimeout(()=>put(button,label),2000)};
let hide=0;
const popup=(title,value,note)=>{put('dpoptitle',title);put('daddr',value);put('dpopnote',note);$('dpop').hidden=false;clearTimeout(hide);hide=setTimeout(shut,60000)};
const shut=()=>{$('dpop').hidden=true;put('daddr','')};
$('dcopy').onclick=()=>{if(navigator.clipboard)copy(LOGIN,'dcopy','Copy login');else popup('Log in to your miner',LOGIN,'paste into Terminal')};
$('dshow').onclick=async()=>{put('dshow','Fetching...');try{const r=await api('address');popup('Your wallet address',r.address||'could not read it, try later.','private. closes in 60 seconds')}catch(e){}put('dshow','Show address')};
$('dpopcopy').onclick=()=>copy($('daddr').textContent,'dpopcopy','Copy');
$('dpopx').onclick=shut;$('dpop').onclick=e=>{if(e.target===$('dpop'))shut()};
addEventListener('keydown',e=>{if(e.key==='Escape')shut()});
$('deco').onclick=()=>setEco(!eco);
$('doff').onclick=()=>CMDS.shutdown();
})();
</script>
'''

if __name__ == '__main__':
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        sys.exit('\nStopped.')
