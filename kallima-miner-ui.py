#!/usr/bin/env python3
"""
Kallima Miner UI: a small panel that shows your own Kallima (SYNTH testnet) miner.

You have a miner running from the Kallima quickstart. This shows its stats on your computer:
mining or not, block height, balance, wins and server health, in three retro looks.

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
  Optional: --port SSHPORT  --name PLAYER  --rent YYYY-MM-DD  --uninstall      (Windows: py instead of python3)

What it does
  Installs to ~/.kallima-miner-ui, adds a desktop icon and a kallima-miner-ui command, and opens in your
  browser on this computer only. It reads from your miner and installs and changes nothing there.
  The one change it can make is adding your public key to your server, if you choose that.

Keep private
  Private keys, passwords, invite words and recovery words. It never needs the last two.

Unofficial. Tested on Mac only. The whole program is in this file as plain text. MIT, (c) 2026 MouseTech.
"""
import argparse, os, re, shutil, struct, subprocess, sys, time, urllib.request, webbrowser, zlib
from datetime import date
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
    parser.add_argument('--rent', default='', help='YYYY-MM-DD, optional')
    parser.add_argument('--no-browser', action='store_true')
    parser.add_argument('--uninstall', action='store_true')
    args = parser.parse_args()
    if sys.version_info < (3, 8):
        sys.exit('Python 3.8 or newer is needed.')
    if args.uninstall:
        stop_panel()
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
    try:
        config['rent'] = date.fromisoformat(args.rent).isoformat() if args.rent else ''
    except ValueError:
        sys.exit('The rent date looks like YYYY-MM-DD.')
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

def ask_miner(config, action):
    script = (HERE / 'remote.py').read_text(encoding='utf-8')
    if config['mode'] == 'local':
        cmd = [sys.executable, '-I', '-', action]
    else:
        cmd = ssh_base(config) + ['python3 -I - ' + action]
    try:
        r = subprocess.run(cmd, input=script, capture_output=True, text=True, timeout=200)
        return json.loads(r.stdout)
    except FileNotFoundError:
        return {'error': 'SSH is not installed on this computer'}
    except (subprocess.TimeoutExpired, ValueError, OSError):
        return {'error': 'Could not reach your miner'}
'''

FILES['remote.py'] = r'''# Runs on the machine that mines. It only READS. Nothing is installed or changed there.
# Sent over SSH, or run directly if the miner is on this computer.
import hashlib, json, os, re, shutil, subprocess, sys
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

def main():
    action = sys.argv[1] if len(sys.argv) > 1 else 'status'
    if not Path('/proc').is_dir():
        return {'error': 'The miner needs Linux, and this machine is not running it'}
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
        return {'wins': js(run(base + ['join', 'history', '--wallet-home', home], 150))}
    if action == 'address':
        return {'address': (js(run(wallet + ['address'])) or {}).get('receiver')}
    miner = any(any(a.endswith('/miner/client.py') for a in p) and 'start' in p for p in procs)
    def up(name):
        return any(p and name in p[0] for p in procs)
    total, used, _ = shutil.disk_usage(str(HOME))
    mem = {l.split(':')[0]: int(l.split()[1]) for l in open('/proc/meminfo')}
    return {
        'network': 'kallima', 'paused': False,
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
from datetime import date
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
    print('This panel only READS from your own miner. Your answers stay on this computer.')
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
    while True:
        rent = ask('Optional: date your server rent is due, YYYY-MM-DD (Enter to skip)', old.get('rent', ''))
        try:
            config['rent'] = date.fromisoformat(rent).isoformat() if rent else ''
            break
        except ValueError:
            print('Use the form YYYY-MM-DD.')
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
LOCK = threading.Lock()
CONFIG = common.load()

def page():
    c = CONFIG
    shown = {'name': c['name'], 'rent': c.get('rent', ''),
             'login': 'ssh -i "%s" -p %d %s@%s' % (c['key'], c.get('port_ssh', 22), c['user'], c['host']) if c['mode'] == 'ssh' else ''}
    text = (HERE / 'index.html').read_text(encoding='utf-8')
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
        with LOCK:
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
.cmds dl{line-height:18px}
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
.tabs{display:flex;padding:8px 10px 0}.tabs span{padding:3px 14px;border:2px solid;border-color:#fff #404040 #c0c0c0 #fff;border-bottom:0}
#w-props .wb{margin:0 10px 10px;border:2px solid;border-color:#fff #404040 #404040 #fff}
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
#tbThemes{width:208px;flex:none}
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
#mini .body{flex:1;display:flex;flex-direction:column;justify-content:center;padding:4px 10px}
#miniState{font-size:20px;font-weight:700}
#mini small{display:block;margin-top:6px;font-size:11px}#mini b{display:block;font-size:22px;line-height:1.15;font-variant-numeric:tabular-nums}
#meter{display:flex;gap:2px;height:22px;margin-top:8px;padding:3px}#meter i{flex:1;visibility:hidden}#meter i.on{visibility:visible}
#miniFoot{font-size:11px;margin-top:5px;min-height:16px}
/* 80s: a small beige terminal */
.t-pc #mini{background:#0a1a0f;color:#59ff9a;border:10px solid #d6ccae;border-radius:14px;box-shadow:6px 8px 14px #0007,inset 0 0 26px #000;text-shadow:0 0 6px #59ff9a88;font-family:"SF Mono",Menlo,monospace}
.t-pc #miniTitle{font-size:11px;text-align:left;padding:3px 8px;border-bottom:1px solid #1f8f55}
.t-pc #mini::after{background:#8b8065;top:calc(100% + 9px)}
.t-pc #meter{border:1px solid #1f8f55}.t-pc #meter i{background:#59ff9a}
/* neon: arcade cabinet screen */
.t-neon #mini{background:#05010f;color:#7ffaff;border:3px solid #29f3ff;border-radius:14px 14px 8px 8px;box-shadow:0 0 18px #29f3ff88,inset 0 0 30px #000;text-shadow:0 0 8px #29f3ffaa;overflow:visible}
.t-neon #miniTitle{background:linear-gradient(#ffe259,#ff2fa0);color:#1a0433;text-shadow:none;font:italic 900 19px Impact,"Arial Black",sans-serif;letter-spacing:3px;padding:3px;border-radius:10px 10px 0 0}
.t-neon #mini::after{background:#140a2e;border:2px solid #29f3ff;border-top:0}
.t-neon #miniState{color:#ff6ee0;text-shadow:0 0 12px #ff3fd1;letter-spacing:2px}
.t-neon #mini.live #miniState{animation:blink 1.2s steps(1) infinite}@keyframes blink{60%{opacity:.35}}
.t-neon #mini small{color:#ffe259;letter-spacing:2px}.t-neon #mini b{font-family:"Courier New",monospace}
.t-neon #meter{align-items:flex-end}.t-neon #meter i{visibility:visible;background:linear-gradient(#ff3fd1,#29f3ff);height:3px;transition:height .2s}
@media (prefers-reduced-motion:reduce){.t-neon #mini.live #miniState{animation:none}}
#advice{font-weight:700;margin:2px 0}#advice.act{color:#ffcc55}
#mAdvice{margin-top:8px;padding:7px 10px;background:#ffffe1;border:1px solid #000;font-weight:700}
.cmds{height:348px}.tips{margin-top:8px;padding-top:6px;border-top:2px dashed #2a2a5566;font-size:12px;line-height:19px}.tips p{margin-bottom:3px}
.t-neon .tips{border-color:#29f3ff88}
@media (max-height:760px){.icons{flex-wrap:wrap;height:100%;gap:2px}#modern .icon{font-size:11px}.pi.big{width:30px;height:30px}}
#bootart{display:flex;align-items:center;justify-content:flex-start;gap:40px;flex-wrap:wrap;padding:0 28px;color:#c0c0c0}#bootart[hidden]{display:none}
#bootlogo{font:clamp(9px,1.4vw,18px)/1.15 Menlo,"SF Mono",Consolas,monospace}
</style>
</head>
<body>
<div id="wall"></div>
<div id="safe" hidden><div>It is now safe to close this window.<br><small>Your miner is not affected.</small></div></div>
<div id="themes"><button data-theme="pc">80s DOS</button><button data-theme="modern">RETRO 95</button><button data-theme="neon">NEON 84</button></div>
<main id="modern"><div id="boot" hidden><pre id="bios"></pre><div id="bootart" hidden><pre id="bootlogo" role="img" aria-label="MOUSE"></pre><canvas id="bootmouse" width="176" height="154" role="img" aria-label="A mouse in a mining helmet"></canvas></div><div id="splash95" hidden><div class="logo95"><i class="pi" data-pi="mouse"></i><h1>MouseTech<b>95</b></h1></div><div class="slide"></div></div></div><div id="desktop"><div class="icons"><button class="icon" data-open-win="readme"><i class="pi big" data-pi="note"></i><span>Read Me</span></button><button class="icon" data-open-win="computer"><i class="pi big" data-pi="pc"></i><span>My Computer</span></button><button class="icon" data-open-win="miner"><i class="pi big" data-pi="pick"></i><span>Kallima Miner</span></button><button class="icon" data-open-win="wallet"><i class="pi big" data-pi="bag"></i><span>Wallet</span></button><button class="icon" data-open-win="perf"><i class="pi big" data-pi="chart"></i><span>Performance</span></button><button class="icon" data-open-win="cmd"><i class="pi big" data-pi="term"></i><span>Command Prompt</span></button><button class="icon" data-cmd="guide"><i class="pi big" data-pi="help"></i><span>Guide</span></button><button class="icon" data-open-win="bin"><i class="pi big" data-pi="bin"></i><span>Recycle Bin</span></button></div><div class="brand95">MouseTech<b>95</b><small>Closing this window does not stop mining.</small></div><section class="win " id="w-readme" data-title="Read Me" data-icon="note" data-open="0" hidden><div class="tb"><i class="pi" data-pi="note"></i><span>Read Me</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="wb"><div class="drives" style="display:block"><p style="margin-bottom:8px">Type commands in the terminal, or click one, then press Enter.</p><p style="margin-bottom:8px">This panel only watches. Closing it changes nothing: your miner keeps going.</p></div></div></section><section class="win " id="w-miner" data-title="Kallima Miner" data-icon="pick" data-open="1" hidden><div class="tb"><i class="pi" data-pi="pick"></i><span>Kallima Miner</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="menu"><div class="m"><button class="mh">File</button><div class="dd" hidden><button data-cmd="status">Refresh</button><button data-cmd="shutdown">Shut Down...</button></div></div><div class="m"><button class="mh">Mining</button><div class="dd" hidden><button data-cmd="wins">Check wins</button></div></div><div class="m"><button class="mh">View</button><div class="dd" hidden><button data-open-win="props">Properties</button><button data-open-win="perf">Performance</button><button data-open-win="cmd">Command Prompt</button></div></div><div class="m"><button class="mh">Help</button><div class="dd" hidden><button data-cmd="help">Commands</button><button data-cmd="guide">Online guide</button></div></div></div><div class="toolbar"><button data-cmd="status"><i class="pi mid" data-pi="sync"></i>Refresh</button><button data-cmd="wins"><i class="pi mid" data-pi="bag"></i>Wins</button></div><div class="wb"><div class="row2"><i class="pi big" data-pi="pick"></i><div><h2 id="mState">Booting</h2><p id="mSub"></p></div><span class="pill" id="mPill">Connecting</span></div><small class="barlabel">Activity light (moves while mining, not progress)</small><div id="mBar" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div><p id="mAdvice">checking...</p></div><div class="sbar"><span>Block <b data-from="height"></b></span><span><b data-from="speed"></b> attempts/sec</span><span id="mChecked">not checked yet</span></div></section><section class="win " id="w-props" data-title="Properties" data-icon="gear" data-open="1" hidden><div class="tb"><i class="pi" data-pi="gear"></i><span>Properties</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="tabs"><span class="on">General</span></div><div class="wb"><dl><dt>Balance</dt><dd data-from="balance"></dd><dt>Recorded wins</dt><dd data-from="wins"></dd><dt>Block height</dt><dd data-from="height"></dd><dt>Last block</dt><dd data-from="age"></dd><dt>Node</dt><dd data-from="node"></dd><dt>Wallet</dt><dd data-from="wallet"></dd><dt>Miner</dt><dd data-from="miner"></dd><dt>Pool peer</dt><dd data-from="peer"></dd><dt>Server up</dt><dd data-from="uptime"></dd><dt>Disk used</dt><dd data-from="disk"></dd><dt>Rent due in</dt><dd data-from="rent"></dd></dl></div></section><section class="win " id="w-perf" data-title="Performance" data-icon="chart" data-open="1" hidden><div class="tb"><i class="pi" data-pi="chart"></i><span>Performance</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="wb"><div class="meters"><fieldset><legend>Processor</legend><div class="vbar"><i id="cpuFill"></i></div><b id="cpuVal">-</b></fieldset><fieldset><legend>Memory</legend><div class="vbar"><i id="memFill"></i></div><b id="memVal">-</b></fieldset><fieldset class="wide"><legend>Mining speed history</legend><div class="graph"><svg viewBox="0 0 300 80" preserveAspectRatio="none" role="img" aria-label="Recent mining speed"><polyline id="mChart" points=""/></svg></div></fieldset></div><div class="row1"><small>Now <b data-from="speed"></b>/sec</small><small id="mChartNote">Collecting readings...</small></div></div></section><section class="win " id="w-cmd" data-title="Command Prompt" data-icon="term" data-open="1" hidden><div class="tb"><i class="pi" data-pi="term"></i><span>Command Prompt</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="menu"><div class="m"><button class="mh">File</button><div class="dd" hidden><button data-cmd="cls">Clear screen</button></div></div><div class="m"><button class="mh">Edit</button><div class="dd" hidden><button data-cmd="login">Copy login</button><button data-cmd="address">Show address</button></div></div></div><div class="wb"><div class="cmdbox"><pre id="mTerm"></pre><div>C:\MOUSETECH&gt; <span id="mLine"></span><span class="cur">_</span></div></div></div></section><section class="win " id="w-computer" data-title="My Computer" data-icon="pc" data-open="0" hidden><div class="tb"><i class="pi" data-pi="pc"></i><span>My Computer</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="wb"><div class="drives"><div class="drive95"><i class="pi big" data-pi="disk"></i><b>Server (C:)</b><small><span data-from="disk"></span> full</small></div><div class="drive95"><i class="pi big" data-pi="pick"></i><b>Miner</b><small><span data-from="miner"></span></small></div><div class="drive95"><i class="pi big" data-pi="bag"></i><b>Wallet</b><small><span data-from="wallet"></span></small></div><div class="drive95"><i class="pi big" data-pi="globe"></i><b>Node</b><small><span data-from="node"></span></small></div></div><p class="status95">Server up <span data-from="uptime"></span>. Rent due in <span data-from="rent"></span>.</p></div></section><section class="win " id="w-wallet" data-title="Wallet" data-icon="bag" data-open="0" hidden><div class="tb"><i class="pi" data-pi="bag"></i><span>Wallet</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="wb"><small>Balance</small><h3 data-from="balance"></h3><p>Recorded wins: <b data-from="wins"></b></p><div class="btns"><button data-cmd="address">Show address</button><button data-cmd="wins">Check wins</button></div><p class="status95">Your recovery words are not stored in this panel.</p></div></section><section class="win " id="w-bin" data-title="Recycle Bin" data-icon="bin" data-open="0" hidden><div class="tb"><i class="pi" data-pi="bin"></i><span>Recycle Bin</span><button data-act="min" aria-label="Minimise">_</button><button data-act="max" aria-label="Maximise">&#9633;</button><button data-act="close" aria-label="Close">x</button></div><div class="wb"><div class="drives"></div><p class="status95">0 object(s)</p></div></section></div><div id="startMenu" hidden><div class="rail">MouseTech<b>95</b></div><div class="items"><button data-open-win="miner"><i class="pi" data-pi="pick"></i>Kallima Miner</button><button data-open-win="props"><i class="pi" data-pi="gear"></i>Properties</button><button data-cmd="login"><i class="pi" data-pi="key"></i>Copy login</button><button data-cmd="address"><i class="pi" data-pi="bag"></i>Wallet address</button><button data-cmd="help"><i class="pi" data-pi="help"></i>Help</button><button data-cmd="eco"><i class="pi" data-pi="gear"></i>Eco mode</button><button data-cmd="shutdown"><i class="pi" data-pi="off"></i>Shut Down...</button></div></div><div id="dlg" class="win active" role="alertdialog" aria-labelledby="dlgText" hidden><div class="tb"><span>Kallima Miner</span><button id="dlgX" aria-label="Close">x</button></div><div class="dbody"><i class="xicon">x</i><p id="dlgText"></p></div><button id="dlgOk">OK</button></div><nav class="taskbar"><button id="startBtn"><i class="pi" data-pi="mouse"></i>Start</button><span id="tasks"></span><span id="tbClock"></span><span id="tbThemes"></span></nav></main>
<div id="scene">
  <div id="mini">
    <div id="miniTitle">mining.exe</div>
    <div class="body">
      <div id="miniState">BOOTING</div>
      <small id="miniL1">Block</small><b id="miniBlock">-</b>
      <small id="miniL2">Attempts</small><b id="miniTries">-</b>
      <div id="meter" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i><i></i></div>
      <div id="miniFoot"></div>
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
      <div class="head"><span>MOUSETECH-DOS 3.3  (testnet)</span><span id="clock"></span></div>
      <div class="big" id="state">BOOTING</div>
      <div id="sub">dialling the server...</div>
      <div id="advice">checking...</div>
      <div class="bar" id="bar"></div>
      <div class="grid">
        <div><span>node</span><span id="node">-</span></div><div><span>balance</span><span id="balance">-</span></div>
        <div><span>wallet</span><span id="wallet">-</span></div><div><span>wins</span><span id="wins">checking...</span></div>
        <div><span>miner</span><span id="miner">-</span></div><div><span>speed</span><span id="speed">measuring...</span></div>
        <div><span>pool peer</span><span id="peer">-</span></div><div><span>server up</span><span id="uptime">-</span></div>
        <div><span>block</span><span id="height">-</span></div><div><span>disk used</span><span id="disk">-</span></div>
        <div><span>last block</span><span id="age">-</span></div><div><span>rent due</span><span id="rent">-</span></div>
      </div>
      <div id="term" aria-live="polite"></div>
      <div>C:\MOUSETECH&gt; <span id="line"></span><span class="cur">_</span></div>
    </div></div>
    <div class="badge">MouseTech 8086</div>
    <div class="power">TURBO <span class="led amber" id="busyled"></span> ONLINE <span class="led" id="led"></span><button class="off" id="off" title="Shut down" aria-label="Shut down">&#9211;</button></div>
  </div>
  <div class="board">
    <div class="card cmds"><b>COMMANDS</b><dl>
      <dt>HELP</dt><dd>list commands</dd><dt>STATUS</dt><dd>read the server</dd>
      <dt>WINS</dt><dd>blocks you won</dd>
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
const RENT=CFG.rent?new Date(CFG.rent+'T00:00:00'):null;
const rentText=()=>RENT?Math.ceil((RENT-Date.now())/864e5)+' days':'not set';
let booting=true, pausedNow=false, readAt=0, prev=null, mining=false, reading=false, working=false, typed='';
const api=async a=>(await fetch('/api/'+a,{method:'POST',headers:{'X-Token':TOKEN}})).json();
const wait=ms=>new Promise(r=>setTimeout(r,ms));
function say(text){const t=$('term');t.textContent+=text+'\n';t.scrollTop=t.scrollHeight}
function state(text,cls,sub){set('state',text);$('state').className='big '+cls;set('sub',sub)}
// one plain sentence on what is wrong and what to do about it
let tries={job:'',n:0,since:0};
function diagnose(s){
  if(!s)return[1,'The panel has stopped. Open Kallima Miner UI again.'];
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
  if(RENT&&RENT-Date.now()<7*864e5)return[1,'Your server rent is due within a week.'];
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
    const y=s.sync;
    set('node',s.node?'running':'STOPPED');
    set('wallet',!s.wallet?'STOPPED':y&&y.synchronized?'synced':'syncing');
    set('miner',s.miner?'running':'stopped');
    set('peer',y&&y.approved_peer_connected?'connected':'not connected');
    set('height',y?y.height.toLocaleString():'-');
    set('age',y?Math.round(y.head_age_seconds/60)+' min ago':'-');
    set('balance',s.balance?(s.balance.confirmed_unspent_zat/1e8).toFixed(4)+' SYNTH':'-');
    set('disk',s.disk+'%');
    for(const k of ['cpu','mem'])if(s[k]!==undefined){$(k+'Fill').style.height=s[k]+'%';set(k+'Val',s[k]+'%')}
    set('uptime',Math.floor(s.uptime/86400)+'d '+Math.floor(s.uptime%86400/3600)+'h');
    if(m){const n={job:m[1],n:+m[2],t:Date.now()};
      if(prev&&prev.job===n.job&&n.n>prev.n)set('speed',Math.round((n.n-prev.n)*1000/(n.t-prev.t))+' / sec');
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
let eco=false,ecoAsk=false;try{eco=!!localStorage.getItem('rig-eco')}catch(e){}
let timer=0,turn=0;
function schedule(){clearTimeout(timer);const mine=++turn;timer=setTimeout(async()=>{await refresh();if(mine===turn)schedule()},eco?60000:20000)}
function setEco(on){eco=on;ecoAsk=false;try{localStorage.setItem('rig-eco',on?'1':'')}catch(e){}schedule()}
const CMDS={
  help:()=>say('STATUS  WINS  BALANCE  ADDRESS\nLOGIN  GUIDE  THEME  ECO  CLS  SHUTDOWN\nType commands in the terminal, or click one, then press Enter.'),
  status:()=>job('reading the server...',async()=>{await refresh();say('done.')}),
  balance:()=>job('counting the pennies...',async()=>{await refresh();say('balance: '+$('balance').textContent)}),
  wins:()=>job('asking the pool...',async()=>{const r=need(await api('wins'));if(!r.wins)return say('could not check, try later.');set('wins',String(r.wins.recorded_awards));say(r.wins.recorded_awards?'WINS: '+r.wins.recorded_awards+'  '+JSON.stringify(r.wins.states):'no wins yet. keep digging.')}),
  address:()=>job('fetching your address...',async()=>{const r=need(await api('address'));if(!r.address)return say('could not read it, try later.');const t=$('term'),before=t.textContent;say(r.address+'\n(private. hides in 60 seconds)');setTimeout(()=>{t.textContent=t.textContent.replace(r.address,'[address hidden]')},60000)}),
  login:()=>{if(!LOGIN)return say('your miner is on this computer, no login needed.');say('in Terminal:\n'+LOGIN);navigator.clipboard&&navigator.clipboard.writeText(LOGIN).then(()=>say('(copied)'),()=>{})},
  guide:()=>{window.open('https://synthetics.money/docs/mining/kallima','_blank','noopener')},
  eco:()=>{ecoAsk=true;say(eco?'Turn eco mode off and check every 20 seconds again?\nPress ENTER to confirm.':'Enter eco mode to save CPU on your miner?\nPress ENTER to confirm.')},
  cls:()=>set('term',''),
  theme:()=>{const next=THEMES[(THEMES.indexOf(theme)+1)%THEMES.length];setTheme(next);say('look: '+{pc:'80s DOS',modern:'RETRO 95',neon:'NEON 84'}[next])},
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
[['HELP','help'],['STATUS','status'],['WINS','wins'],['BALANCE','balance'],['ADDRESS','address'],['LOGIN','login'],['GUIDE','guide'],['THEME','theme'],['CLS','cls']]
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
    sprite(pen,RUNNER[(f>>1)%2],x,4,6);await wait(46)}
  pen.clearRect(0,0,660,54)}
async function intro(){await wait(300);await drawSplash();await wait(500);const cmd='RUN MINING.EXE';
  for(let i=1;i<=cmd.length&&booting;i++){set('introline',cmd.slice(0,i));const cap=caps[cmd[i-1]];if(cap){cap.classList.add('down');setTimeout(()=>cap.classList.remove('down'),90)}await wait(80)}
  await wait(250);await scurry();await wait(300);endIntro()}
$('intro').onclick=endIntro;
addEventListener('keydown',e=>{if(e.metaKey||e.ctrlKey||e.altKey)return;if(booting){e.preventDefault();endIntro();return}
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
let step=0;
setInterval(()=>{step++;let s='';
  if(theme==='pc'){const n=mining?step%31:0;s='['+'\u2588'.repeat(n)+'\u2591'.repeat(30-n)+'] '+(mining?'searching for a block':'stopped')}
  else for(let i=0;i<64;i++)s+=mining?'.:+*#'[Math.random()*5|0]:'.';
  set('bar',s)},180);
setInterval(()=>{set('clock',(eco?'ECO: every 60s':'every 20s')+'  |  '+(readAt?'checked '+Math.round((Date.now()-readAt)/1000)+'s ago':'not checked yet'))},1000);
set('rent',rentText());
say('MouseTech BIOS v1.0   640K OK\nType HELP, or click a key.');
extrude(document.querySelector('.mat'),6,232,45,22);
setInterval(()=>$('hdd').classList.toggle('on',(reading||working||mining)&&Math.random()>.5),130);
const THEMES=['pc','modern','neon'];let theme='pc';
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
  await wait(3200);if(!on())return;
  // 3. flick to the MouseTech 95 screen, then the desktop
  $('splash95').hidden=false;await wait(1500);if(on())box.hidden=true}
function setTheme(name){theme=THEMES.includes(name)?name:'pc';document.body.className='t-'+theme;
  document.querySelectorAll('#themes button').forEach(b=>b.className=b.dataset.theme===theme?'on':'');
  try{localStorage.setItem('rig-theme',theme)}catch(e){}
  if(theme==='modern')endIntro();else $('boot').hidden=true;
  const m=document.querySelector('.monitor'),k=document.querySelector('.kbd');
  if(theme==='pc'){extrude(m,16,43,22,62);extrude($('tower'),14,43,22,60);extrude(k,13,43,22,56)}
  else if(theme==='neon'){extrude(m,16,265,70,26);extrude($('tower'),14,265,70,26);extrude(k,13,265,70,26)}}
document.querySelectorAll('#themes button').forEach(b=>b.onclick=()=>{b.blur();setTheme(b.dataset.theme)});
let saved;try{saved=localStorage.getItem('rig-theme')}catch(e){}
setTheme(saved==='mine'?'modern':saved);
if(theme==='modern')boot95(); // start-ups play on page load only, never on switching
// the modern view mirrors the same readings and runs the same commands
document.querySelectorAll('#modern [data-cmd]').forEach(b=>b.onclick=()=>{b.blur();const c=b.dataset.cmd;say('> '+c.toUpperCase());CMDS[c]()});
let speeds=[];let lastRead=0;
try{speeds=JSON.parse(localStorage.getItem('rig-speeds'))||[]}catch(e){}
function mirror(){
  const state=$('state').textContent,nice=state.charAt(0)+state.slice(1).toLowerCase();
  set('mState',nice);set('mAdvice',$('advice').textContent);set('mSub',$('sub').textContent);set('mChecked',$('clock').textContent);
  const tone=state==='MINING'?'ok':state==='PAUSED'||state==='WAITING'?'warn':state==='BOOTING'?'':'bad';
  $('mPill').className='pill '+tone;set('mPill',tone==='ok'?'Live':tone==='warn'?'Holding':tone?'Attention':'Connecting');
  document.querySelectorAll('#modern [data-from]').forEach(n=>{const v=$(n.dataset.from).textContent;n.textContent=/^(type|checking|measuring)/.test(v)?'-':v.replace(' / sec','')});
  const t=$('mTerm');if(t.textContent!==$('term').textContent){t.textContent=$('term').textContent;t.scrollTop=t.scrollHeight}
  set('mLine',$('line').textContent);
  side(state);
  const rate=parseInt($('speed').textContent);
  if(readAt!==lastRead){lastRead=readAt;if(mining&&rate){speeds.push(rate);if(speeds.length>120)speeds.shift();try{localStorage.setItem('rig-speeds',JSON.stringify(speeds))}catch(e){}}}
  if(speeds.length>1){const top=Math.max(...speeds)*1.2;
    $('mChart').setAttribute('points',speeds.map((v,i)=>(i*300/(speeds.length-1)).toFixed(1)+','+(80-v/top*80).toFixed(1)).join(' '));set('mChartNote','Average '+Math.round(speeds.reduce((a,b)=>a+b)/speeds.length)+'/sec, best '+Math.max(...speeds)+'/sec')}
}
setInterval(mirror,250);
setInterval(()=>set('tbClock',new Date().toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})),1000);
// side screen: same readings, dressed for the theme. The meter shows activity, not progress towards a block.
let beat=0;
function side(state){
  beat++;const arcade=theme==='neon',tries=$('sub').textContent.match(/([\d,]+) attempts/),wins=parseInt($('wins').textContent)||0;
  set('miniTitle',arcade?'KALLIMA':'mining.exe');
  set('miniState',arcade?(mining?'NOW MINING':state==='PAUSED'?'GAME PAUSED':state):(mining?'Searching...':state.charAt(0)+state.slice(1).toLowerCase()));
  set('miniL1',arcade?'STAGE (BLOCK)':'Block');set('miniL2',arcade?'SCORE (ATTEMPTS)':'Attempts on this job');
  set('miniBlock',$('height').textContent);set('miniTries',tries?tries[1]:'-');
  set('miniFoot',arcade?'CREDITS '+wins:'Recorded wins: '+wins);
  document.querySelectorAll('#meter i').forEach((c,n)=>{
    if(arcade){c.className='';c.style.height=(mining?3+Math.round(Math.random()*15):3)+'px'}
    else{c.style.height='';c.className=mining&&n<beat%15?'on':''}});
  $('mini').className=mining?'live':'';
  document.querySelectorAll('#mBar i').forEach((c,n)=>{c.className=mining&&n<beat%27?'on':''})}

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
const winEls=[...document.querySelectorAll('#desktop .win')];let topZ=10,moved=false;
const isOpen=w=>w.dataset.open==='1';
function tasks(){const bar=$('tasks');bar.innerHTML='';winEls.filter(isOpen).forEach(w=>{const b=document.createElement('button');
  b.innerHTML='<i class="pi">'+pixels(ICONS[w.dataset.icon])+'</i>'+w.dataset.title;b.className=w.classList.contains('active')&&!w.hidden?'on':'';
  b.onclick=()=>{if(w.classList.contains('active')&&!w.hidden){w.hidden=true;tasks()}else front(w)};bar.appendChild(b)})}
function front(w){w.dataset.open='1';w.hidden=false;w.style.zIndex=++topZ;winEls.forEach(o=>o.classList.toggle('active',o===w));tasks()}
const openWin=id=>front($('w-'+id));
function place(w,x,y,wd,h){Object.assign(w.style,{left:x+'px',top:y+'px',width:wd+'px',height:h?h+'px':''})}
function arrange(){const W=Math.max(innerWidth,600),H=Math.max(innerHeight-36,420),k=Math.max(.85,Math.min(W/1190,H/740,1.35)),
  put=(id,x,y,wd,h)=>{const w=Math.min(Math.round(wd*k),innerWidth-110),tall=h?Math.min(Math.round(h*k),innerHeight-60):0;
    place($('w-'+id),Math.max(0,Math.min(Math.round(x*k),innerWidth-w-6)),Math.max(0,Math.min(Math.round(y*k),innerHeight-36-(tall||300))),w,tall)};
  put('miner',150,36,540,0);put('props',720,80,320,0);put('cmd',150,440,470,250);put('perf',600,420,500,270);
  put('computer',200,120,520,320);put('readme',260,160,380,300);put('wallet',560,180,400,300);put('bin',420,240,500,300)}
winEls.forEach(w=>{
  w.hidden=!isOpen(w);
  w.addEventListener('pointerdown',()=>{if(!w.classList.contains('active'))front(w)});
  const bar=w.querySelector('.tb');
  const maximise=()=>{if(w.restore){w.style.cssText=w.restore;w.restore=null}else{w.restore=w.style.cssText;place(w,0,0,innerWidth,innerHeight-36)}front(w)};
  bar.addEventListener('dblclick',maximise);
  bar.addEventListener('pointerdown',e=>{if(e.target.closest('button')||w.restore)return;const dx=e.clientX-w.offsetLeft,dy=e.clientY-w.offsetTop;
    const move=m=>{moved=true;w.style.left=Math.max(-100,Math.min(innerWidth-60,m.clientX-dx))+'px';w.style.top=Math.max(0,Math.min(innerHeight-70,m.clientY-dy))+'px'};
    const up=()=>{removeEventListener('pointermove',move);removeEventListener('pointerup',up)};addEventListener('pointermove',move);addEventListener('pointerup',up)});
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
arrange();front($('w-miner'));

set('who',CFG.name);set('who2',CFG.name);
intro();refresh();
// check every 20 seconds, or every 60 in eco mode to save CPU on the miner
schedule();
async function quietWins(){try{
  let last;try{last=JSON.parse(localStorage.getItem('rig-wins'))}catch(e){}
  if(last&&Date.now()-last.at<600000)return set('wins',last.n);
  const r=await api('wins');if(!r.wins)return set('wins','type WINS');
  const n=String(r.wins.recorded_awards);set('wins',n);try{localStorage.setItem('rig-wins',JSON.stringify({n,at:Date.now()}))}catch(e){}
}catch(e){set('wins','type WINS')}}
quietWins();setInterval(quietWins,600000);
</script>
</body>
</html>
'''

if __name__ == '__main__':
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        sys.exit('\nStopped.')
