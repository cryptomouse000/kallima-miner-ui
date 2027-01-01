# Kallima Miner UI

A small panel by MouseTech that shows your own Kallima (SYNTH testnet) miner: mining or not, speed, balance, wins and server health. Four looks: 80s DOS, Retro 95, Neon 84 and a Modern dashboard with five colour tones.

Unofficial. View only. Tested on Mac only; Linux and Windows are untested.

## What you need
- A miner already running from the [Kallima quickstart](https://synthetics.money/docs/mining/kallima). Mining needs an invite; this panel never asks for it.
- Python 3.8 or newer on the computer you want to see it on.
- The miner either on that computer (Linux), or on a server you can reach with SSH.
- A name to show on screen. Any nickname; only the panel uses it.
- For a server: its IP address. The setup looks in your terminal history for how you have logged in to that address (the username and key), and asks if it cannot find it. The username is the **account on the server your miner runs under** (the word before the `@` when you log in to it), not a nickname. Kallima does not run as `root`, so it is not `root`, even if your server provider's email says so. It is the account you made when following the quickstart. If you only have a password, the setup can make a key; you type the password in your own terminal.

## Get it
```
git clone --branch v1.5.0 --depth 1 https://github.com/cryptomouse000/kallima-miner-ui.git
cd kallima-miner-ui
```
Git may say "detached HEAD". That is expected, as you selected a release.

## Run it
```
python3 kallima-miner-ui.py
```
It asks whether your miner is on this computer or a server, then for what it needs. On Windows use `py` instead of `python3`.

You can also give the answers in one line:
```
python3 kallima-miner-ui.py --local --name NICKNAME
python3 kallima-miner-ui.py --host IP --user USERNAME --key KEYNAME --name NICKNAME
```
If your server uses an SSH port other than 22, add `--port NUMBER`:
```
python3 kallima-miner-ui.py --host IP --user USERNAME --key KEYNAME --name NICKNAME --port NUMBER
```

## Update it
Download the new version (the `git clone` line above, into a new folder), then run:
```
python3 kallima-miner-ui.py --update
```
Your settings are kept. Reload the page if it is already open.

If an AI agent set it up for you, you can ask it: "Update Kallima Miner UI to the latest release from https://github.com/cryptomouse000/kallima-miner-ui, following its README."

## What it shows
- Speed now, best and average, and a chart of the last hour or day.
- Wins, what has been paid and what is waiting, balance, and how often to expect a win.
- The last find (a proof the pool accepted; not every one becomes a win).
- Node, wallet, miner and pool link, and the server's processor, memory and disk.

## Open it again
Use the **Kallima Miner UI** icon on your desktop, or run `~/.local/bin/kallima-miner-ui`. Close it with `SHUTDOWN` in the panel. Closing it does not affect your miner.

## Load on your miner
While the panel is open it checks your miner every 20 seconds. On a small server, type `eco` and press Enter to confirm, which checks every 60 seconds instead. Typing `eco` again and pressing Enter turns it off. The screen shows the current rate. The speed recorder (below) also reads the miner's status file once a minute.

## Remove it
```
python3 kallima-miner-ui.py --uninstall
```
This also removes the speed recorder from your miner.

## What it touches
- It installs to `~/.kallima-miner-ui` on your computer and opens in your browser, on that computer only.
- It reads from your miner. It never touches the miner, node or wallet.
- It adds one thing there: a speed recorder, so the speed chart fills while the panel is closed. It is a small script in `~/.kallima-speed`, run once a minute by cron, keeping the last 24 hours. Add `--no-recorder` to skip it.
- If you choose, it adds your public key to your server.
- Your details stay on your computer. Nothing is sent to the author.

## Keep private
Private keys, passwords, invite words and recovery words. The panel never needs the last two.

The whole program is one plain text file, so you can read it before running it.
