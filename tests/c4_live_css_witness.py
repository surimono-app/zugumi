"""Measure real scoped CSS effects before treating output equality as rollback."""

EFFECT = r"""css => {
  const label = "data-zg-c4-header-clearance";
  const leaderLabel = "data-zg-c4-caption-leader";
  const ns = "http://www.w3.org/2000/svg";
  const summary = (element) => {
    if (!element) throw Error("live target absent");
    const current = getComputedStyle(element);
    const pixelKeys = ["transform", "clip-path", "visibility", "d"];
    const props = Object.fromEntries(pixelKeys.map(k => [k, current.getPropertyValue(k)]));
    const m = element.getScreenCTM();
    const length = element.getTotalLength();
    const xy = p => [p.x, p.y];
    const start = xy(element.getPointAtLength(0));
    const end = xy(element.getPointAtLength(length));
    return {...props, m: m ? [m.a,m.b,m.c,m.d,m.e,m.f] : null, length, start, end};
  };
  // Independently establish the engine can actually apply the same selectors
  // and properties in the same kind of connected, closed SVG shadow scope.
  const host = document.createElement("div");
  const direct = host.attachShadow({mode:"closed"});
  const svg = document.createElementNS(ns,"svg");
  svg.setAttribute("width","180"); svg.setAttribute("height","120");
  const p = document.createElementNS(ns,"path");
  p.setAttribute(label,"true"); p.setAttribute("d","M 10 100 L 10 20");
  p.setAttribute("stroke","#000");
  const l = document.createElementNS(ns,"path");
  l.setAttribute(leaderLabel,"0"); l.setAttribute("d","M 20 100 L 20 20");
  l.setAttribute("stroke","#000");
  svg.append(p,l); direct.append(svg); document.body.append(host);
  const before = {path:summary(p),leader:summary(l)};
  const s = document.createElement("style");
  s.textContent = css; direct.prepend(s);
  const after = {path:summary(p),leader:summary(l)};
  const supported = {
    geometryD: CSS.supports("d", 'path("M 1 1 L 80 1")'),
    hasSelector: CSS.supports("selector(svg:has(path))"),
    clipPath: CSS.supports("clip-path", "inset(99%)"),
  };
  host.remove();

  const attach = Element.prototype.attachShadow;
  const replace = Element.prototype.replaceWith;
  const roots = new WeakSet();
  const observations = [];
  window.zugumiC4Effect = {direct:{before,after,supported}, observations, styledRoots:0};
  window.zugumiC4Restore = () => {
    Element.prototype.attachShadow = attach;
    Element.prototype.replaceWith = replace;
    const result = window.zugumiC4Effect;
    delete window.zugumiC4Effect;
    delete window.zugumiC4Restore;
    return result;
  };
  Element.prototype.attachShadow = function(options) {
    const root = attach.call(this,options);
    if (options.mode === "closed") {
      roots.add(root);
      const style = document.createElement("style");
      style.textContent = css;
      root.append(style);
      window.zugumiC4Effect.styledRoots++;
    }
    return root;
  };
  Element.prototype.replaceWith = function(...incoming) {
    const next = incoming[0];
    const scoped = roots.has(this.getRootNode());
    const entering = scoped && this.localName === "line" &&
      next?.localName === "path" && next.hasAttribute(label);
    const undoing = scoped && this.localName === "path" && this.hasAttribute(label) &&
      next?.localName === "line";
    if (!entering && !undoing) return replace.apply(this,incoming);
    let observed = {};
    try {
      observed = {path:summary(this),leader:summary(this.previousElementSibling)};
    } catch(e) {
      observed = {error:String(e)};
    }
    const result = replace.apply(this,incoming);
    try {
      observations.push({
        kind:entering ? "attempt" : "restore",
        before:observed,
        after:{path:summary(next),leader:summary(next.previousElementSibling)},
      });
    } catch(e) {
      observations.push({kind:entering ? "attempt" : "restore", error:String(e)});
    }
    return result;
  };
}"""

def xy_changed(before, after, x, y):
    return before and after and all(
        abs(a-b) < 0.03 for a,b in zip(
            (after[4]-before[4], after[5]-before[5]),
            (before[0]*x+before[2]*y, before[1]*x+before[3]*y),
        )
    )

def measured_effect(name, before, after):
    if "error" in before or "error" in after:
        return False
    p, to, l, lto = before["path"], after["path"], before["leader"], after["leader"]
    if name == "host-translates-path":
        return p["transform"] == "none" and to["transform"] != "none" and xy_changed(p["m"], to["m"], 17, 0)
    if name == "host-clips-path":
        return p["clip-path"] == "none" and "99%" in to["clip-path"]
    if name == "host-hides-path":
        return p["visibility"] == "visible" and to["visibility"] == "hidden"
    if name == "host-overrides-path":
        if not to["d"] or to["d"] == "none":
            return False
        return (to["start"] == [1, 1] and to["end"] == [80, 1] and abs(to["length"]-79) < 0.03
                and to["start"] != p["start"])
    if name == "host-moves-leader":
        return l["transform"] == "none" and lto["transform"] != "none" and xy_changed(l["m"], lto["m"], 9, 2)
    return False

def stable_restore(attempt, restored):
    if "after" not in restored or "error" in attempt.get("before",{}):
        return False
    return all(attempt["before"][r] == restored["after"][r] for r in ("path","leader"))

def check_host_pair(name, before, after, baseline_stock, candidate_stock, svg_signature):
    """Classify one actual-effect receipt, refusing to infer from installed CSS."""
    def require(condition, why):
        if not condition:
            raise ValueError(f"{name}: {why}")

    def equal(a, b):
        return (a["result"] == b["result"] and
                svg_signature(a["svg"]) == svg_signature(b["svg"]))

    old, current = before["witness"], after["witness"]
    require(old["styledRoots"] > 0 and current["styledRoots"] > 0, "style scope not exercised")
    require(not old["observations"], "baseline attempted a prospective route")
    require(equal(before, baseline_stock), "prospective CSS altered baseline SVG/metadata")
    require(len(current["observations"]) in (1, 2), "no unique prospective route attempt")
    attempt, *restorations = current["observations"]
    require(attempt.get("kind") == "attempt" and
            "before" in attempt and "after" in attempt, "live route witness missing")
    direct, old_direct = current["direct"], old["direct"]
    baseline_capability = measured_effect(name, old_direct["before"], old_direct["after"])
    candidate_capability = measured_effect(name, direct["before"], direct["after"])
    require(baseline_capability == candidate_capability, "positive capability control differed by bundle")
    if not candidate_capability:
        require(name == "host-overrides-path" and
                not direct["supported"]["geometryD"] and not old_direct["supported"]["geometryD"] and
                direct["before"] == direct["after"] and old_direct["before"] == old_direct["after"],
                "scoped CSS capability not proved (neither exercised nor demonstrably unsupported)")
        require(not restorations and equal(after, candidate_stock),
                "unsupported CSS geometry property nevertheless changed the stock candidate")
        return {"status":"unsupported-in-this-engine", "sameSvgAsStockCandidate":True,
                "freshDirectWitness":False, "liveCandidateEffectObserved":False, "rollbackProved":False,
                "direct":direct, "observations":current["observations"]}

    require(measured_effect(name, attempt["before"], attempt["after"]),
            "CSS capability worked in an independent SVG but not on the actual production route")
    require(len(restorations) == 1 and restorations[0].get("kind") == "restore" and
            stable_restore(attempt, restorations[0]), "original live geometry/paint not restored")
    require(equal(before, after), "different canonical SVG or metadata after observed rollback")
    return {"status":"observed-rollback", "sameSvgAsBaselineAfterRollback":True,
            "freshDirectWitness":True, "liveCandidateEffectObserved":True, "rollbackProved":True,
            "direct":direct, "observations":current["observations"]}
