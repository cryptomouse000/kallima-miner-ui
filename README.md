# Kallima Miner UI

A small panel by MouseTech that shows your own Kallima (SYNTH testnet) miner: mining or not, block height, balance, wins and server health, in three retro looks (80s DOS, Retro 95, Neon 84).

Unofficial. View only. Tested on Mac only; Linux and Windows are untested.

## What you need
- A miner already running from the [Kallima quickstart](https://synthetics.money/docs/mining/kallima).
- Python 3.8 or newer on the computer you want to see it on.
- The miner either on that computer (Linux), or on a server you can reach with SSH.
- For a server: its IP address, the username you mine under, and an SSH key that logs in to it. If you only have a password, the setup can make a key; you type the password in your own terminal.

## Get it
```
git clone --branch v1.0.0 --depth 1 https://github.com/cryptomouse000/kallima-miner-ui.git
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
python3 kallima-miner-ui.py --local
python3 kallima-miner-ui.py --host IP --user USERNAME --key KEYNAME
```

## Open it again
Use the **Kallima Miner UI** icon on your desktop, or the `kallima-miner-ui` command. Close it with `SHUTDOWN` in the panel. Closing it does not affect your miner.

## Remove it
```
python3 kallima-miner-ui.py --uninstall
```

## What it touches
- It installs to `~/.kallima-miner-ui` on your computer and opens in your browser, on that computer only.
- It reads from your miner. It installs and changes nothing there. The one exception: adding your public key to your server, if you choose that.
- Your details stay on your computer. Nothing is sent to the author.

## Keep private
Private keys, passwords, invite words and recovery words. The panel never needs the last two.

The whole program is one plain text file, so you can read it before running it.
