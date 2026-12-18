<p align="center">
  <img src="https://raw.githubusercontent.com/googlefonts/noto-emoji/3f09871afd5de7289104b2feb6192f5c196af32a/2D/png/512/emoji_u1f990.png" alt="Shrimp" width="96">
</p>

# krillion-cli

Play the [Krillion](https://krillion.io) daily dive in the terminal. Personal project, not affiliated with Krillion.

The project uses [uv](https://docs.astral.sh/uv/) to manage Python and its dependencies, so you may need to install it first.

```
uv run krillion.py
```

You get 25 seconds per question, and the countdown updates as you type. Answers are scored by Krillion's server, and your ranking is shown at the end. Each run uses a new random player ID.

## Running it from anywhere

Add an alias to your `~/.bashrc`, changing the path if you cloned the repo somewhere else:

```bash
alias krillion='uv run --project ~/Projects/krillion-cli ~/Projects/krillion-cli/krillion.py'
```

Reload your shell config, then start a game from any folder:

```bash
source ~/.bashrc
krillion
```
