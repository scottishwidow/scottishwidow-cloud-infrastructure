# sudo removes SSH_CONNECTION from the environment, so read it from the nearest ancestor process that still has it.
pid=$$
while [ "$pid" -gt 1 ]; do
  connection=$(tr '\0' '\n' < "/proc/$pid/environ" 2>/dev/null | sed -n 's/^SSH_CONNECTION=//p')
  if [ -n "$connection" ]; then
    echo "$connection"
    exit 0
  fi
  pid=$(ps -o ppid= -p "$pid" | tr -d ' ')
done
echo "no ancestor process has SSH_CONNECTION" >&2
exit 1
