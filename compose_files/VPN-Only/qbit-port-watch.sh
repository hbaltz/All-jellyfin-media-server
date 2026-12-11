#!/bin/sh
# Watchdog for qBittorrent behind Gluetun. qBittorrent listens only on the addresses that exist when its
# port is applied, so if it starts before WireGuard is up or the VPN reconnects, it stops listening on the
# VPN IP and every transfer drops to 0. This loop checks every minute and re-applies the port when that
# listener is missing. qbit-port-sync.sh sets the port to 0 first, because setting the same port again does nothing.
set -- $(echo "${WIREGUARD_ADDR%%/*}" | tr . ' ')
VPN_HEX=$(printf '%02X%02X%02X%02X' "$4" "$3" "$2" "$1")   # /proc/net/tcp writes IPv4 as little-endian hex
while true; do
  p=$(cat /tmp/gluetun/forwarded_port 2>/dev/null)
  if [ -n "$p" ] && ! grep -q " $VPN_HEX:$(printf '%04X' "$p") 00000000:0000 0A" /proc/net/tcp; then
    echo "$(date '+%F %T') qBittorrent is not listening on ${WIREGUARD_ADDR%%/*}:$p, re-applying the port"
    sh /qbit-port-sync.sh
  fi
  sleep 60
done
