
Work in this checkout. Do not commit, push, create branches, or open pull requests or issues: leave your changes uncommitted in the working tree.

When you are completely done, export your changes exactly like this (it is how they are collected):
1. Run: `git add -A && git diff --cached --binary | gzip -9 | base64 -w0 > /tmp/final.b64 && sha256sum /tmp/final.b64 && split -b 20000 -d -a 2 /tmp/final.b64 /tmp/final.part. && ls /tmp/final.part.*`
2. Then print each part file with its own `cat` command, in order (`cat /tmp/final.part.00`, then `cat /tmp/final.part.01`, ...).
