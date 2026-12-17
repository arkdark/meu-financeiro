#!/usr/bin/env bash
set -euo pipefail
export DEBIAN_FRONTEND=noninteractive

if ! command -v fail2ban-client >/dev/null 2>&1; then
  sudo apt-get update -y >/tmp/f2b-apt.log 2>&1
  sudo apt-get install -y fail2ban >/tmp/f2b-apt2.log 2>&1
fi

# Nginx: trust localhost reverse proxy (Cloudflare Tunnel) for real client IP.
sudo tee /etc/nginx/conf.d/realip-cloudflared.conf >/dev/null <<'NG'
# Trust local tunnel/reverse proxy so $remote_addr reflects real client.
set_real_ip_from 127.0.0.1;
set_real_ip_from ::1;
real_ip_header CF-Connecting-IP;
real_ip_recursive on;
NG

sudo nginx -t
sudo systemctl reload nginx

# Fail2ban jails
sudo tee /etc/fail2ban/jail.d/meu-financeiro.local >/dev/null <<'JAIL'
[DEFAULT]
bantime  = 1h
findtime = 10m
maxretry = 5
backend = systemd
ignoreip = 127.0.0.1/8 ::1

[sshd]
enabled  = true
port     = ssh
maxretry = 5
bantime  = 2h

[nginx-http-auth]
enabled = true
port    = http,https
logpath = /var/log/nginx/error.log

[nginx-botsearch]
enabled  = true
port     = http,https
logpath  = /var/log/nginx/access.log
maxretry = 2
bantime  = 12h

[nginx-limit-req]
enabled = true
port    = http,https
logpath = /var/log/nginx/error.log

[nginx-bad-request]
enabled = true
port    = http,https
logpath = /var/log/nginx/access.log
maxretry = 5
bantime  = 1h
JAIL

# Custom filter for bad/scanner requests (overrides packaged one with .local)
sudo tee /etc/fail2ban/filter.d/nginx-bad-request.local >/dev/null <<'FILT'
[Definition]
failregex = ^<HOST> - \S+ \[.*\] "(?:GET|POST|HEAD|PUT|DELETE|OPTIONS|PATCH|CONNECT|PROPFIND)\S* .*" (?:400|401|403|404|444) \d+ .+$
ignoreregex = .*(?:/assets/|/favicon\.|/icons\.|\.css|\.js|\.png|\.jpg|\.svg|\.webp|\.woff2?|\.ico)(?:\?| ).*
FILT

sudo systemctl enable --now fail2ban
sudo systemctl restart fail2ban
sleep 2

echo '==F2B-STATUS=='
sudo fail2ban-client status
echo '==JAILS=='
for j in sshd nginx-http-auth nginx-botsearch nginx-limit-req nginx-bad-request; do
  echo "---$j---"
  sudo fail2ban-client status "$j" 2>&1 | sed -n '1,12p' || true
done
echo '==NGINX=='
sudo nginx -t 2>&1 | tail -2
echo '==OK=='
