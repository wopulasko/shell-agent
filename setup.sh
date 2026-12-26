#!/bin/sh
# setup.sh - create the initial files of a fresh shell-agent installation.
#
#   ./setup.sh
#
# It writes the persistent-memory seeds (~/.agent_memory/index.md and
# ~/.agent_memory/skills/skills.md) and a commented, dummy
# ~/.agent_memory/agent.conf you can edit to point at your own API.
#
# Nothing here is personal: no skills, no memories, no keys.
# Existing files are NEVER overwritten - the script is safe to re-run.
set -eu

MEM="${AGENT_MEMORY_DIR:-$HOME/.agent_memory}"
CONF="$MEM/agent.conf"

mkdir -p "$MEM/skills"

if [ -e "$MEM/index.md" ]; then
    echo "keep   $MEM/index.md (already exists)"
else
    cat > "$MEM/index.md" <<'INDEX_EOF'
# Persistent memory

This file is `~/.agent_memory/index.md`, the shell agent's persistent
memory.  It is plain Markdown so it can be inspected manually, it is
always loaded into the context of the conversation at the very start
of the program, and the shell agent actively manages it itself: the
agent automatically decides when to save a new memory here and when
to prune an old one, so this file never exceeds 3000 words.

## Skills

Skills will be stored in the `~/.agent_memory/skills/` folder, with
`skills.md` (i.e. `~/.agent_memory/skills/skills.md`) containing a
description of each skill script or program - typically written in
Perl, Bash or Python; but it may also be just another MD file with
instructions or even knowledge data.  `skills.md` is loaded to the
context of the conversation at the start as well, hard capped at
1000 words, and it is managed by the shell agent too, which writes
down new skills and their descriptions so it can decide when to
invoke a particular skill - a very common task.

## Memories

- (no memories saved yet)
INDEX_EOF
    echo "create $MEM/index.md"
fi

if [ -e "$MEM/skills/skills.md" ]; then
    echo "keep   $MEM/skills/skills.md (already exists)"
else
    cat > "$MEM/skills/skills.md" <<'SKILLS_EOF'
# Skills

This file is `~/.agent_memory/skills/skills.md`, the index of the
shell agent's skills.  It is plain Markdown, loaded to the context
of the conversation at the start of the program (hard capped at
1000 words) and actively managed by the shell agent: new skills and
their descriptions are written down here and stale ones are pruned,
so the agent can decide when to invoke a particular skill.

A skill is a script or program - typically written in Perl, Bash or
Python - kept in the `~/.agent_memory/skills/` folder; it may also
be just another MD file with instructions or even knowledge data.
Each entry below names the file and says when it is worth using.

## Registered skills

- `llm_log.py` - SQLite logger for LLM API calls, installed by setup.sh; the agent calls it automatically after every request. Usage: `llm_log.py init`; `llm_log.py log ...`; `llm_log.py report [--days N]`; `llm_log.py prune ...`. DB `~/.agent_memory/llm_calls.sqlite` (override with LLM_LOG_DB).
SKILLS_EOF
    echo "create $MEM/skills/skills.md"
fi

if [ -e "$MEM/skills/llm_log.py" ]; then
    echo "keep   $MEM/skills/llm_log.py (already exists)"
else
    SRC="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)/llm_log.py"
    if [ -f "$SRC" ]; then
        cp "$SRC" "$MEM/skills/llm_log.py"
        chmod +x "$MEM/skills/llm_log.py"
        echo "create $MEM/skills/llm_log.py"
    else
        echo "skip   $MEM/skills/llm_log.py (llm_log.py not found next to setup.sh)"
    fi
fi

if [ -e "$CONF" ]; then
    echo "keep   $CONF (already exists)"
else
    cat > "$CONF" <<'CONF_EOF'
# ~/.agent_memory/agent.conf - model / provider configuration.
#
# Two kinds of lines, '#' starts a comment:
#
#   provider <name> base=<url> key=<key-or-$ENV_VAR>
#   model <provider>:<model-id> = 1|0
#
# A key written as $NAME is read from the environment, falling back to
# ~/.profile, so a non-login shell still works; a literal key is used
# as-is.  = 1 marks the ACTIVE model (the LAST active one wins).
# With no config file, or no active model, the agent falls back to the
# API_BASE / VIBE_KEY environment variables.
#
# Uncomment and edit the examples below, then set exactly one model to 1.

# provider example  base=https://api.example.com/v1 key=$EXAMPLE_API_KEY
# model example:some-model-id = 1
# model example:some-other-model = 0
CONF_EOF
    chmod 600 "$CONF"
    echo "create $CONF"
fi

echo
echo "Done.  Memory lives in $MEM"
echo "Edit $CONF to configure a provider and an active model."
