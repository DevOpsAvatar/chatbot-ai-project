#!/usr/bin/env bash
# Run before terraform apply and any time kubectl or aws starts timing out (hotspots).
# Checks: not root, clock, DNS stability, public IP vs my_ip_cidr, backend reachability.
cd "$(dirname "$0")/../terraform" || exit 1
ok(){ echo "OK    $*"; }; bad(){ echo "FAIL  $*"; FAIL=1; }
FAIL=0

ARN=$(aws sts get-caller-identity --query Arn --output text 2>/dev/null)
[ -z "$ARN" ] && bad "aws sts failed (credentials, DNS or clock)" || { echo "$ARN" | grep -q ':root$' && bad "using ROOT credentials: use your IAM user" || ok "identity is not root"; }

SKEW=$(python3 - <<'PY'
import email.utils,subprocess,time
h=subprocess.run(["curl","-sI","--max-time","8","https://sts.us-east-1.amazonaws.com"],capture_output=True,text=True).stdout
d=[l for l in h.splitlines() if l.lower().startswith("date:")]
print(int(abs(time.time()-email.utils.parsedate_to_datetime(d[0][5:].strip()).timestamp())) if d else "none")
PY
)
if [ "$SKEW" = none ]; then bad "could not read AWS time (network?)"; elif [ "$SKEW" -gt 60 ]; then bad "clock off by ${SKEW}s: run 'sudo timedatectl set-ntp true'"; else ok "clock skew ${SKEW}s"; fi

N=0; for i in $(seq 1 15); do getent hosts sts.us-east-1.amazonaws.com >/dev/null && getent hosts s3.us-east-1.amazonaws.com >/dev/null || N=$((N+1)); done
[ "$N" -eq 0 ] && ok "DNS 15/15" || bad "DNS failed $N/15 lookups: set DNS 1.1.1.1 8.8.8.8 on your connection (nmcli) and reconnect once"

NOW=$(curl -s --max-time 8 https://checkip.amazonaws.com | tr -d '[:space:]')
CFG=$(grep -E '^\s*my_ip_cidr' terraform.tfvars 2>/dev/null | sed -E 's/.*"([^"]+)".*/\1/')
if [ -z "$NOW" ]; then bad "could not get public IP"
elif [ "$CFG" = "$NOW/32" ]; then ok "public IP matches my_ip_cidr"
else bad "public IP is $NOW but my_ip_cidr is $CFG: edit terraform.tfvars, then 'terraform apply -target=module.eks' (or full apply)"; fi

if [ -f backend.hcl ]; then B=$(sed -E 's/.*"([^"]+)".*/\1/' <(grep bucket backend.hcl)); aws s3api head-bucket --bucket "$B" 2>/dev/null && ok "state bucket reachable" || bad "state bucket $B not reachable"; else bad "backend.hcl missing"; fi
[ -f errored.tfstate ] && bad "errored.tfstate present: run 'terraform state push errored.tfstate' first"
echo; [ $FAIL -eq 0 ] && echo "PRE-FLIGHT PASSED" || { echo "FIX THE FAIL LINES FIRST"; exit 1; }
