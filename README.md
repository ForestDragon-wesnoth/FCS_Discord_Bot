# FCS Discord Bot

A virtual tabletop for tactical RPGs that runs on Discord, in a terminal or
in a window of its own. It keeps the map, the units, the turn order and every
number on them; the rules of the game are yours. Damage, statuses, actions,
classes and items are data and short formulas you write (or load from a file),
so one bot plays any system you build on it.

- Square-grid maps drawn as text or as images, with fog of war, line of
  sight, zones, terrain, auras and units of any size, body parts, mounts and
  vehicles.
- Statuses, passives, actions, reactions, cooldowns and damage steps written
  in a small, safe formula language.
- Undo for every command, replays, a request queue for players' commands, a
  view of its own for each team.
- Each Discord server has its own game systems, matches and saved files.

It is played with typed commands:

```
!match new duel Duel 12 8
!match use duel
!ent add hero Hero 20 2 4 5 str=3 team=blue
!ent add ogre Ogre 30 9 4 2 team=red
!ent move hero 3 right
!roll 1d20+5
!map
```

`!help` lists the commands, `!help ent move` explains one, `!help find fog`
searches commands, gamerules and formula functions. The same texts are in
[docs/help](docs/help): [commands](docs/help/commands.md),
[gamerules](docs/help/gamerules.md) and
[formula functions](docs/help/functions.md).

## Try it without Discord

You need Python 3.10 or newer.

```
git clone https://github.com/ForestDragon-wesnoth/FCS_Discord_Bot
cd FCS_Discord_Bot
python cli.py
```

`cli.py` needs nothing installed. `python gui.py` opens a window with the map
as a picture; it needs Pillow (`pip install Pillow`) and tkinter, which comes
with Python on Windows and macOS and is a package of its own on most Linux
systems (`apt install python3-tk`).

Both forget their matches when they close until you set
`"match_persistence": true` in `local_settings.json`, a file the first start
makes. Saved units (`!template`) and saved files are kept either way.

## Host it on Discord

An ordinary computer is enough. The bot is online while `bot.py` runs.

1. **Install the packages:** `pip install -r requirements.txt`.
2. **Make the bot.** In the
   [Discord developer portal](https://discord.com/developers/applications)
   create an application, open its **Bot** page, switch on **Message Content
   Intent** (the bot reads typed commands with it) and copy the token.
3. **Save the token** as the first line of a file named `1bot_token.txt`
   beside `bot.py`. Git ignores that file; whoever has the token controls the
   bot.
4. **Invite it.** On the **OAuth2** page tick the scopes `bot` and
   `applications.commands` (the second one shows `/vtt`), then the
   permissions **View Channels**, **Send Messages**, **Attach Files** and
   **Read Message History**, and open the link it makes. In threads the bot
   also needs **Send Messages in Threads**.
5. **Start it:** `python bot.py`, in the bot's folder.

`/vtt` takes any command and completes its words as you type. If a server
invited the bot before and doesn't show it, open a new invite link with both
scopes there; nothing is lost.

### Who may do what

- Whoever makes a match (`!match new`) hosts it. A player's command that
  changes the match waits for a host's approval, unless the host opens it
  (`!host access`). `!match bind gm` marks a channel as the hosts' own, where
  requests, errors and secret lines arrive.
- A server's administrators edit its game systems, saved files and backups.
  `!server perms` gives parts of that to a role.
- The owner of the Discord application is the bot's owner: `!owner limit` sets
  how much disk a server may use, `!owner ceiling` how far a server may raise
  the limits that protect the bot, `!owner errors` shows crashes and `!owner
  alerts here` posts each new one in a channel.

### Where the data is

Everything is in the `data/` folder beside `bot.py`: a folder per server
(matches, undo history, game systems, templates, saved files, backups of the
last days), the owner's settings and the error log. Copy that folder to back
the bot up or to move it to another computer. The bot writes after every
command, so it can be stopped at any time.

Map pictures come from PNG files in a server's `sprites/` folder inside
`data/`, or in [sprites](sprites) for every server; `!sprite missing` lists
the ones a server's data asks for.

### Updating

Stop the bot, `git pull`, `pip install -r requirements.txt`, start it again.
`data/`, the token and the local settings aren't part of the repository and
stay as they are.

## Build a game system

Start with `!help system` and `!help action`;
[docs/building_a_game_system.md](docs/building_a_game_system.md) goes through
a whole system, and [docs/reference](docs/reference) says how each part of the
engine works. `test_sequences.txt` holds more than 1,800 short scenarios, each
a list of commands with what they do: a good place to look up how something is
written.

## Work on the code

```
python run_scenarios.py        # every scenario
python run_discord.py          # the scenarios through the Discord adapter
python run_disk.py             # the scenarios on a disk that fails
python run_commands.py         # random commands
python tools/make_reference.py # rewrites docs/help after a help text changed
```

None of them connects to anything. [CLAUDE.md](CLAUDE.md) describes the design
rules and the code, [docs/feature_ideas.md](docs/feature_ideas.md) what may
come next.
