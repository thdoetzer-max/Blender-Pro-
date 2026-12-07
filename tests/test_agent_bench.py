"""agent_bench.py with a fake claude: it prepares the folder, runs the agent with the flags it
promises, reads tokens, cost and tool calls from the transcript, proves the result itself, and
says why a brief failed. No real agent runs here, so it costs nothing.

    python3 tests/test_agent_bench.py /path/to/blender
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from harness import ROOT, blender_path, check, finish  # noqa: E402
import agent_bench  # noqa: E402

BENCH = os.path.join(HERE, "agent_bench.py")

# A claude that does what its mode says. "do" makes the night still with client.py as an agent
# would; "nothing" only answers; "error" stops as an agent over its budget does. It writes its
# arguments and the folder it got to $FAKE_LOG.
FAKE = r'''#!{python}
import json, os, subprocess, sys
mode = os.environ["FAKE_MODE"]
with open(os.environ["FAKE_LOG"], "a") as fh:
    fh.write(json.dumps(dict(argv=sys.argv[1:], files=sorted(os.listdir(".")),
                             claude=sorted(os.listdir(".claude")))) + "\n")
def say(event):
    print(json.dumps(event), flush=True)
def bash(line):
    say(dict(type="assistant", message=dict(content=[dict(type="tool_use", name="Bash",
                                                         input=dict(command=line))])))
    done = subprocess.run(line, shell=True, capture_output=True, text=True)
    say(dict(type="user", message=dict(content=[dict(type="tool_result",
                                                     content=done.stdout + done.stderr)])))
    return done.returncode
print("not json, a line the bench skips")
say(dict(type="system", subtype="init", model="fake"))
if mode == "do":
    os.makedirs("out")
    with open("out/step.py", "w") as fh:
        fh.write('render_setup(640, 360, samples=4, engine="CYCLES")\n'
                 'hdri("night", 0.4)\n'
                 'add("plane", pbr("Asphalt", "#2a2a2e", roughness=0.8), "Ground", size=30)\n'
                 'add("sphere", pbr("Glow", "#ffe2a8", emission="#ffe2a8", strength=40), "Lamp",'
                 ' loc=(0.5, 0, 3.45), radius=0.3)\n'
                 'light("POINT", "Bulb", 300, loc=(0.5, 0, 3.2))\n'
                 'camera((3.5, -6, 1.8), (0.2, 0, 2.6))\n'
                 'post(vignette=0.4)\n')
    say(dict(type="assistant", message=dict(content=[dict(type="tool_use", name="Write",
        input=dict(file_path="out/step.py", content="..."))])))
    for line in ('python3 client.py run -c "bpy.ops.wm.read_homefile(use_factory_startup=True)"',
                 'python3 client.py run -c "clear(1)"', "python3 client.py run out/step.py",
                 "python3 client.py still out/night.png"):
        bash(line)
    say(dict(type="assistant", message=dict(content=[dict(type="tool_use", name="Read",
        input=dict(file_path="out/look.jpg"))])))
if mode == "error":
    say(dict(type="result", subtype="error_max_budget_usd", is_error=True, num_turns=3,
             total_cost_usd=0.5, usage=dict(input_tokens=5, output_tokens=6)))
    sys.exit(1)
say(dict(type="result", subtype="success", is_error=False, num_turns=7, total_cost_usd=0.05,
         permission_denials=[dict(tool_name="WebFetch")],
         usage=dict(input_tokens=1, output_tokens=1),
         modelUsage={{"fake-model": dict(inputTokens=10, cacheCreationInputTokens=200,
                                         cacheReadInputTokens=3000, outputTokens=400)}}))
'''


def bench(blender, fake, log, mode, *extra):
    environ = dict(os.environ, FAKE_MODE=mode, FAKE_LOG=log)
    done = subprocess.run([sys.executable, BENCH, blender, "--claude", fake] + list(extra),
                          env=environ, capture_output=True, text=True, timeout=900)
    return done.returncode, done.stdout, done.stderr


def rows_of(stdout):
    for line in stdout.splitlines():
        if line.startswith("AGENT-BENCH "):
            return json.loads(line[len("AGENT-BENCH "):])
    return None


def show(code, stdout, stderr):
    # repr: the lines of the inner bench stay on one line, run_all counts lines that start
    # with FAIL.
    return "exit {}, out {!r}, err {!r}".format(code, stdout[-700:], stderr[-300:])


def main():
    blender = blender_path()
    base = tempfile.mkdtemp(prefix="aif-test-agent-bench-")
    try:
        # On Windows as claude.py: agent_bench runs that with Python (no #! there).
        fake = os.path.join(base, "claude.py" if os.name == "nt" else "claude")
        with open(fake, "w") as fh:
            fh.write(FAKE.format(python=sys.executable))
        os.chmod(fake, 0o755)
        log = os.path.join(base, "log.jsonl")
        report = os.path.join(base, "report.json")

        found = agent_bench.tally([
            "junk", json.dumps([1]), json.dumps(dict(type="assistant", message=dict(content=[
                dict(type="tool_use", name="Read", input=dict(file_path="out/A.PNG")),
                dict(type="text", text="hi")]))),
            json.dumps(dict(type="result", num_turns=5, total_cost_usd=0.1, usage=dict(
                input_tokens=1, cache_creation_input_tokens=2, cache_read_input_tokens=3,
                output_tokens=4))),
            json.dumps(dict(type="result", num_turns=2, total_cost_usd=0.3, usage=dict(
                input_tokens=10, cache_creation_input_tokens=20, cache_read_input_tokens=30,
                output_tokens=40)))])
        check("tally: a result each time claude stops (background tasks): turns and usage of "
              "all add up, the last result counts; without modelUsage the usage of the results; "
              "what is not an event is skipped, a .PNG read is a picture",
              found["usage"] == dict(input=11, cache_write=22, cache_read=33, output=44) and
              found["turns"] == 7 and found["parts"] == 2 and
              found["result"]["total_cost_usd"] == 0.3 and
              found["pictures"] == 1 and found["tools"] == {"Read": 1}, str(found))

        result = bench(blender, fake, log, "do", "--briefs", "night", "--model", "sonnet",
                       "--budget", "0.5", "--turns", "12", "--json", report, "--keep")
        data = rows_of(result[1])
        row = data["rows"][0] if data and data["rows"] else {}
        check("a brief the agent does is proven and passes: exit 0, ok",
              result[0] == 0 and row.get("ok") is True, show(*result))
        check("tokens are input, cache writes, cache reads and output of all models; fresh "
              "without the cache reads",
              row.get("tokens") == 3610 and row.get("output") == 400 and row.get("fresh") == 610
              and
              row.get("usage") == dict(input=10, cache_write=200, cache_read=3000, output=400),
              str(row.get("usage")))
        check("turns, cost, commands of client.py, pictures read and denials come from the "
              "transcript",
              (row.get("turns"), row.get("cost"), row.get("commands"), row.get("pictures"),
               row.get("denied"), row.get("tools")) ==
              (7, 0.05, 4, 1, 1, {"Write": 1, "Bash": 4, "Read": 1}), str(row))
        check("both proofs of the brief are there and hold",
              [p["ok"] for p in row.get("proofs", [])] == [True, True], str(row.get("proofs")))
        with open(log) as fh:
            calls = [json.loads(line) for line in fh]
        argv = calls[0]["argv"] if calls else []
        allow, deny = agent_bench.permissions()
        check("the permissions of the settings of the project go on the command line: claude "
              "ignores them in a folder nobody trusted",
              "Bash(python3 client.py *)" in allow and "mcp__blender__*" in deny and
              argv[argv.index("--allowedTools") + 1:argv.index("--disallowedTools")] == allow and
              argv[argv.index("--disallowedTools") + 1:] == deny
              if "--allowedTools" in argv and "--disallowedTools" in argv else False, str(argv))
        check("claude gets the brief, the model, turns, budget, dontAsk, project settings only "
              "and no MCP servers",
              argv[:2] == ["-p", agent_bench.BRIEFS[3][1]] and
              all(" ".join(pair) in " ".join(argv) for pair in (
                  ("--model", "sonnet"), ("--max-turns", "12"), ("--max-budget-usd", "0.5"),
                  ("--permission-mode", "dontAsk"), ("--setting-sources", "project"),
                  ("--output-format", "stream-json"))) and "--strict-mcp-config" in argv,
              str(argv))
        check("the folder of the agent holds CLAUDE.md, client.py and its files, the settings; "
              "no tests, no out/ as in a fresh clone",
              calls and {"CLAUDE.md", "client.py", "clientlib.py", "kit.py", "qc.py", "server.py",
                         "noui.py", ".claude"} <= set(calls[0]["files"]) and
              "tests" not in calls[0]["files"] and "out" not in calls[0]["files"] and
              calls[0]["claude"] == ["settings.json"],
              str(calls[:1]))
        kept = [line.split(" ", 1)[1] for line in result[1].splitlines()
                if line.startswith("kept: ")]
        transcript = os.path.join(kept[0], "night-1", "agent.jsonl") if kept else ""
        check("--keep keeps the folder with the transcript of the agent",
              os.path.isfile(transcript) and '"type": "result"' in open(transcript).read(),
              transcript)
        if kept:
            session = os.path.join(kept[0], "session-night-1")
            ping = subprocess.run([sys.executable, os.path.join(ROOT, "client.py"), "ping"],
                                  env=dict(os.environ, BLENDER_AI_FIRST_DIR=session),
                                  capture_output=True, text=True, timeout=60)
            check("the Blender of the run is stopped afterwards", ping.returncode != 0,
                  ping.stdout + ping.stderr)
            shutil.rmtree(kept[0], ignore_errors=True)
        try:
            with open(report) as fh:
                written = json.load(fh)
        except (OSError, ValueError):
            written = {}
        check("--json writes the rows and the summary: rate, median tokens, cost",
              written.get("summary", {}).get("rate") == 1.0 and
              written["summary"].get("median_tokens") == 3610 and
              written["summary"].get("model") == "sonnet" and len(written.get("rows", [])) == 1,
              str(written.get("summary")))
        check("a line says the success rate in words",
              "sonnet: 1 of 1 briefs done (100%), median 3610 tokens (610 fresh)" in result[1],
              repr(result[1][-300:]))

        result = bench(blender, fake, log, "nothing", "--briefs", "night", "--runs", "2")
        data = rows_of(result[1]) or {"rows": [], "summary": {}}
        check("an agent that delivers nothing fails each run, the bench exits 1",
              result[0] == 1 and len(data["rows"]) == 2 and
              not any(r["ok"] for r in data["rows"]) and data["summary"].get("rate") == 0.0,
              show(*result))
        check("and says which proof did not hold",
              data["rows"] and data["rows"][0]["why"].startswith("not proven: out/night.png of "
                                                                 "640x360"),
              data["rows"][0]["why"] if data["rows"] else "")
        check("the table shows the reason under the run",
              "    not proven: out/night.png" in result[1], repr(result[1][-400:]))

        result = bench(blender, fake, log, "error", "--briefs", "night")
        data = rows_of(result[1]) or {"rows": [{}]}
        row = data["rows"][0]
        check("an agent that stops with an error fails with its reason, cost counted",
              result[0] == 1 and row.get("why", "").startswith("agent: exit 1, "
                                                               "error_max_budget_usd") and
              row.get("cost") == 0.5 and row.get("tokens") == 11, str(row))

        result = bench(blender, fake, log, "do", "--briefs", "night,dance")
        check("an unknown brief: one line with the names there are, nothing runs",
              result[0] == 2 and "unknown brief dance; there are: turntable, drop, wave, night, "
              "import, snowman, bounce, orbit" in result[2], show(*result))

        names = [name for name, *_rest in agent_bench.BRIEFS]
        check("the briefs of the real benchmark: five a recipe covers, three none does, each "
              "with proofs that say what they prove",
              names == ["turntable", "drop", "wave", "night", "import", "snowman", "bounce",
                        "orbit"] and
              all(proofs and all(p.what for p in proofs) for *_r, proofs in agent_bench.BRIEFS),
              str(names))
    finally:
        shutil.rmtree(base, ignore_errors=True)
    return finish()


if __name__ == "__main__":
    sys.exit(main())
