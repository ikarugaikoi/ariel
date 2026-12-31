#!/bin/zsh
# Which model Ariel thinks with; at once, and after a restart too:  scripts/switch_brain.sh qwen | haiku
# haiku goes to Anthropic's API and costs money: it needs ANTHROPIC_API_KEY, or a key in the login keychain named ariel-anthropic.
cd "${0:A:h}/.." || exit 1
case "$1" in
  haiku) d=claude; u=https://api.anthropic.com; m=claude-haiku-5-5;;
  qwen) d=qwen4; u=http://127.0.0.1:8000/v1; m=Qwen4-35B-A3B-GSQ-RCO-IQ3_S;;
  *) grep -m1 '^model' config.toml; echo "usage: scripts/switch_brain.sh qwen | haiku"; exit 1;;
esac
sed -i '' -e "s#^dialect = .*#dialect = \"$d\"#" -e "1,/^model = /s#^model = .*#model = \"$m\"#" -e "1,/^base_url = /s#^base_url = .*#base_url = \"$u\"#" config.toml
curl -s -m 5 -X POST http://127.0.0.1:8790/v1/config -H 'Content-Type: application/json' -d "{\"llm\":{\"dialect\":\"$d\",\"base_url\":\"$u\",\"model\":\"$m\"}}" >/dev/null || { echo "Ariel is not running; it takes effect at the next start"; exit 0; }
echo "now thinking with: $(curl -s -m 3 http://127.0.0.1:8790/health | python3 -c 'import json,sys; print(json.load(sys.stdin)["model"])')"
