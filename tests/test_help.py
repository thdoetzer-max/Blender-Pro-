"""`help` keeps what the agent reads small: a short core in every session, the rest on demand.

    python3 tests/test_help.py /path/to/blender       # or a Python with the bpy module

`help` is read the way an agent reads it: `python3 client.py help ...` as a process of its own.
Most checks need no Blender and run with an empty session directory, as `help` does before
`start`. The last ones start one: with a Blender up `help` says the same and counts in `stats`.

The documentation is checked against the code: every helper of kit.py and qc.py and every
command of client.py has one entry, in one topic; a helper's entry has the signature of its def,
a command's entry names all its options. So `help NAME` never lies and nothing goes missing.
"""
import ast
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish, start, stop  # noqa: E402
import client  # noqa: E402

CLIENT = os.path.join(ROOT, "client.py")
# A session directory without a Blender, made by main().
EMPTY = None

# The budgets of what the agent reads. Raising one needs a reason, not a habit: a new helper or
# command goes into a topic, where it costs tokens only when the agent asks for it.
# `help` (the core) is read in every session: 3755 characters before the topics (at 343ea84),
# 1708 with them. Its line of commands grows by one item per new command; there is room for a
# few, not for helpers.
CORE_BUDGET = 1800
# A topic is read when the agent works in its area. Past this it is better split in two:
# objects, the largest, has 1457.
TOPIC_BUDGET = 1600
# `help NAME`, one entry: add, the longest, has 428.
ENTRY_BUDGET = 500
# Every line the agent reads, as in the rest of the reference.
WIDTH = 96
# Topics that wait for the helpers of later waves. They answer `help NAME`, the core does not
# list them while they are empty.
WAITING = ("rigging", "physics", "compositing", "assets")


def helpers():
    """{name: arguments of its def} of the functions of kit.py and qc.py that the agent's code
    calls. The ones for the commands of client.py start with aif_ or qc_."""
    found = {}
    for name in ("kit.py", "qc.py"):
        with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
            for node in ast.parse(fh.read()).body:
                if isinstance(node, ast.FunctionDef) and not node.name.startswith(
                        ("_", "aif_", "qc_")):
                    found[node.name] = node.args
    return found


def subcommands(parser):
    for action in parser._actions:
        if action.choices and isinstance(action.choices, dict):
            return action.choices
    return {}


def options(parser):
    """The options of a parser, each as its list of spellings: [["-c", "--code"], ...]."""
    return [action.option_strings for action in parser._actions
            if action.option_strings and "--help" not in action.option_strings]


def short(text, limit=160):
    """Output as one line of a check."""
    text = text.strip().replace("\n", " | ")
    return text if len(text) <= limit else text[:limit - 3] + "..."


def helped(*names, directory=None):
    """(exit code, stdout, stderr) of `python3 client.py help NAMES`."""
    env = dict(os.environ, BLENDER_AI_FIRST_DIR=directory or EMPTY)
    process = subprocess.run([sys.executable, CLIENT, "help", *names], capture_output=True,
                             text=True, env=env, timeout=60)
    return process.returncode, process.stdout, process.stderr


def entries(text):
    """{name: [lines]} of the entries in the text of a topic. A line with two spaces in front
    starts one, the lines with more spaces go on with it."""
    found, entry = {}, None
    for line in text.split("\n"):
        head = re.match(r"  ([a-z_][\w-]*)", line)
        if head:
            entry = found.setdefault(head.group(1), [])
            entry.append(line)
        elif entry is not None and line.startswith("   "):
            entry.append(line)
        else:
            entry = None
    return found


def call_text(text, name):
    """'name(...)' from the start of text, up to its closing parenthesis; None if there is none."""
    depth = 0
    for i, char in enumerate(text):
        if char in "([{":
            depth += 1
        elif char in ")]}":
            depth -= 1
            if depth == 0:
                return text[:i + 1]
    return None


def literal(node):
    try:
        return ast.literal_eval(node)
    except ValueError:
        return ast.unparse(node)


REQUIRED = "(required)"


def described(args):
    """What a signature says: the parameters in order with their defaults, *args, the keyword
    only ones and **kwargs. 1 and 1.0 are the same default."""
    positional = args.posonlyargs + args.args
    defaults = [None] * (len(positional) - len(args.defaults)) + list(args.defaults)
    return ([(a.arg, REQUIRED if d is None else literal(d)) for a, d in zip(positional, defaults)],
            args.vararg.arg if args.vararg else None,
            [(a.arg, REQUIRED if d is None else literal(d))
             for a, d in zip(args.kwonlyargs, args.kw_defaults)],
            args.kwarg.arg if args.kwarg else None)


def signature(entry, name):
    """The arguments of the signature an entry starts with, None if it has none."""
    text = call_text(" ".join(line.strip() for line in entry), name)
    try:
        return ast.parse("def {:s}: pass".format(text)).body[0].args
    except (SyntaxError, TypeError):
        return None


def call_problems(text, helpers):
    """What is wrong in the calls of helpers in the core: a name that is no parameter (in its
    place), a default that is not the one of the def."""
    problems = []
    joined = " ".join(line.strip() for line in text.split("\n"))
    for match in re.finditer(r"(?<![\w.])([a-z_]\w*)\(", joined):
        name = match.group(1)
        if name not in helpers:
            continue
        args = helpers[name]
        positional = [a.arg for a in args.posonlyargs + args.args]
        defaults = dict(zip(positional[len(positional) - len(args.defaults):], args.defaults))
        defaults.update((a.arg, d) for a, d in zip(args.kwonlyargs, args.kw_defaults))
        try:
            call = ast.parse(call_text(joined[match.start():], name), mode="eval").body
        except (SyntaxError, TypeError):
            problems.append("{:s}: no call".format(name))
            continue
        for i, arg in enumerate(call.args):
            if isinstance(arg, ast.Starred):
                if not args.vararg:
                    problems.append("{:s}: no *args".format(name))
            elif isinstance(arg, ast.Name) and (i >= len(positional) or positional[i] != arg.id):
                problems.append("{:s}: {:s} is no parameter there".format(name, arg.id))
        for keyword in call.keywords:
            if keyword.arg is None or (keyword.arg not in defaults and
                                       keyword.arg not in positional):
                # **kwargs, or a name that goes into them: key(ob, 24, location=...).
                if not args.kwarg:
                    problems.append("{:s}: no {:s}".format(name, keyword.arg or "**kwargs"))
            elif keyword.arg in defaults and defaults[keyword.arg] is not None and \
                    literal(keyword.value) != literal(defaults[keyword.arg]):
                problems.append("{:s}: {:s}={!r} is not the default".format(
                    name, keyword.arg, literal(keyword.value)))
    return problems


def test_core():
    code, core, err = helped()
    check("help without a Blender: the core, exit 0, nothing on stderr",
          code == 0 and core and not err, err.strip())
    check("the core is at most {:d} characters (3755 before the topics)".format(CORE_BUDGET),
          len(core) <= CORE_BUDGET, "{:d} characters".format(len(core)))
    # The topics come last, from "Topics:" on, wrapped like the commands when they are many.
    last = core.rstrip("\n").rpartition("\nTopics: ")[2]
    topics = last.split() if "\nTopics: " in core else []
    check("the core ends with the names of the topics, wrapped at the line width",
          len(topics) >= 8 and all(len(line) <= 96 for line in core.split("\n")), last)
    names = re.findall(r"[\w-]+", core)
    commands = list(subcommands(client.build_parser()))
    check("the core names every command", all(name in names for name in commands),
          " ".join(name for name in commands if name not in names))
    shown = [name for name in helpers() if re.search(r"(?<![\w.]){:s}\(".format(name), core)]
    check("and shows 10 to 15 of the helpers, the ones every session needs",
          10 <= len(shown) <= 15, " ".join(shown))
    problems = call_problems(core, helpers())
    check("the helpers in the core are written with their real parameters and defaults",
          shown and not problems, "; ".join(problems))
    return core, topics


def test_topics(core, topics):
    """Returns {topic: text}."""
    texts = {}
    for topic in topics + list(WAITING):
        code, out, err = helped(topic)
        texts[topic] = out if code == 0 and not err else ""
    check("help TOPIC prints each topic listed, exit 0, without a Blender",
          topics and all(texts[topic].startswith(topic + ": ") for topic in topics),
          " ".join(topic for topic in topics if not texts[topic].startswith(topic + ": ")))
    too_long = ["{:s} {:d}".format(topic, len(text)) for topic, text in texts.items()
                if len(text) > TOPIC_BUDGET]
    check("every topic is at most {:d} characters".format(TOPIC_BUDGET),
          topics and not too_long, ", ".join(too_long))
    waiting = [topic for topic in WAITING if texts[topic].count("\n") == 1 and
               texts[topic].startswith(topic + ": ") and topic not in topics]
    check("the topics for helpers to come (rigging physics compositing assets) answer with "
          "their line, the core does not list them yet", waiting == list(WAITING),
          " ".join(waiting))
    lines = [line for text in [core] + list(texts.values()) for line in text.split("\n")]
    check("every line of the core and the topics is at most {:d} characters".format(WIDTH),
          max(len(line) for line in lines) <= WIDTH,
          "longest {:d}".format(max(len(line) for line in lines)))
    sizes = ", ".join("{:s} {:d}".format(topic, len(texts[topic])) for topic in topics)
    print("help: core {:d} characters; topics: {:s}".format(len(core), sizes))
    return texts


def test_coverage(texts):
    """Every helper and command has one entry, in one topic. Returns {name: [entry lines]}."""
    places, documented = {}, {}
    for topic, text in texts.items():
        for name, lines in entries(text).items():
            places.setdefault(name, []).append(topic)
            documented[name] = lines
    names = helpers()
    commands = subcommands(client.build_parser())
    twice = ["{:s} ({:s})".format(name, " ".join(where)) for name, where in places.items()
             if len(where) > 1 or len([line for line in documented[name] if
                                       re.match(r"  \S", line)]) > 1]
    missing = sorted(set(names) - set(places))
    check("every helper of kit.py and qc.py has an entry in a topic",
          names and places and not missing, " ".join(missing))
    missing = [name for name in commands if name not in places]
    check("every command of client.py has an entry in a topic", places and not missing,
          " ".join(missing))
    check("each in exactly one topic, once", places and not twice, ", ".join(twice))
    unknown = sorted(set(places) - set(names) - set(commands))
    check("every entry is a helper or a command that exists", places and not unknown,
          " ".join(unknown))
    check("a topic named like a helper or command holds its entry (help light: light())",
          places and all(topic in entries(texts[topic]) for topic in texts if topic in places),
          " ".join(topic for topic in texts if topic in places and
                   topic not in entries(texts[topic])))
    return documented


def test_signatures(documented):
    names = helpers()
    wrong = []
    for name, args in names.items():
        if name not in documented:
            continue
        found = signature(documented[name], name)
        if found is None:
            wrong.append(name + ": no signature")
        elif described(found) != described(args):
            wrong.append("{:s}: {} is {}".format(name, described(found), described(args)))
    check("the entry of every helper starts with the signature of its def: names, order, "
          "defaults", documented and not wrong, "; ".join(wrong)[:600])

    parser = client.build_parser()
    commands = subcommands(parser)
    wrong = []
    for name, sub in commands.items():
        if name not in documented:
            continue
        # The synopsis: up to the three spaces before what the command does.
        synopsis = re.split(r" {3,}", documented[name][0].strip())[0]
        given = set(re.findall(r"(?<![\w-])(--?[a-z][\w-]*)", synopsis))
        spellings = options(sub)
        absent = [spelling[-1] for spelling in spellings if not given & set(spelling)]
        extra = given - {s for spelling in spellings for s in spelling}
        if absent or extra or not synopsis.startswith(name):
            wrong.append("{:s}: {:s}".format(name, " ".join(absent + sorted(extra))))
    check("the entry of every command names all its options and no other",
          documented and not wrong, "; ".join(wrong))
    general = [spelling[-1] for spelling in options(parser)]
    _code, out, _err = helped("session")
    check("the options of client.py itself (--pid) are in the session topic",
          general and all(option in out for option in general), " ".join(general))


def test_lookup(documented, topics):
    code, out, err = helped("add")
    entry = "\n".join(line[2:] for line in documented.get("add", []))
    check("help NAME prints just the entry of a helper: its signature and what it does",
          code == 0 and not err and entry and out == entry + "\n" and out.startswith("add("),
          "{:d} characters: {:s}".format(len(out), short(out, 80)))
    wrong, sizes = [], {}
    for name, lines in documented.items():
        code, out, err = helped(name)
        sizes[name] = len(out)
        expected = "\n".join(line[2:] for line in lines) + "\n"
        # A name that is also a topic prints the topic, which holds the entry.
        if code or err or (out != expected and not out.startswith(name + ": ")):
            wrong.append(name)
    check("help NAME prints the entry of every helper and command, without a Blender",
          documented and not wrong, " ".join(wrong))
    long = ["{:s} {:d}".format(name, size) for name, size in sizes.items()
            if size > ENTRY_BUDGET and name not in topics]
    check("every entry is at most {:d} characters".format(ENTRY_BUDGET),
          sizes and not long, ", ".join(long))
    code, out, err = helped("look")
    check("a command's entry has all its options: help look",
          code == 0 and all(option in out for option in ("--frame", "--width", "--fast")),
          short(out))
    code, out, err = helped("key", "camera()", "Frame")
    check("several names in one call, add() and Add as written work too",
          code == 0 and out.startswith("key(") and "\ncamera: " in out and "\nframe(" in out,
          short(out))


def test_unknown():
    code, out, err = helped("ad")
    check("an unknown name: one line on stderr with the names that come close, exit 1",
          code == 1 and not out and err.count("\n") == 1 and " add" in err, err.strip())
    code, out, err = helped("bevel")
    check("a word that is no name: the entries that mention it (help bevel: modifier)",
          code == 1 and err.count("\n") == 1 and "modifier" in err, err.strip())
    code, out, err = helped("zzzz")
    check("nothing close: the line lists the topics", code == 1 and
          err.count("\n") == 1 and "objects" in err and "materials" in err, err.strip())
    code, out, err = helped("add", "zzzz")
    check("a known name next to an unknown one is still printed, exit 1",
          code == 1 and out.startswith("add(") and "zzzz" in err, short(err))


def stats(directory):
    env = dict(os.environ, BLENDER_AI_FIRST_DIR=directory)
    process = subprocess.run([sys.executable, CLIENT, "stats"], capture_output=True, text=True,
                             env=env, timeout=60)
    found = re.search(r"(\d+) commands, \d+ characters written, (\d+) characters read",
                      process.stdout)
    return (int(found.group(1)), int(found.group(2))) if found else None


def test_with_blender(blender):
    with tempfile.TemporaryDirectory() as directory:
        os.chmod(directory, 0o700)
        process, _session = start(blender, directory)
        try:
            before = stats(directory)
            alone = helped("add")
            code, out, err = helped("add", directory=directory)
            after = stats(directory)
            check("with a Blender up, help NAME prints the same, exit 0",
                  code == 0 and not err and out == alone[1] and out.startswith("add("),
                  short(out + err))
            check("and counts in stats as a command, with what the agent read",
                  before is not None and after is not None and after[0] == before[0] + 1 and
                  after[1] == before[1] + len(out), "{} -> {}".format(before, after))
            code, out, err = helped("zzzz", directory=directory)
            check("an unknown name is exit 1 with a Blender up too", code == 1 and
                  err.startswith("no topic or name zzzz"), short(out + err))
            code, out, err = helped(directory=directory)
            check("the core is the same with a Blender up", code == 0 and out == helped()[1],
                  err.strip())
        finally:
            stop(process)


def main():
    global EMPTY
    blender = blender_path()
    with tempfile.TemporaryDirectory() as EMPTY:
        core, topics = test_core()
        texts = test_topics(core, topics)
        documented = test_coverage(texts)
        test_signatures(documented)
        test_lookup(documented, topics)
        test_unknown()
        test_with_blender(blender)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
