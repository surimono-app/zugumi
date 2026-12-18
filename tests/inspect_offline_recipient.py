"""Exercise the two shipping ZIPs as offline installations in an empty host."""
import argparse
from collections import Counter
from hashlib import file_digest
from pathlib import Path
import re
import sys
import tempfile
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from browser_env import browser_session, write_json
from offline_recipient_receipts import (
    BUNDLED_PROVIDER as BUNDLED, CORE, FAMILY, MODES, PAPERS, PROBE, PROVIDER, ROOT, SOURCE, VERSION,
    digest, expected_html, require, strict_json, verify_observations,
)


def select_assets(role, payload, host, pin):
    if role == "bundled":
        provider = payload.get(BUNDLED)
        require(provider is not None and digest(provider) == pin, "Invalid bundled provider")
        name = BUNDLED
    elif role == "host":
        require(BUNDLED not in payload, "Unexpected bundled provider in host delivery")
        require(host is not None and digest(host) == pin, "Invalid host provider")
        provider, name = host, "host/mermaid.js"
    else:
        raise ValueError("Unknown delivery role")
    return {name: provider, CORE: payload[CORE]}, name


def exercise_missing_providers(role, core, provider):
    scenarios = ([("missing-bundled-provider", provider, "Invalid bundled provider")] if role == "bundled" else
                 [("missing-host-provider", None, "Invalid host provider"),
                  ("wrong-host-provider", b"unregistered provider", "Invalid host provider")])
    observed = []
    for name, supplied, expected in scenarios:
        try:
            select_assets(role, {CORE:core}, supplied, digest(provider))
        except ValueError as error:
            require(str(error) == expected, "Wrong preflight refusal: " + name)
            observed.append(name)
        else:
            raise ValueError("Preflight accepted " + name)
    return observed


def archive_inputs(path, role, provider_sha):
    filename = f"zugumi-{VERSION}-runtime" + ("-host.zip" if role == "host" else ".zip")
    require(path.name == filename, "Incorrect recipient ZIP name")
    with path.open("rb") as stream:
        archive_sha = file_digest(stream, "sha256").hexdigest()
        stream.seek(0)
        with ZipFile(stream) as archive:
            names = archive.namelist()
            require(len(names) == len(set(names)) and (BUNDLED in names) == (role == "bundled"),
                    "Duplicate entry or incorrect provider role")
            manifest = strict_json(archive.read("runtime.json"))
            require(manifest["version"] == VERSION and manifest["mermaid"] == {
                "version":"12.2.0", "delivery":MODES[role], "sha256":provider_sha},
                "Unrecognized delivery version or provider")
            assets = {name:archive.read(name) for name in ([CORE, BUNDLED] if role == "bundled" else [CORE])}
            require(all(digest(raw) == manifest["scripts"][name] for name, raw in assets.items()),
                    "Archive script differs from its manifest")
    return archive_sha, assets


RENDER = """async ([source, paper]) => {
    const api = globalThis.mermaid;
    const calls = [];
    const provider = api && new Proxy(api, {get(target, key) {
        const value = Reflect.get(target, key, target);
        if (key !== 'render') return value;
        return (...args) => {
            calls.push(args[1]);
            return Reflect.apply(value, target, args);
        };
    }});
    const request = {source, engine:'mermaid', mode:'view', mermaid:provider,
        paper:Zugumi.paperPreset(paper), allowThemeDifferences:['sizes.paddingPt']};
    const requestedInput = {engine:request.engine, mode:request.mode, paper, area:{...request.paper}};
    const r = await Zugumi.renderDiagram(request);
    return {calls, requestedInput, hasSvg:'svg' in r, version:Zugumi.version, source:r.source, engine:r.engine, ok:r.ok,
        diagnostics:r.diagnostics, svg:r.svg, paper:r.paper, after:r.placement?.after};
}"""


def visit(browser, assets, entry, action, options):
    """Open real files from a fresh recipient and observe main-frame response bytes."""
    with tempfile.TemporaryDirectory(prefix="zugumi-recipient-") as temp:
        root = Path(temp).resolve()
        require(not root.is_relative_to(ROOT.resolve()), "Recipient temp directory must be outside the checkout")
        origin = root.as_uri() + "/"
        for name, data in assets.items():
            path = root / name
            require(path.resolve().is_relative_to(root), "Asset escapes recipient")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        context = browser.new_context(**options)
        log, errors, replies = [], [], []
        try:
            page = context.new_page()

            def observe(req):
                try:
                    name = req.url.removeprefix(origin)
                    require(req.url == origin + name and name in assets, "Unregistered request: " + req.url)
                    require(req.method == "GET" and req.frame == page.main_frame, "Unexpected recipient request")
                    log.append(dict(path=name, url=req.url, method=req.method, resourceType=req.resource_type, frame="main"))
                except ValueError as error:
                    errors.append(str(error))

            def block_socket(socket):
                errors.append(socket.url)
                socket.close()

            context.route(re.compile(r"^(?:https?|wss?):"), lambda route: route.abort())
            context.route_web_socket(re.compile(r"^wss?:"), block_socket)
            context.on("request", observe)
            page.on("websocket", lambda ws: errors.append(ws.url))
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on("response", lambda resp: replies.append(resp))
            page.goto(origin + entry, wait_until="load")
            result = action(page)
            for reply in replies:
                name = reply.url.removeprefix(origin)
                require(reply.url == origin + name and name in assets, "Unregistered response: " + reply.url)
                try:
                    body = reply.body()
                except Exception as exc:
                    raise RuntimeError(f"{browser.browser_type.name} {browser.version}: "
                                       f"response.body() failed for {reply.url}: {exc}") from exc
                require(reply.ok and body == assets[name], "Different response bytes: " + name)
                for row in log:
                    if row["path"] == name:
                        row["sha256"] = digest(body)
            require(not errors, str(errors))
            require(Counter(row["path"] for row in log) == Counter(assets.keys()), "Unexpected request counts")
            require(Counter(reply.url for reply in replies) == Counter(origin+n for n in assets), "Incomplete response trace")
            require(page.main_frame.url == origin + entry, "Unexpected final frame URL")
            return result, log, page.main_frame.url
        finally:
            context.close()


REOPEN = """() => {
    const svg = document.documentElement, box = svg.getBoundingClientRect();
    const v = svg.viewBox.baseVal;
    return {width:box.width, height:box.height, viewBox:[v.x,v.y,v.width,v.height], labels:[...svg.querySelectorAll('text')].map(n => n.textContent)};
}"""


def inspect(engine, runtime, host_runtime, provider_path, output):
    require(output.name == FAMILY + "-" + engine and provider_path.resolve() == (ROOT/PROVIDER).resolve(),
            "Incorrect recipient directory or registered provider")
    output.mkdir(parents=True, exist_ok=False)
    provider = provider_path.read_bytes()
    provider_sha = digest(provider)
    core_sha = digest((ROOT/CORE).read_bytes())
    options = dict(offline=engine == "chromium", service_workers="block")
    rows, controls = [], []
    observed_inputs = {CORE:core_sha, PROVIDER:provider_sha, "hostMermaid":provider_sha}
    with browser_session(engine=engine, strict=True) as (base_context, environment, network):
        browser = base_context.browser
        for role, path in (("bundled",runtime), ("host",host_runtime)):
            archive_sha, payload = archive_inputs(path, role, provider_sha)
            observed_inputs["runtimeArchive" if role == "bundled" else "hostRuntimeArchive"] = archive_sha
            controls.extend(exercise_missing_providers(role, payload[CORE], provider))
            require(digest(payload[CORE]) == core_sha, "Delivered core differs from the candidate build")
            assets, dep = select_assets(role, payload, provider if role == "host" else None, provider_sha)
            assets["index.html"] = expected_html([dep, CORE])
            (output / (role + ".html")).write_bytes(assets["index.html"])
            for paper in PAPERS:
                r, trace, frame = visit(browser, assets, "index.html",
                                        lambda page: page.evaluate(RENDER, [SOURCE,paper]), options)
                require(r["version"] == VERSION and r["ok"] is True and r["engine"] == "mermaid"
                        and r["source"] == SOURCE and SOURCE in r["calls"],
                        f"{role}/{paper}: provider render failed: {r['diagnostics']}")
                raw = r["svg"].encode()
                name = f"{role}-{paper}.svg"
                (output/name).write_bytes(raw)
                saved = (output/name).read_bytes()
                reopened, replay, replay_frame = visit(browser, {name:saved}, name,
                                                       lambda page: page.evaluate(REOPEN), options)
                rows.append(dict(role=role, archiveSha256=archive_sha, version=r["version"], paper=paper,
                                 provider=dep, source=r["source"], ok=r["ok"], engine=r["engine"],
                                 diagnostics=r["diagnostics"], providerRenderSources=r["calls"],
                                 frameUrl=frame, trace=trace, saved=name, returnedSha256=digest(raw),
                                 sha256=digest(saved), reopened=reopened, reopenFrameUrl=replay_frame,
                                 reopenTrace=replay, paperArea=r["paper"], placement=r["after"]))
        html = expected_html([CORE])
        (output/"missing-provider.html").write_bytes(html)
        negative, trace, frame = visit(browser, {"index.html":html, CORE:payload[CORE]}, "index.html",
                                       lambda page: page.evaluate(RENDER, [SOURCE,"A5"]), options)
        require(not network, "Unexpected request in the parent browser context")
    record = dict(version=VERSION, coreSHA256=core_sha, moduleSHA256=digest((ROOT/"dist/index.js").read_bytes()),
                  probeSHA256=digest((ROOT/PROBE).read_bytes()), browser=environment, passed=True,
                  strictEnvironment=True, externalRequests=network, pageErrors=[], failures=[], contextOptions=options,
                  preflightControls=controls, rows=rows, missingProvider=dict(ok=negative["ok"], version=negative["version"],
                      source=negative["source"], requestedInput=negative["requestedInput"], hasSvg=negative["hasSvg"],
                      providerRenderSources=negative["calls"], diagnostics=negative["diagnostics"], frameUrl=frame, trace=trace))
    verify_observations(record, output, observed_inputs, engine)
    write_json(output / (output.name + ".json"), record)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", required=True, choices=("chromium","webkit"))
    for option in ("runtime", "host-runtime", "provider", "output"):
        parser.add_argument("--" + option, required=True, type=Path)
    arguments = parser.parse_args()
    inspect(arguments.browser, arguments.runtime, arguments.host_runtime, arguments.provider, arguments.output)
