#!/bin/bash
# One-time setup on the EC2 server (run as root, e.g. via SSM). Idempotent; does not touch the arb bots.
set -euo pipefail
H=/home/ubuntu; APP=$H/strategy_lab; U="sudo -u ubuntu"

# 1. 2 GB swap: the server has 1.9 GB RAM and no swap; IB Gateway (Java) needs ~500-700 MB.
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q /swapfile /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi
sysctl -qw vm.swappiness=10

# 2. system packages: virtual display + libraries the Gateway GUI needs, Python venv
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q --no-install-recommends xvfb unzip python3-venv libxtst6 libxrender1 libxi6 libxrandr2 fontconfig

# 3. code + Python environment
$U bash -c "[ -d $APP ] || git clone -q https://github.com/stger040/strategy_lab $APP; cd $APP && git pull -q"
$U bash -c "[ -d $H/paper-venv ] || python3 -m venv $H/paper-venv; $H/paper-venv/bin/pip install -q -r $APP/paper/requirements.txt"
chmod +x $APP/paper/*.sh

# 4. IB Gateway (stable, bundled Java) into ~/Jts/ibgateway/<version>
if [ ! -f $H/Jts/ibgateway/VERSION ]; then
  # /tmp is a small RAM disk on this server: download and unpack on the main disk instead
  T=$H/.cache/ibgw-install; $U mkdir -p $T
  $U curl -fsSLo $T/ibgw.sh https://download2.interactivebrokers.com/installers/ibgateway/stable-standalone/ibgateway-stable-standalone-linux-x64.sh
  chmod +x $T/ibgw.sh
  $U env TMPDIR=$T INSTALL4J_TEMP=$T $T/ibgw.sh -q -dir $H/Jts/ibgateway/_new
  rm -rf $T
  VER=$(ls $H/Jts/ibgateway/_new/jars | sed -n 's/^twslaunch-\([0-9]*\)\.jar$/\1/p' | head -1)
  [ -n "$VER" ] || { echo "could not detect Gateway version"; ls $H/Jts/ibgateway/_new/jars; exit 1; }
  rm -rf $H/Jts/ibgateway/$VER && mv $H/Jts/ibgateway/_new $H/Jts/ibgateway/$VER
  echo $VER > $H/Jts/ibgateway/VERSION && chown -R ubuntu:ubuntu $H/Jts
fi

# 5. IBC (logs in automatically, keeps the Gateway running)
if [ ! -d /opt/ibc ]; then
  URL=$(curl -fsSL https://api.github.com/repos/IbcAlpha/IBC/releases/latest | grep -o 'https://[^"]*IBCLinux[^"]*\.zip' | head -1)
  curl -fsSLo $H/.cache/ibc.zip "$URL" && mkdir -p /opt/ibc && unzip -oq $H/.cache/ibc.zip -d /opt/ibc && rm -f $H/.cache/ibc.zip
  chmod +x /opt/ibc/*.sh /opt/ibc/scripts/*.sh
fi

# 6. systemd: virtual display, gateway, and the trader timer (12:40 and 15:38 ET; the trader only acts
#    10-25 minutes before that day's close, so the 12:40 run covers 1pm half-days).
cat > /etc/systemd/system/xvfb.service <<UNIT
[Unit]
Description=Virtual display for IB Gateway
[Service]
User=ubuntu
ExecStart=/usr/bin/Xvfb :99 -screen 0 1024x768x16 -nolisten tcp
Restart=always
[Install]
WantedBy=multi-user.target
UNIT
cat > /etc/systemd/system/ibgateway.service <<UNIT
[Unit]
Description=IB Gateway (paper) under IBC
After=xvfb.service network-online.target
Requires=xvfb.service
[Service]
User=ubuntu
ExecStart=$APP/paper/ibgw-start.sh
Restart=always
RestartSec=60
[Install]
WantedBy=multi-user.target
UNIT
cat > /etc/systemd/system/paper-trader.service <<UNIT
[Unit]
Description=QQQ regime-switching paper trader
[Service]
Type=oneshot
TimeoutStartSec=600
User=ubuntu
WorkingDirectory=$APP
Environment=TZ=America/Chicago
ExecStart=/bin/bash -c '$H/paper-venv/bin/python -m paper.trader >> $H/paper-logs/trader.log 2>&1'
UNIT
cat > /etc/systemd/system/paper-trader.timer <<UNIT
[Unit]
Description=Run the paper trader before the close
[Timer]
OnCalendar=Mon..Fri 12:40 America/New_York
OnCalendar=Mon..Fri 15:38 America/New_York
OnCalendar=Mon..Fri 16:20 America/New_York
[Install]
WantedBy=timers.target
UNIT
cat > /etc/systemd/system/paper-health.service <<UNIT
[Unit]
Description=IB Gateway health check (restarts the Gateway if its API does not answer)
[Service]
Type=oneshot
TimeoutStartSec=400
User=ubuntu
WorkingDirectory=$APP
Environment=TZ=America/Chicago
ExecStart=/bin/bash -c '$H/paper-venv/bin/python -m paper.trader --health >> $H/paper-logs/health.log 2>&1'
UNIT
cat > /etc/systemd/system/paper-health.timer <<UNIT
[Unit]
Description=Check IB Gateway before each trading run and after the nightly restart
[Timer]
OnCalendar=Mon..Fri 09:00 America/New_York
OnCalendar=Mon..Fri 12:30 America/New_York
OnCalendar=Mon..Fri 15:25 America/New_York
[Install]
WantedBy=timers.target
UNIT
# the trader/health check (user ubuntu) may restart the Gateway, and nothing else
echo 'ubuntu ALL=(root) NOPASSWD: /usr/bin/systemctl restart ibgateway' > /etc/sudoers.d/paper-ibgateway
chmod 440 /etc/sudoers.d/paper-ibgateway && visudo -cf /etc/sudoers.d/paper-ibgateway
$U mkdir -p $H/paper-logs
systemctl daemon-reload
systemctl enable --now xvfb.service paper-health.timer
echo "setup done. Gateway version $(cat $H/Jts/ibgateway/VERSION)."
