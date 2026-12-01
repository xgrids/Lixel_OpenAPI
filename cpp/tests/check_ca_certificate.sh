#!/bin/bash
# Checks certs/lixel_mqtts_ca.crt, the CA certificate of the K2 and L3 MQTTS certificates,
# against the values printed in the READMEs: it must be one PEM certificate, without a private
# key, with subject and issuer CN=ca and the SHA-256 fingerprint and validity period that
# cpp/README.md and cpp/README.zh-CN.md show.
#
#   check_ca_certificate.sh <repository root>
# Needs: openssl.
set -u

ROOT="${1:?usage: $0 <repository root>}"
CERT="$ROOT/certs/lixel_mqtts_ca.crt"
EXPECTED="D8:CC:A6:CB:FF:C2:4E:95:FC:16:A4:50:66:15:DC:7B:21:8D:C0:BA:9D:4F:48:A8:83:02:CF:C7:9B:D7:AD:54"

fail() { echo "FAIL: $*" >&2; exit 1; }

[ -f "$CERT" ] || fail "$CERT not found"
grep -q "PRIVATE KEY" "$CERT" && fail "$CERT contains a private key"
[ "$(grep -c "BEGIN CERTIFICATE" "$CERT")" = "1" ] || fail "$CERT must hold exactly one certificate"

FINGERPRINT="$(openssl x509 -in "$CERT" -noout -fingerprint -sha256 | sed 's/^.*=//')"
[ "$FINGERPRINT" = "$EXPECTED" ] || fail "fingerprint is $FINGERPRINT, expected $EXPECTED"

SUBJECT="$(openssl x509 -in "$CERT" -noout -subject -nameopt RFC2253 | sed 's/^subject=//')"
ISSUER="$(openssl x509 -in "$CERT" -noout -issuer -nameopt RFC2253 | sed 's/^issuer=//')"
[ "$SUBJECT" = "CN=ca" ] || fail "subject is $SUBJECT"
[ "$ISSUER" = "CN=ca" ] || fail "issuer is $ISSUER"

# The validity period that the READMEs show (2025-08-20 to 2125-07-27).
NOT_BEFORE="$(openssl x509 -in "$CERT" -noout -startdate | sed 's/^notBefore=//')"
NOT_AFTER="$(openssl x509 -in "$CERT" -noout -enddate | sed 's/^notAfter=//')"
[ "$NOT_BEFORE" = "Aug 20 07:28:23 2025 GMT" ] || fail "notBefore is $NOT_BEFORE"
[ "$NOT_AFTER" = "Jul 27 07:28:23 2125 GMT" ] || fail "notAfter is $NOT_AFTER"

# The fingerprint and the validity must also be the ones written in the documents.
for doc in cpp/README.md cpp/README.zh-CN.md; do
  grep -qF "$EXPECTED" "$ROOT/$doc" || fail "$doc does not show the fingerprint $EXPECTED"
done
grep -qF "2025-08-20 to 2125-07-27" "$ROOT/cpp/README.md" || fail "cpp/README.md: validity differs"
grep -qF "2025-08-20 至 2125-07-27" "$ROOT/cpp/README.zh-CN.md" || fail "cpp/README.zh-CN.md: validity differs"

echo "OK: $CERT, SHA-256 $FINGERPRINT"
