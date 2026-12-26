# shell agent

`agenti.pl` is a small interactive Perl shell agent: it talks to an LLM
over an OpenAI-style API and executes shell commands on the host after
an explicit [y/N] confirmation, in a loop, until the task is done.

## How it works

- Model / provider configuration lives in `~/.agent_memory/agent.conf`
  (or the `API_BASE` / `VIBE_KEY` environment variables when there is
  no config). Format and examples are inside the generated file.
- Persistent memory lives in `~/.agent_memory/`: `index.md` and
  `skills/skills.md` are plain-Markdown files loaded into every
  conversation; the agent manages them itself (save, prune, and word
  caps of 3000 / 2000 words).
- Every LLM API call is logged to `~/.agent_memory/llm_calls.sqlite`
  by `skills/llm_log.py`.

## First run / fresh installation

On the very first start, when the persistent-memory files do not exist
yet, the agent prints a warning pointing at `setup.sh` - it does not
run anything automatically.

Run the setup routine once before the first use:

    ./setup.sh

`setup.sh` is safe to re-run and never overwrites existing files. It
creates:

- `~/.agent_memory/index.md` and `~/.agent_memory/skills/skills.md` -
  generic, non-personal memory seeds;
- `~/.agent_memory/skills/llm_log.py` - the call logger (copied from
  the folder `setup.sh` lives in);
- `~/.agent_memory/agent.conf` (mode 600) - a commented dummy config;
  edit it to point at your own provider and set one active model.

The memory directory can be relocated with `AGENT_MEMORY_DIR`.
