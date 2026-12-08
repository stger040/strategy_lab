#!/bin/bash
# Starts IB Gateway (paper mode) under IBC. Run by the ibgateway systemd service as user ubuntu.
# Credentials come from ~/ibc/credentials (lines IB_USER=... and IB_PASS=..., chmod 600) or, if that
# file is absent, from AWS SSM Parameter Store: /strategy-lab/ib-paper/username and .../password.
# They are written only into ~/ibc/config.ini (chmod 600). Nothing secret is ever in the repo.
set -euo pipefail
H=/home/ubuntu
VER=$(cat $H/Jts/ibgateway/VERSION)
mkdir -p $H/ibc && chmod 700 $H/ibc
if [ -f $H/ibc/credentials ]; then
  source $H/ibc/credentials
else
  read -r IB_USER IB_PASS < <($H/paper-venv/bin/python - <<'PY'
import boto3
s = boto3.client("ssm", region_name="us-east-1")
g = lambda n: s.get_parameter(Name=n, WithDecryption=True)["Parameter"]["Value"]
print(g("/strategy-lab/ib-paper/username"), g("/strategy-lab/ib-paper/password"))
PY
)
fi
umask 077
cat > $H/ibc/config.ini <<INI
IbLoginId=$IB_USER
IbPassword=$IB_PASS
TradingMode=paper
AcceptNonBrokerageAccountWarning=yes
ReadOnlyApi=no
OverrideTwsApiPort=4002
AcceptIncomingConnectionAction=reject
ExistingSessionDetectedAction=primary
AutoRestartTime=11:45 PM
BypassOrderPrecautions=yes
CommandServerPort=0
INI
unset IB_PASS
export DISPLAY=:99
exec /opt/ibc/scripts/ibcstart.sh "$VER" --gateway --mode=paper --tws-path=$H/Jts \
  --tws-settings-path=$H/Jts --ibc-path=/opt/ibc --ibc-ini=$H/ibc/config.ini
