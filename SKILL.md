# Find the moment in TDS videos

Do these 2 steps. Run ONE command. Do not do anything else.

## Step 1
Run this command. Replace only the line PUT_QUESTION_HERE with the student's question, copied exactly.

```bash
curl -sS --max-time 45 --retry 1 -G "{BASE}/search" --data-urlencode "q@-" <<'EOF'
PUT_QUESTION_HERE
EOF
```

## Step 2
The command prints JSON. Reply with that JSON only.

- Copy it exactly.
- No words before or after it.
- No code fences.
- Never invent or change a link.
