# Deploying Pixelbones Bot to an Ubuntu/Debian VPS

Step-by-step guide to get the bot running on a Linux VPS and keep it online 24/7.

> **Security first:** Your bot token is a password. If it has ever been shared or
> posted anywhere, reset it in the Discord Developer Portal (Bot → Reset Token)
> before deploying. Never commit `.env` to git.

---

## 1. Install the basics on the VPS

From Windows PowerShell, SSH into the server:

```powershell
ssh youruser@YOUR_SERVER_IP
```

On the server, install Python, pip, virtual environments, git, and an editor:

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 python3-venv python3-pip git nano
```

---

## 2. Get the code onto the server

From your **Windows PC** (a new PowerShell window, not the SSH session), upload
the folder. This copies everything under the project directory:

```powershell
scp -r "D:\PYTHON\pixelbones-bot V0.01" youruser@YOUR_SERVER_IP:~/pixelbones-bot
```

If `scp` is not available, use WinSCP or FileZilla instead — connect over SFTP
and drag the folder into `/home/youruser/`.

Back in the SSH session, confirm it arrived:

```bash
ls ~/pixelbones-bot
```

---

## 3. Create the virtual environment and install dependencies

```bash
cd ~/pixelbones-bot
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

---

## 4. Create the `.env` file on the server

Do this on the server so the file has clean permissions:

```bash
nano .env
```

Put exactly one line (use your token):

```
DISCORD_TOKEN=your-real-token-here
```

Save with `Ctrl+O`, press `Enter`, then exit with `Ctrl+X`.

---

## 5. Test it runs

```bash
python main.py
```

You should see `Pixelbones Bot is online as ...` and a line about synced slash
commands. Press `Ctrl+C` to stop.

If it exits immediately, read the printed `.env` path / token mask — it tells
you what is missing.

---

## 6. Make it stay online 24/7 (systemd)

This auto-starts the bot on boot and restarts it if it ever crashes.

Create the service file:

```bash
sudo nano /etc/systemd/system/pixelbones.service
```

Paste the following (replace `youruser` with your actual Linux username — check
it with `whoami`):

```ini
[Unit]
Description=Pixelbones Discord Bot
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=youruser
WorkingDirectory=/home/youruser/pixelbones-bot
ExecStart=/home/youruser/pixelbones-bot/venv/bin/python /home/youruser/pixelbones-bot/main.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Save and exit, then enable and start it:

```bash
sudo systemctl daemon-reload
sudo systemctl enable pixelbones
sudo systemctl start pixelbones
```

---

## 7. Verify

```bash
sudo systemctl status pixelbones
```

Look for `active (running)`. For live logs:

```bash
journalctl -u pixelbones -f
```

---

## 8. Common maintenance commands

| Task              | Command                                |
| ----------------- | -------------------------------------- |
| Restart the bot   | `sudo systemctl restart pixelbones`    |
| Stop the bot      | `sudo systemctl stop pixelbones`       |
| Start the bot     | `sudo systemctl start pixelbones`      |
| View live logs    | `journalctl -u pixelbones -f`          |
| View recent logs  | `journalctl -u pixelbones -n 100`      |

---

## Notes

- **Data:** `data/*.db` and `assets.json` are uploaded with the folder, so
  existing data carries over. If a database is missing, the bot recreates it on
  first run.
- **Intents:** In the Discord Developer Portal, turn on **Server Members Intent**
  and **Message Content Intent**, or login will fail.
- **Updates later:** re-run the `scp` command to push changed files, then run
  `sudo systemctl restart pixelbones`.
