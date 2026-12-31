# §4 The formula sandbox — what you can and can't do

Part of `CLAUDE.md`'s reference: how this works now, with the invariants that
bit before. `§` numbers are CLAUDE.md's sections (its §7 lists the files);
bare numbers in parentheses are scenarios.

**Allowed AST nodes** (`_ALLOWED_NODES`): Module, Expression, Expr, Assign,
If, Pass, For, Tuple, BinOp, UnaryOp, BoolOp, IfExp, Compare, Call, keyword,
Attribute, Dict, List, Name, Constant, Load, Store, arithmetic and comparison
operators (incl. In/NotIn), And, Or, NamedExpr; Break / Continue only inside a `for`
body; Lambda only as the function argument of `map_with` / `filter_with` /
`sort_by` (`_HOF_FUNCS`: one plain parameter, an expression body validated
like any formula, never assignable or storable). **Banned:** Lambda
anywhere else, While, comprehensions, Import, Try, With, class/function
defs, chained Assign (`a = b = 1`), slices. A
Call's function must be a bare Name.

**Sugar** (bundle A, user design; `formula._SugarTransformer`, run at the
end of `_refuse_engine_names`, so every parse path and every check sees
the core forms; the engine's helper names are `_ENGINE_HELPER_NAMES`):
- `T op= V` (#349) becomes `T = T op V` for every assignable target (a
  local, `entity[x].path`, `match.path`, an action binding's attribute);
  an `entity[...]` index that isn't a name or a constant is bound once
  to the engine temp `__aug` (`:=`), so `entity[pick(u)].hp -= 5` hits
  one unit. A var the unit lacks is refused, as any read is (user call).
- `x[i]` / `d['key']` (#351) becomes `__index(x, i)`: a list index
  (negative from the end), a dict key, a character, a `Coord`'s x / y; a
  miss is refused naming it (user call; `get(x, k, default)` is the soft
  read); a slice is refused. A key after it reads the dict the index gave
  (`match.cards[card].cost`, `entity[self].bag[0].name`; 1736).
- `T[i].n = v`, `T[i] += v` (user call, 1745-1746) write there
  (`_indexed_target`: the place before the first index, and the steps
  after it). Into a var, a match var or a binding's data, `T = __at([i,
  'n'], v)`: the writer (`_place_write`) puts dict keys onto the path
  (`match.cards[c].cost = 3` writes `cards.<c>.cost`, so var hooks, clamps
  and template tracking see that path) and writes a list whole with its
  item replaced. Into a local, `xs = __put(xs, [i], v)`: a changed copy,
  so another name for the list keeps the old one. On a binding
  (`this_action['charges'] -= 1`, `components[0].amount = 5`),
  `__bind_put`: the write by attribute. An index past the end is refused;
  one worked out in place (`xs[roll('1d3')] += 1`) is worked out once
  (`_AUG_TMPS`). The read half of an in-place change on `source` or
  `this_action` reads the held value (`__stored(source)`, marked by
  `_read_stored`), without what an effect on the action changes there
  (#702, §7.6).
- **Brackets for the other stores** (#373, #488, user design,
  1870-1874): `zone[lava].heat`, `team[red].gold`, `map[deck].alarm`,
  `tile[3, 4].oil` (`tile[3, 4, deck]`), `group[wolves].morale`,
  `player[ana].luck`, `status[ox].burn.level`, `corpse[gob].gold`, read
  and written like `entity[x].path` (`op=`, an index after the path), and
  `rule.<name>` to read. `STORE_FORMS` lists them, `DATA_FORMS` is their
  help entry (`!help function zone`, the functions page). `mark_stores`
  sets `node.fcs_store` on the brackets before the sugar runs, unless the
  formula has a local, a parameter or a loop variable of that word (it
  wins, user call; every compile path hands `_refuse_engine_names` its
  bound names, so an `eval_at` argument wins too). A bare word in the
  brackets is the name, unless it is such a local. `visit_Attribute` /
  `visit_Assign` compile them to `__store_read` / `__store_write` /
  `__rule`, which call the store's own functions (`zone_get`, `team_set`,
  `status_set`, ...), so clamps, privacy, warnings, hooks and undo are
  theirs. A read of something missing is refused (user call), with the read
  that takes a default (`_store_error`, `_missing_store_hint`). A write to a
  zone, group or corpse that isn't there is refused (`zone_set` makes the
  zone). A unit token in `team[...]` / `map[...]` is its team, its map; a
  unit in `tile[...]` is the cell it is anchored on. A function or binding
  can't take one of the words (`_check_func_refs`, at import).
- f"..." (#352) becomes `__fstr(...)` with `__fval(value, spec)` per
  field: the spec is fmt()'s `_FMT_SPEC` (alignment, sign, width up to 3
  digits, precision up to 2, a type; user call: number and alignment
  only), checked at compile; `!r` / `!a` / `=` and a computed spec are
  refused; the text is held to formula_size_limit.
- `return [value]` (#324) becomes `__return(value)`, which raises
  `_ReturnSignal` (a BaseException) to where the program runs:
  `eval_program` (its result; the trailing expression is skipped,
  `locals_out` still filled) and a `!func` call (its value). In action
  mode (actions, reaction halves, damage steps) a bare `return` ends it
  as a success, `return <value>` too with a ⚠️ that the value isn't used
  (`FormulaEngine._returned`), and `return fail` is rewritten to
  `fail()` (user call: the return-shaped fail, rolled back). In an
  expression `return` can't parse; the refusal says it belongs in a
  program (`_RETURN_IN_EXPRESSION`, also for `$()` and a watcher
  condition).
- Unpacking (#350): `a, b = value` binds plain locals in a program
  (the entity transformer refuses any other unpacking target).
- `name := value` (#431, user call: expressions and programs): a local
  in a program; in an expression (a condition, `$()`) a name for that
  evaluation only, collected like a local (`_collect_action_locals`, for
  expressions too in `_prepare`), so it can't take a function's or a
  binding's name and a `$()` stays read-only.
- `x is None`, `x is not None`, `is True` / `is False` read as `==` / `!=`
  (1753); any other `is` is refused with the `==` to write.
- Type tests `is_number` (True isn't one), `is_text`, `is_list`,
  `is_dict` (#353, pure).
- **Line numbers** (#354): a runtime error of a multi-line program or
  `!func` body ends with "(line n: <the line, quoted>)" ("(in <f>,
  line n: ...)" for a function), the deepest line of that body in the traceback
  (`_line_note`, `_noted`: added once, so the innermost body's line
  wins); only `(line n)` while formula text is hidden from the caller.
  A syntax error names its line too, and when a reserved word caused it
  the word and the way around it (`formula.keyword_hint`,
  `_syntax_error_text`); `!func` refuses a keyword parameter, and a var
  path segment that is a keyword (`def`) is stored with a ⚠️ naming
  `var_get` (L118, 1440): only on a var a GM types (`!ent set_var` /
  `set_vars` outside an action's `cmd()`, `!defvar`, `!template import`
  / `set`), once per match (system, template) for each path while the
  bot runs (`vtt_commands._keyword_lines`, `mgr._kw_warned`, user call
  L124, 1483); formula writes, gives and spawns say nothing.

**Hints** (#537, `formula.mistake_hints` / `_hinted`, applied where a
formula compiles: `_prepare`, `eval_program`, a `!func` body): an error
caused by a mistake formulas from other languages bring ends with a 💡
naming the fix: `&&` / `||` / `!x`, `x++` / `x--`, `a ? b : c` and `=` in
a condition (syntax errors), `null` / `undefined` / `nil` and a unit id
written bare (unknown identifier; a unit of the match, else of any match
of the command's server, that the command's view sees, 1567), `.length` and `hero.hp` (attribute access).
String literals are blanked first (`_code_only`); no hint while formula
text is hidden from the reader (a hint quotes the formula). A write to
`.x` / `.y` and a changing function in `$()` name the fix in their own
message. `!system lint` shows the same hints for stored formulas
(1513-1514). Refused Python names what to write (`_DISALLOWED_HINTS`,
`_METHOD_HINTS`: `is None`, comprehensions, `while`, `x.upper()`, `1d6`,
an inline `else`; `_TYPED_SIGNS`: `≥`, `×`, `−`, `²`), in a program's
assignments too, and a call with the wrong arguments names its call form
(`_runtime_msg` / `_call_form`; 1623-1624), as does the refusal of an
argument of the wrong kind (`_BAD_ARG_RE`: its `name(...)` becomes the
form). A store read as a unit (`entity[team:red]`, a bare `team:red`) is
answered with its bracket form (1842). Two units given to a cell function (`_UNITS_FORM`) and an empty id
used as a unit (`_no_unit_hint`: cell_entity() gives '' when nobody is
there) name the fix (1690). A function that doesn't exist is answered from
`_FUNC_REFS` (the names people try, `apply_status`, `neighbors`, `random`,
`d20` -> the call to write; checked at import, so a new function under one of
those names drops the entry), else by `near_functions` (the same words in
another order, then spelling; 1708). A read of a var the unit lacks names the
unit (when the command's view sees it) and the var it has under a close name,
else the read with a default (`_missing_var_hint`, from `_read_of` on the
error); `=>`, `<>`, `if x then`, `{ }`, `let x =`, `50%`, `self.hp`, a bare
`hp` / `me` / `TRUE`, a function used as a value, text + a number, a call
argument without quotes have theirs, and a reserved word after a dot reads
`get(source, 'yield')` or `var_get(self, 'stats.def')` (1709). `$()` and
`!assert` take the hints through `eval_typed`; a condition read per unit goes
without (it would compare the unit's var names on every failure). The line
note stands before the hint (`_noted`).

**Garbage.** An evaluation leaves a few thousand objects in cycles;
formula.py raises Python's collection threshold to 10,000 at import, since
the default rescanned the namespaces of every nested formula several times
per evaluation (63: two thirds of a nested chain's time).

**One namespace dict.** A formula runs with its namespace as globals AND
locals (`exec(code, ns)`, `ns["__builtins__"] = {}`), so a lambda body
resolves names (`__read`, action locals, a `!func`'s parameters) where its
formula does. A local or loop variable named with a leading `__` is
refused (`_check_binding_name`): binding `__builtins__` or `__read` would
replace the engine's. Any formula naming the engine's own `__` helpers
(`__read`, `__write`, ...) is refused at compile (`_refuse_engine_names`,
every parse path), and a `!func` can't take such a name (809). The same
pass rewrites lowercase `true` / `false` / `none` to the constants
(`LOWERCASE_CONSTANTS`, as commands and rules spell them), so those three
can't name a local, loop variable, lambda parameter, `!func`, parameter
or unit (825).

**Two modes.** EXPRESSION formulas (conditions: block / opaque / visibility /
alive / death conditions, watcher conditions, slot conditions, modifier
values, `$()` args) can't assign. PROGRAMS (passives, ticks, watcher effects,
`!func` bodies, status hooks, actions) can, and every program binds
bare-name LOCALS (`dealt = base - armor`; `_collect_program_locals`
pre-collects them as known params, `_EntityAccessTransformer(locals_ok=)`):
a local lives until the formula ends and is never stored (a `!func` call
runs in its own namespace copy), and can't take the name of a function
(built-in or the match's `!func`s), a hook / action binding, an entity
token, `match`, `entity` or a `__` name (886). A rule's schema says which
(`"formula": "expression"|"program"`), and `!system set` validates it
(a rule in `formula.RULE_ATTR_ROOTS`, the action list note, reads
`source.x` / `args.x` as an action does).

**Reads change nothing** (#4 of the Solis / FCS1 requests, 1312): while
a read command runs (`vtt_commands._guarded_read`: what `_settles_nothing`
calls a read, plus `!map` / `!list` / `!state` / `!find` / `!dist` /
`!log` / `!whoami` without an elevated word; never `!dry`, `!simulate`
or a damage / healing `explain`, which run writes and put them back),
`formula.READ_ONLY_EVAL` holds its root and the namespace builder
replaces every ARG_MUTATING function (map_with / filter_with / sort_by
aside: what they call is guarded) and the var writers with a refusal
(`_read_only_namespace`, keeping docstrings for `!help`). A condition,
visibility formula or note that writes fails as a formula error there:
a player's `!action list` once ran a writing `!func` and made undo steps
and journal entries in their name. Discord board refreshes, roster boards
and GUI redraws hold READ_ONLY_EVAL too (L70: a look condition's write
landed after the command's commit). Every EXPRESSION formula reads only
(L67, user call): `FormulaEngine.eval_expression` runs under
READ_ONLY_EVAL (value `formula.EXPRESSION_READ`, its own refusal text)
unless the caller passes `writes=True` (the engine's own call of a
writer, `!status counter`); conditions, rule formulas, looks, watcher
conditions and what a `!func` they call would write are refused there.
`!eval` runs a program and still writes.

**Identifier surfaces** resolved at runtime: `_ALLOWED_FUNCS` (pure helpers),
`_MATCH_FUNC_NAMES` (match-bound), `HOOK_CONTEXT_NAMES` (bindings a fire site
supplies in EvalCtx.extras: actor, target, args, changed_key, pov_team,
tile_x, corpse_id, vehicle, slot, skip_status, event_name, ...),
`_ENTITY_TOKEN_NAMES` (self / this / current, and `parent` for a body part;
`this` / `current` are the unit whose turn it is, `self` the unit the
formula is about, never falling back to the turn unit: unbound in a
tile's or zone's time hook, a targetless event's handlers and a plain
`!eval`, and `parent` is `self`'s body only, 1422; bare or in `entity[...]`,
None for a unit that is no part, 1637),
`known_funcs` (the match's `!func`s), `known_params` (loop variables, and
the locals of every program).

**`entity[X].path`** reads and writes entity vars. X is a literal id, a token,
a known param, an action binding or any HOOK_CONTEXT name; any OTHER bare Name
is read as a LITERAL id (`entity[foo]` = the unit with id "foo"). A name the
program assigns anywhere is its local from the first line, so `entity[b]`
reads the local `b` (before its assignment: "`b` is used before it is
assigned", naming `entity['b']` when a unit `b` exists). The path side
has reserved names (`logic.RESERVED_VAR_PATHS`): `x`, `y` and `name` read the
unit's position / display name, and nothing can be written at or under them.

**Loops.** `for v in <call>` iterates only a `_LOOPABLE_FUNCS` function
(`entities_within`, `parts`, `range`, `each`, `keys`, `team_members`, ...);
`range(...)` gives counted loops and `each(value)` iterates a list or a dict's
keys. `break` / `continue` work inside a loop body. A loop over
anything else is refused leading with the usual fix (`for x in
each(...)`) and pointing at `!help functions loopable` (Y10). Iterations are bounded by
`formula_loop_limit`, which the higher-order helpers charge per item
(`map_with(items, f)`, `filter_with`, `sort_by(items, f, desc=False)`; `f` is
a `!func` name or a lambda; banned in `$()`, since a `!func` may write).

**attempt()** (#694, 1779-1780). `attempt('<fn>', args...)` calls a
built-in or a `!func` and gives None when it refuses; what that call changed
(match, other matches, lines, death holds) is taken back
(`action.Undoable`), the program goes on, and `attempt_error()` holds the
reason. A refusal is what a command would answer with ❌: `fail()`, a
VTTError, a built-in's own refusal, a refused `cmd` line (its reply is taken
out). A MISTAKE still stops the program (`formula._mistake`,
`_is_refusal`): a misspelt var or function, wrong arguments, a limit rule
reached. The choices inside it still ask. Counted as a mutator (banned in
`$()`, refused in a condition when what it calls writes). The index reads
its first argument as the function called (`called_name`), so a rename, lint
and `!search` follow it.

**columns()** (#724, 1781). `columns(rows, headers=None, align=None)` (pure)
gives the lines of a table, numbers to the right (`align`: a letter `l` /
`r` / `c` per column); `say()`, `!say` and `!eval` print it in a code block
on lines of its own. Wide characters count two (`_text_width`).

**Maps.** A coordinate on another map is `[x, y, map]`; unit-less spatial
functions take `map=` (§7.8 "Maps in formulas").

**Values.** Coordinates are LISTS (`[3, 3]`): built-in results are listified
(`_listify`), a tuple literal compiles to a list, stored tuples become lists;
read them with `coord_x` / `coord_y` or `get(c, 0)`. A coordinate goes
wherever a function takes an x / y pair (`formula._coord_lists`, every
built-in with `x, y` / `x1, y1` / `from_x, from_y` / `origin_x,
origin_y` parameters): `[x, y]` fills both, an `[x, y, map]` cell's map
goes to the function's map slot, and a function without one (it works
on its unit's or zone's map) refuses a cell on another map, a cell given
by keyword (`x=[2, 2, 'deck']`) judged the same way (1703); a call that
fails with a map's name among its plain arguments says where a map
goes (877). `get(container, key)`
reads a list index / dict key / dotted path (subscripts are banned). Stored
values are deep copies with string dict keys (`_own_value`), and only JSON
values (numbers, text, bools, None, lists, dicts) can be stored. A float
within 1e-9 of a whole number counts as that number wherever the engine
rounds (`logic.near_whole`: vitals, sizes, `whole_number`, damage rounding,
`floor` / `ceil` / `int`): 100 * 0.57 is 56.99999999999999 to Python, and
57% of 100 took 56 hp (1630).

**Resource bounds.** `_ArithGuardTransformer` rewrites `** * + %` into bounded
helpers before every compile (huge ints, huge strings / lists refused;
`formula_size_limit`); a formula is also charged for every list value it
builds (`range`, `each`, list `*` in full; a list `+` the values it adds
plus 1/100 of those it copies, so collecting n items one at a time costs
about n + n²/200, 872) against 10 x
`formula_size_limit`, so a `$()` list of `range()` calls or `map_with` over
ranges stops early; geometry builders charge `formula_cell_limit`, sight
lines `_check_line_budget`; `!func` recursion has its own limit, and each
`!func` call counts as a step of `formula_loop_limit` (user call: a function
calling itself twice ran 2^depth times), as one action starts at most
`action_chain_limit` (500) others (§7.6; 1636). One bot
process serves every server, so a formula's cost must follow the map, never
its arguments.

**Action mode** (`action_mode=True`) adds: `source.<path>`, `args.<key>`, `target.x` etc. (any bare-Name root)
pass through to runtime attribute resolution (a dotted chain reads and
writes inside a dict: `source.stats.range`, `this_action.cfg.left -= 1`,
`args.opts.bonus`; `__attr` / `__set_attr`, `formula._attr_read`; pass 69,
1673) — Python dunders (`__x__`) are
rejected there, engine dunder vars (`__follows`) are fine, and a name with
ONE leading underscore (`_x`) is refused in every passthrough (F25, 1381:
`source._entity`, `this_action._match`, `this_passive._m`, `incoming._m`
reached the live Match past every store check; a GM key of that shape is
read with `get(x, '_key')`, SourceProxy / StatusSourceProxy take
`proxy_get`); `for x in target`
when target is a list; the builtins `cmd`, `fail`, `choose`, `choose_number`.
What a formula reads by attribute (`source`, `args`, `this_action`,
`this_passive`, `incoming`, a damage component) is a `logic.DataProxy`:
`get(incoming, 'hit', False)` and `args['n']` read a key (`proxy_get`);
handed whole to a function or stored, it is the dict it stands for
(`whole()`; `formula._proxy_dict` in the wrapper of every built-in, but
`get` and `eval_at`, which take the live one, `_PROXY_ARG_FUNCS`; a new
proxy class subclasses it; 1682). A location target (`Coord`) equals, is
found in a list and is counted as its [x, y] (1675).

**Body sources** from chat contain a literal backslash-n.
`formula.normalize_body_source` turns it into a line break, but not inside a
string literal (`say('a\nb')`, a program handed to schedule(): the escape
stays; `body_text_map`). The commands call it, and so does the engine wherever
a formula compiles, so a body stored in a unit's data without it runs too
(1624-1625). It also drops the backticks around a formula written as code
(all of it inside `` `...` `` or a ``` block, `formula.code_range`; `code=False`
for a text that is no formula), which `body_text_map` maps for the formula
index (1639).

**What a system keeps:** `rule_get(name)` reads a gamerule, a custom one
(#715) before an engine one; `rule_eval(name, **args)` runs a custom formula
rule; `system_data(path, default=None)` reads rulebook data (#716), a copy
(§7.16).

**Formulas kept in data** (#656, user design, 1647-1651): texts under a
container's `formulas` key (`logic.FORMULAS_KEY`), the shape `actions` and
`passives` have; a text anywhere else never runs. `eval_at(owner, path,
default=, **args)` runs one: `eval_at('hero', 'equipped.sword.to_hit',
target='gob')` leaves `formulas` out of the path; `owner` is a unit, a
store (`zone:` / `team:` / `map:` / `match`) or `source` / `this_action` in
an action (`eval_at(source, 'to_hit')`), `'status:burn.x'` a status the
unit holds (through its definition and level entries); corpses are out. An
entry is a text, taking any named argument, or `{"params": "target,
bonus=0", "body": "..."}` (`logic.stored_formula`). Inside it `self` is
the unit (the caller's for a store or a source), `source` the container
(`action.sub_source`, `StoreSourceProxy`). It runs as a `!func` call does
(`_run_body`, shared: `return`, "(in <label>, line n)", the recursion
limit, a step of formula_loop_limit), compiled once per text and argument
names (`_STORED_CODE`). It may write where its caller may (an action, a
passive, a hook) and is refused in `$()`; under a read (a condition, a
list note) its writes are refused, through its proxies too
(`_ReadOnlyAttrs`). Only a host writes under a `formulas` var, as under
`actions`: the check reads the path, a whole JSON value's keys
(`_dict_keys`) and the destination of `!ent var_move|var_copy`.
Descriptions leave the key out; formula_text_visibility hides its texts;
a text that can't compile gets a data warning.

**Runtime guards** (all restored in `finally`): `_var_event_depth` (var-hook
recursion), `_event_depth` / `_event_stack` (the event bus), `_action_depth`
(also suspends per-command snapshots), `_death_processing` (with
`_dying_ids`, `_death_depth` and the held checks of §7.11),
`_alive_eval_depth`, `MatchManager._macro_depth`, `_summon_count` (per-command
summon budget).
