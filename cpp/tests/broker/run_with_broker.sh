#!/bin/bash
# Starts a throw-away Mosquitto broker, runs a command against it, stops the broker.
#
#   run_with_broker.sh <command> [args...]
#
# The command gets these environment variables:
#   LIXEL_TEST_PLAIN_PORT   plain MQTT, anonymous              (like a K1 / L2PRO device)
#   LIXEL_TEST_TLS_PORT     MQTTS with a user name and password; its certificate names
#                           localhost and 127.0.0.1
#   LIXEL_TEST_CA_FILE      the TLS_PORT certificate (self-signed), to be used as the trusted CA
#   LIXEL_TEST_K2_PORT      MQTTS like a K2: same account, and a certificate of the form a K2 has
#                           (a CA "ca" issues "server", X.509 v1, no subjectAltName), so it names
#                           no address and the name check fails
#   LIXEL_TEST_K2_CA_FILE   the CA certificate that issued the K2_PORT certificate
#   LIXEL_TEST_OTHER_CA_FILE  another CA, also named "ca" but with its own key; it did not issue
#                           the K2_PORT certificate
#   LIXEL_TEST_USER / LIXEL_TEST_PASSWORD   the account of the TLS listeners
# Ports are picked free at run time. The certificate and the password file are generated into a
# temporary directory that is removed at the end, so no key is ever stored in the repository.
# Needs: mosquitto, mosquitto_passwd, openssl.
set -u

if [ $# -lt 1 ]; then echo "usage: $0 <command> [args...]" >&2; exit 2; fi
for tool in mosquitto mosquitto_passwd openssl; do
  command -v "$tool" > /dev/null || { echo "$tool not found" >&2; exit 2; }
done

DIR="$(mktemp -d /tmp/lixel-broker.XXXXXX)"
BROKER_PID=""
cleanup() {
  [ -n "$BROKER_PID" ] && kill "$BROKER_PID" 2> /dev/null && wait "$BROKER_PID" 2> /dev/null
  rm -rf "$DIR"
}
trap cleanup EXIT INT TERM

free_port() {
  python3 - << 'PY'
import socket
s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1]); s.close()
PY
}
PLAIN="$(free_port)"
TLS="$(free_port)"
K2="$(free_port)"
USER_NAME="testuser"
PASSWORD="testpass"   # test-only value; the broker only listens on 127.0.0.1

openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj "/CN=localhost" \
  -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" \
  -keyout "$DIR/server.key" -out "$DIR/server.crt" > /dev/null 2>&1 || { echo "openssl failed" >&2; exit 2; }
# The K2 chain: a CA "ca" (X.509 v1) issues "server" (X.509 v1, no subjectAltName).
k2_ca() {  # <name>: writes <name>.key and <name>.crt, a CA certificate with subject CN=ca
  openssl genrsa -out "$DIR/$1.key" 2048 &&
  openssl req -new -subj "/CN=ca" -key "$DIR/$1.key" -out "$DIR/$1.csr" &&
  openssl x509 -req -in "$DIR/$1.csr" -out "$DIR/$1.crt" -signkey "$DIR/$1.key" -days 2
}
{
  k2_ca k2ca && k2_ca otherca &&
  openssl genrsa -out "$DIR/k2server.key" 2048 &&
  openssl req -new -subj "/CN=server" -key "$DIR/k2server.key" -out "$DIR/k2server.csr" &&
  openssl x509 -req -in "$DIR/k2server.csr" -out "$DIR/k2server.crt" -CA "$DIR/k2ca.crt" \
    -CAkey "$DIR/k2ca.key" -CAcreateserial -days 2
} > /dev/null 2>&1 || { echo "openssl failed (K2 chain)" >&2; exit 2; }
mosquitto_passwd -b -c "$DIR/passwd" "$USER_NAME" "$PASSWORD" > /dev/null 2>&1 || { echo "mosquitto_passwd failed" >&2; exit 2; }

cat > "$DIR/broker.conf" << EOF
per_listener_settings true
persistence false
log_dest stderr
log_type error
log_type warning

listener $PLAIN 127.0.0.1
protocol mqtt
allow_anonymous true

listener $TLS 127.0.0.1
protocol mqtt
cafile $DIR/server.crt
certfile $DIR/server.crt
keyfile $DIR/server.key
tls_version tlsv1.2
allow_anonymous false
password_file $DIR/passwd

listener $K2 127.0.0.1
protocol mqtt
cafile $DIR/k2ca.crt
certfile $DIR/k2server.crt
keyfile $DIR/k2server.key
tls_version tlsv1.2
allow_anonymous false
password_file $DIR/passwd
EOF

mosquitto -c "$DIR/broker.conf" > "$DIR/broker.log" 2>&1 &
BROKER_PID=$!

# wait until all listeners accept connections
for _ in $(seq 1 50); do
  if (exec 3<> "/dev/tcp/127.0.0.1/$PLAIN") 2> /dev/null && (exec 3<> "/dev/tcp/127.0.0.1/$TLS") 2> /dev/null &&
     (exec 3<> "/dev/tcp/127.0.0.1/$K2") 2> /dev/null; then READY=1; break; fi
  kill -0 "$BROKER_PID" 2> /dev/null || { echo "broker died:" >&2; cat "$DIR/broker.log" >&2; exit 2; }
  sleep 0.1
done
[ "${READY:-0}" = "1" ] || { echo "broker did not start" >&2; cat "$DIR/broker.log" >&2; exit 2; }

export LIXEL_TEST_PLAIN_PORT="$PLAIN" LIXEL_TEST_TLS_PORT="$TLS" LIXEL_TEST_CA_FILE="$DIR/server.crt"
export LIXEL_TEST_K2_PORT="$K2" LIXEL_TEST_K2_CA_FILE="$DIR/k2ca.crt" LIXEL_TEST_OTHER_CA_FILE="$DIR/otherca.crt"
export LIXEL_TEST_USER="$USER_NAME" LIXEL_TEST_PASSWORD="$PASSWORD"
"$@"
RC=$?
exit $RC
